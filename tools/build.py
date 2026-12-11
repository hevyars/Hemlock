#!/usr/bin/env python3
"""Build candidate text-DATA Panorama resources; not Valve's compiler.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from hero_color import (
    stage_additive_particle_materials, stage_hero_materials,
    validate_hero_materials, validate_shield_material,
)
from prepare import (
    AIR_MOVE_LAYOUT, ASPECT_STYLES, BUTTON_HINT_LAYOUT, CENTER_MODIFIER_LAYOUT, CLASSIC_BAR_LAYOUTS, COMPACT_ASPECT_BUTTON,
    CLASSIC_PROGRESS_LAYOUTS, COLOR_PICKER_LAYOUT, DATA_FEED_INFO_LAYOUT, FARM_SPAWN_STYLE, GAME_ANNOUNCEMENTS_LAYOUT,
    GUN_LAYOUT, GUN_ONLOAD, GUN_SCRIPTS, HERO_BADGE_LAYOUT, HERO_COLOR_SCRIPT, HIT_MARKER_LINES,
    HUD_SCRIPTS, ITEM_LAYOUTS, MENU_SCRIPTS, MOD_IMAGES, MOD_STYLES, RELOAD_EFFECT_STYLE,
    RETICLE_COLOR_PICKER_STYLE, RETICLE_ICON_STYLE, SCRIPTS, SHOP_FILTERED_LAYOUT, SHOP_LAYOUT, SHOP_MOD_VIEW_LAYOUT,
    SHOP_RECOMMENDED_LAYOUT, SHOP_TOOLTIP_LAYOUT, SWAP_STYLE_LAYOUTS, TOP_BAR_LAYOUT, TOP_BAR_PLAYER_LAYOUT, VIDEO_SCRIPTS,
    hud_onload, select_scripts,
)
from vpk import directory as vpk_directory

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GAME = Path(r'C:\Program Files (x86)\Steam\steamapps\common\Deadlock\game')
PICKER_MASK = Path('panorama/images/hemlock_sv_mask_png')
PICKER_MASK_SIZE = 64
PICKER_MARKERS = {
    'hemlock_hue_marker_png': (4, 12),
    'hemlock_shade_marker_png': (6, 6),
}
LAYOUTS = ('hud_escape_menu', 'hud', 'hud_minimap', TOP_BAR_LAYOUT, TOP_BAR_PLAYER_LAYOUT, HERO_BADGE_LAYOUT,
           DATA_FEED_INFO_LAYOUT, GAME_ANNOUNCEMENTS_LAYOUT, COLOR_PICKER_LAYOUT, SHOP_LAYOUT,
           SHOP_FILTERED_LAYOUT, SHOP_RECOMMENDED_LAYOUT, SHOP_MOD_VIEW_LAYOUT, SHOP_TOOLTIP_LAYOUT,
           *ITEM_LAYOUTS, *SWAP_STYLE_LAYOUTS,
           'popups/popup_settings', *CLASSIC_BAR_LAYOUTS, GUN_LAYOUT, BUTTON_HINT_LAYOUT, AIR_MOVE_LAYOUT)

def run(args):
    subprocess.run([str(a) for a in args], check=True)

def resource(text, version, script=False):
    data = text.encode('utf-8')
    if not script:
        data = struct.pack('<IH', zlib.crc32(data) & 0xffffffff, 0) + data
    return struct.pack('<IHHII4sII', 32 + len(data), 12, version, 8, 1, b'DATA', 12, len(data)) + bytes(4) + data


def color_picker_mask():
    """Make a dithered grayscale value ramp with a horizontal saturation mask."""
    size = PICKER_MASK_SIZE
    noise = random.Random(0)
    pixels = bytearray()
    for y in range(size):
        gray = ((size - 1 - y) * 255) / (size - 1)
        for x in range(size):
            alpha = round(((size - 1 - x) * 255) / (size - 1))
            level = round(gray + 0.5 * (noise.random() - noise.random())) if 0 < y < size - 1 else round(gray)
            level = max(0, min(255, level))
            pixels.extend((level, level, level, alpha))

    # The source pixels are grayscale, so RGBA and BGRA have the same channel values.
    stride = size * 4
    rows = bytearray()
    previous = bytes(stride)
    for start in range(0, len(pixels), stride):
        row = pixels[start:start + stride]
        rows.append(4)  # PNG Paeth filter
        for index, value in enumerate(row):
            left = row[index - 4] if index >= 4 else 0
            above_left = previous[index - 4] if index >= 4 else 0
            rows.append((value - paeth(left, previous[index], above_left)) % 256)
        previous = row
    png = (b'\x89PNG\r\n\x1a\n'
           + png_chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
           + png_chunk(b'IDAT', zlib.compress(rows, level=9))
           + png_chunk(b'IEND', b''))
    # PNG_RGBA8888 with the same texture flags as the stock Panorama PNG resources.
    return texture_resource(size, size, png, pixel_format=16, flags=136)


def paeth(left, above, above_left):
    estimate = left + above - above_left
    return min((left, above, above_left), key=lambda value: abs(estimate - value))


def png_chunk(chunk_type, data):
    return struct.pack('>I', len(data)) + chunk_type + data + struct.pack('>I', zlib.crc32(chunk_type + data))


def texture_resource(width, height, payload, pixel_format, flags):
    data = struct.pack('<HH4fHHHBBIII', 1, flags, 0, 0, 0, 0, width, height, 1, pixel_format, 1, 0, 0, 0)
    header = struct.pack('<IHHII4sII', 32 + len(data), 12, 1, 8, 1, b'DATA', 12, len(data))
    return header + bytes(4) + data + payload

def compact_layout(text):
    # Collapse only formatting between tags in attribute-only Panorama layouts.
    # Preserve layouts with text, CDATA, or explicit whitespace handling.
    text = re.sub(r'<!--[\s\S]*?-->\s*', '', text)
    if '<![CDATA[' in text or 'xml:space' in text:
        return text
    root = ET.fromstring(text)
    if any((node.text or '').strip() or (node.tail or '').strip() for node in root.iter()):
        return text
    compact = re.sub(r'>[ \t\r\n]+(?=<)', '>', text).strip()
    shorter = compact.replace(' />', '/>')
    if ET.tostring(ET.fromstring(compact)) == ET.tostring(ET.fromstring(shorter)):
        return shorter
    return compact


def compact_style(text):
    text = re.sub(r'/\*[\s\S]*?\*/', '', text)
    compact = '\n'.join(line.strip() for line in text.splitlines() if line.strip())
    return re.sub(r'^([a-z][a-z-]*:)[ \t]+([^\n]+;)$', r'\1\2', compact, flags=re.M)


def compact_script(text):
    return '\n'.join(
        line.strip() for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith('//')
    )


def prepare_scripts(source, names):
    scripts = {name: compact_script((source / 'scripts' / f'{name}.vts').read_text(encoding='utf-8-sig'))
               for name in names}
    node = shutil.which('node')
    if node is None:
        return scripts
    result = subprocess.run([node, ROOT / 'tools' / 'compact_scripts.cjs'], input=json.dumps(scripts),
                            capture_output=True, encoding='utf-8', check=True)
    return json.loads(result.stdout)


def validate_layouts(layouts, include_hero_color=True):
    menu = ET.parse(layouts / 'hud_escape_menu.xml').getroot()
    hud = ET.parse(layouts / 'hud.xml').getroot()
    minimap = ET.parse(layouts / 'hud_minimap.xml').getroot()
    top_bar = ET.parse(layouts / f'{TOP_BAR_LAYOUT}.xml').getroot()
    top_bar_player = ET.parse(layouts / f'{TOP_BAR_PLAYER_LAYOUT}.xml').getroot()
    hero_badge = ET.parse(layouts / f'{HERO_BADGE_LAYOUT}.xml').getroot()
    data_feed_info = ET.parse(layouts / f'{DATA_FEED_INFO_LAYOUT}.xml').getroot()
    announcements = ET.parse(layouts / f'{GAME_ANNOUNCEMENTS_LAYOUT}.xml').getroot()
    color_picker = ET.parse(layouts / f'{COLOR_PICKER_LAYOUT}.xml').getroot()
    settings = ET.parse(layouts / 'popups/popup_settings.xml').getroot()
    gun = ET.parse(layouts / f'{GUN_LAYOUT}.xml').getroot()
    button_hint = ET.parse(layouts / f'{BUTTON_HINT_LAYOUT}.xml').getroot()
    air_moves = ET.parse(layouts / f'{AIR_MOVE_LAYOUT}.xml').getroot()
    preview_stage = './/Panel[@id="HitMarkerPreview"]/Panel[@id="HitPreviewStage"]'
    compact_buttons = settings.findall('.//Panel[@id="AspectRatioPanel"]'
                                       f'/RadioButton[@id="{COMPACT_ASPECT_BUTTON}"][@group="AspectRatioButtons"]')
    if len(compact_buttons) != 1 or compact_buttons[0].get("onactivate") is not None:
        raise ValueError('Generated settings layout is missing the 4:3 aspect ratio button')
    if settings.find('.//CitadelButton[@id="ApplyResolutionButton"][@visible="false"][@onactivate="CitadelApplyResolutionChoice()"]') is None:
        raise ValueError('The resolution Apply button must keep the native handler')
    if settings.find('.//CitadelButton[@id="ApplyCompactResolutionButton"][@onactivate="applyCompactResolution()"]') is None:
        raise ValueError('The video settings are missing the guarded 4:3 Apply button')
    for picker in ('ResolutionDropDown', 'CompactResolutionDropDown'):
        if len(settings.findall(f'.//PopupSettingsSettingsRow[@id="ResolutionPanel"]/CitadelDropDown[@id="{picker}"]')) != 1:
            raise ValueError(f'The video settings are missing the {picker} picker')
    if settings.find('.//CitadelDropDown[@id="ResolutionDropDown"][@visible="false"][@hittest="false"][@hittestchildren="false"]') is None:
        raise ValueError('The native resolution picker must start hidden until its mode is known')
    shell = './CitadelHudEscapeMenu[@oncancel="handleEscapeMenuCancel()"]/Panel[@id="SettingsOverlay"][@hittest="true"]/Panel[@id="SettingsShell"]'
    window = shell + '/Panel[@id="SettingsWindow"]'
    header = window + '/Panel[@id="SettingsTitleBar"]'
    drag_handle = header + '/Panel[@id="SettingsDragHandle"][@draggable="true"][@hittest="true"]'
    title = menu.findall(drag_handle + '/Panel[@id="SettingsTitleLogo"][@hittest="false"][@hittestchildren="false"]')
    if (len(title) != 1 or title[0].get('onactivate') is not None
            or [(node.tag, node.get('id'), node.get('hittest')) for node in title[0]]
            != [('Label', 'SettingsTitleHem', 'false'), ('Panel', 'SettingsTitleLock', 'false')]
            or title[0].find('./Label[@id="SettingsTitleHem"][@text="HEM"][@class="SettingsTitleText"]') is None
            or title[0].find('./Panel[@id="SettingsTitleLock"][@hittestchildren="false"]'
                             '/Label[@id="SettingsTitleLockText"][@text="LOCK"][@hittest="false"]'
                             '[@class="SettingsTitleText SettingsTitleLockText"]') is None):
        raise ValueError('Expected HEM text and a clipped LOCK text container in the draggable title bar')
    body = window + '/Panel[@id="SettingsWindowBody"]'
    content = body + '/Panel[@id="SettingsContent"]'
    general = content + '/Panel[@id="SettingsGeneralPane"]'
    hero_model = general + '/Panel[@id="HemlockHeroColor"]'
    if include_hero_color:
        for selector in (
            '//ToggleButton[@id="HemlockHeroColorToggle"][@onactivate="saveHemlockHeroColorToggle()"]',
            '//Button[@id="HemlockHeroColorPicker"][@onactivate="openHemlockHeroColorPicker()"]'
            '/Panel[@id="HemlockHeroColorSwatch"]',
            '//TextEntry[@id="HemlockHeroOpacity"]',
            '//Button[@id="HemlockHeroColorApply"][@onactivate="applyHemlockHeroColor()"]',
        ):
            if menu.find(hero_model + selector) is None:
                raise ValueError(f'The Hero Model menu is missing {selector}')
    elif menu.find(hero_model) is not None:
        raise ValueError('The Hero Model menu must be absent in the build without hero color')
    camera = general + '/Panel[@id="CameraSettings"]'
    health_bar = general + '/Panel[@id="GeneralToggleSettings"]/Panel[@id="HealthBarSettings"]'
    map_pane = content + '/Panel[@id="SettingsMinimapPane"]'
    hit_editor = content + '/Panel[@id="SettingsInterfacePane"]/Panel/Panel[@id="HitMarkerEditor"]'
    headings = menu.findall(content + '//Panel[@class="SettingsOptionGroupHeading"]')
    for heading in headings:
        titles = heading.findall('./Label[@class="SettingsOptionGroupTitle"][@text]')
        if len(titles) != 1:
            raise ValueError('Each settings section heading must have one native text label')
    if menu.find(general + '//Label[@class="SettingsOptionGroupTitle"][@text="general"]') is not None:
        raise ValueError('The General tab title must not be repeated inside its pane')
    for name, text in (('General', 'general'), ('Minimap', 'minimap'), ('Interface', 'crosshair')):
        row = f'{body}/Panel[@id="SettingsTabs"]/Panel/Panel[@id="Settings{name}TabRow"]'
        tab = row + f'/Button[@id="Settings{name}Tab"][@hittestchildren="false"][@onactivate="selectSettingsTab(\'{name}\')"]'
        pane = f'{content}/Panel[@id="Settings{name}Pane"]'
        buttons = menu.findall(tab)
        if len(buttons) != 1 or len(menu.findall(pane)) != 1:
            raise ValueError(f'Generated menu is missing the {name} tab or pane')
        label = f'./Label[@class="SettingsTabLabel"][@hittest="false"][@text="{text}"]'
        if len(buttons[0]) != 1 or buttons[0].find(label) is None:
            raise ValueError(f'Generated {name} tab must contain only its native text label')
    for root, selector in (
        (gun, f'./styles/include[@src="{RELOAD_EFFECT_STYLE}"]'),
        (gun, './/Panel[@id="reticle_status"]/Image[@id="attackDelayedReloading"]'),
        (gun, './/Panel[@id="parry_unavailable"]/Panel[@id="ParryImage"]'),
        (gun, './/Panel[@id="parry_unavailable"]/Panel[@id="ParryCooldownBorder"]'),
        (air_moves, './/Panel[@id="air_moves"]/Panel[@id="air_jumps"]/Panel[@class="air_move_icon air_move_icon--jump"]'),
        (air_moves, './/Panel[@id="air_moves"]/Panel[@id="air_dashes"]/Panel[@class="air_move_icon air_move_icon--dash"]'),
        (gun, './/Panel[@id="reticle_status"]/Panel[@id="HemlockReloadEffect"]'
              '[@hittest="false"][@hittestchildren="false"]'),
        (gun, './/Panel[@id="HemlockReloadEffect"]/Label[@id="HemlockReloadTimer"][@hittest="false"]'),
        (button_hint, './Citadel_AbilityHUDElement_ButtonHint/Panel[@id="BottomContainer"]'),
        (settings, './PopupSettings[@onload="bindCompactVideoSettings()"]'),
        (menu, './/Panel[@id="EscapeMenuActions"][@hittest="false"]/Button[@id="EscapePlayButton"][@hittestchildren="false"][@onactivate="CitadelShowPlayPage()"]/Label[@text="#menu_play"]'),
        (menu, './/Panel[@id="EscapeMenuActions"]/Button[@id="EscapeWatchButton"][@hittestchildren="false"][@onactivate="CitadelShowWatchPage( true )"]/Label[@text="#menu_watch"]'),
        (menu, './/Panel[@id="EscapeMenuActions"]/Button[@id="changehero"][@hittestchildren="false"][@onactivate="CitadelEscapeMenuChangeHero()"]/Label[@text="#menu_changehero"]'),
        (menu, './/Panel[@id="EscapeMenuActions"]/Panel[@id="SubOptions"][@hittest="false"]'),
        (menu, './/Button[@id="HudSettingsButton"][@onactivate="openSettingsOverlay()"]/Label[@text="HEMLOCK"]'),
        (menu, header + '/Button[@id="SettingsCloseButton"][@onactivate="closeSettingsOverlay()"]'),
        (menu, './CitadelHudEscapeMenu/CitadelBindingButton[@id="EscapeButton"][@action="MenuBack"][@onactivate="handleEscapeMenuCancel()"]'),
        (menu, body + '/Panel[@id="SettingsTabs"]/Panel[@id="SettingsResetRow"]/Button[@id="SettingsResetButton"][@class="SettingsResetButton"][@onactivate="confirmSettingsReset()"][@hittestchildren="false"]/Label[@class="SettingsResetLabel"][@text="reset"]'),
        (menu, './/Button[@id="SettingsResetButton"]/Label[@class="SettingsResetPrompt"][@text="confirm?"]'),
        (menu, window + '/CitadelSettingsSlider[@id="MenuAspectRatioMirror"][@convar="r_aspectratio"][@max="2.60"][@updateonvaluechange="true"]'),
        (menu, window + '/CitadelSettingsSlider[@id="HeroFovMirror"][@convar="citadel_camera_hero_fov"][@min="75"][@max="90"][@updateonvaluechange="true"]'),
        (menu, ".//ToggleButton[@id='ShowCrosshairPassiveItems'][@onactivate=\"saveItemSettings('passives')\"]"),
        (menu, ".//ToggleButton[@id='ShowCrosshairActiveItems'][@onactivate=\"saveItemSettings('actives')\"]"),
        (menu, content + '/Panel[@id="SettingsInterfacePane"]//ToggleButton[@id="ReloadTimerToggle"]'
              '[@onactivate="saveReloadAppearance(false)"]'),
        (menu, content + '/Panel[@id="SettingsInterfacePane"]//ToggleButton[@id="HideReloadRingToggle"]'
              '[@enabled="false"][@onactivate="saveReloadAppearance(true)"]'),
        (menu, content + '/Panel[@id="SettingsInterfacePane"]/Panel[@id="CrosshairCooldownSettings"]'
              '/Panel[@id="StatusIconSettingsColumn"]//ToggleButton[@id="StatusIconColorToggle"]'
              '[@onactivate="saveStatusIconColor()"]'),
        (menu, './/Panel[@id="HitMarkerSectionHeading"]/Button[@id="ResetHitMarkers"][@class="SettingsResetButton"][@onactivate="hitMarkerEditor.confirmReset()"][@hittestchildren="false"]/Label[@class="SettingsResetLabel"][@text="restore defaults"]'),
        (menu, './/Button[@id="ResetHitMarkers"]/Label[@class="SettingsResetPrompt"][@text="confirm?"]'),
        (menu, hit_editor + '/Panel[@id="HitMarkerPreviewColumn"]/ToggleButton[@id="HitMarkersEnabled"][@onactivate="hitMarkerEditor.saveEnabled()"]'),
        (menu, hit_editor + '/Panel[@id="HitMarkerPreviewColumn"]/ToggleButton[@id="PreviewCriticalHitToggle"][@onactivate="hitMarkerEditor.previewCritical()"]'),
        (menu, preview_stage + '/Citadel_AbilityHUDElement_Gun[@id="HitMarkerPreviewReticle"][@is_reticle_preview="true"]'),
        (settings, './/Panel[@id="ReticlePreviewContainer"]/Citadel_AbilityHUDElement_Gun[@id="ReticlePreview"][@is_reticle_preview="true"]'),
        (menu, './/ToggleButton[@id="ShowRuneTimersToggle"][@onactivate="saveRuneTimerToggle()"]'),
        (menu, map_pane + '//ToggleButton[@id="ShowFarmSpawnAlertsToggle"][@onactivate="saveFarmSpawnAlertsToggle()"]'
                         '[@text="show map spawn alerts"]'),
        (menu, map_pane + '//ToggleButton[@id="MinimapTabZoomToggle"][@onactivate="saveMinimapTabZoomToggle()"]'),
        (menu, map_pane + '//Slider[@id="MinimapTabZoom"][@enabled="false"]'),
        (menu, './/ToggleButton[@id="ShowMidBossTimerToggle"][@onactivate="saveMidBossTimerToggle()"]'),
        (menu, health_bar + '//ToggleButton[@id="DisableHealthBarShiftToggle"][@onactivate="saveDisableHealthShiftToggle()"]'),
        (menu, './/ToggleButton[@id="ShowUltimateTimerToggle"][@onactivate="saveUltimateTimerToggle()"]'),
        (menu, './/ToggleButton[@id="ShowTeamSoulsDiffToggle"][@onactivate="saveTeamSoulsDiffToggle()"]'),
        (menu, general + '//Panel[@id="GeneralTopBarColumn"]//ToggleButton[@id="ShowRiftTimerToggle"]'
                         '[@onactivate="saveRiftTimerToggle()"]'),
        (menu, './/ToggleButton[@id="SwapItemsAndMapToggle"][@onactivate="saveSwapItemsAndMapToggle()"]'),
        (menu, './/ToggleButton[@id="ClassicAbilityBarsToggle"][@onactivate="saveClassicAbilityBars()"]'),
        (menu, general + '//Panel[@id="HideoutTestingToolsSetting"]/ToggleButton[@id="HideoutTestingToolsToggle"]'
                          '[@class="SettingsToggle"][@text="#HeroTesting_TestTools"][@onactivate="setHideoutTestingToolsVisible()"]'),
        (hud, f'./CitadelHud[@onload="{hud_onload(include_hero_color)}"]'),
        (hud, './CitadelHud/CitadelSettingsSlider[@id="HudAspectRatioMirror"][@convar="r_aspectratio"]'),
        (hud, './CitadelHud/CitadelSettingsColorSlider[@id="HudCrosshairColor"]'
              '[@convar="citadel_crosshair_color"][@hittest="false"][@hittestchildren="false"]'),
        (hud, './styles/include[@src="s2r://panorama/styles/classic-ability-bars.vcss"]'),
        (hud, f'./styles/include[@src="{FARM_SPAWN_STYLE}"]'),
        (hud, './/Panel[@id="gameplay_hud"]/GlobalClassListener[@id="FarmSpawnAlerts"]'
              '[@hittest="false"][@hittestchildren="false"]'),
        (announcements, f'./styles/include[@src="{FARM_SPAWN_STYLE}"]'),
        (announcements, './CitadelHudGameAnnouncements[@onload="farmSpawnAlerts.startRiftAnnouncements()"]'
                        '/ToastManager[@id="ToastManager"]'),
        (announcements, './snippets/snippet[@name="GenericAnnouncement"]/Panel/Label'
                        '[@id="HemlockAnnouncementTitle"][@text="{s:title_string}"]'),
        (announcements, './snippets/snippet[@name="GenericAnnouncement"]/Panel/Label'
                        '[@id="HemlockAnnouncementDescription"][@text="{s:description_string}"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="ClassicBarColumn"][@hittest="false"][@hittestchildren="false"]'),
        (hud, './/CitadelHudModifiers[@id="hud_modifiers"][@display_location="center"]'),
        (hud, './CitadelHud/CitadelHudEscapeMenu[@id="EscapeMenu"]'),
        (hud, './CitadelHud/Panel[@class="HudCore"]/CitadelHudHideout[@id="CitadelHudHideout"]'),
        (hud, './CitadelHud/Panel[@class="HudCore"]/CitadelHudHeroTesting[@id="hud_hero_testing"]'),
        (hud, './/GlobalClassListener[@id="minimap_persp"]//HudMinimap[@id="hud_minimap"]'),
        (minimap, './Panel[@class="HudMinimap"]/Panel[@id="RuneTimers"][@hittest="false"][@hittestchildren="false"]/Panel[@id="WestRune"]/Label'),
        (minimap, './Panel[@class="HudMinimap"]/Panel[@id="RuneTimers"]/Panel[@id="EastRune"]/Label'),
        (minimap, './snippets/snippet[@name="MinimapMidBossSnippet"]/Panel/Panel[@id="NextSpawnTimer"]/Label[@class="midboss_timer"][@text="{s:value}"]'),
        (minimap, './Panel[@class="HudMinimap"]/Panel[@id="RuneTimers"]/Panel[@id="MidBossTimer"]/Label[@id="MidBossClock"]'),
        (top_bar, './styles/include[@src="s2r://panorama/styles/settings-overlay.vcss"]'),
        (top_bar, './/Panel[@class="TeamNetworth"]/Panel[@id="TeamSoulsDiff"][@hittest="false"][@hittestchildren="false"]/Label[@id="TeamSoulsDiffLabel"]'),
        (top_bar, './/Panel[@class="TeamNetworth"]/Panel[@id="RiftTimer"][@class="Right"]'
                  '[@hittest="false"][@hittestchildren="false"]/Label[@id="RiftTimerLabel"]'),
        (minimap, './snippets/snippet[@name="MinimapKothSnippet"]/Panel[@class="map_button ability_castrange capture_point"]'),
        (top_bar, './/Panel[@id="RejuvenatorTimer"]/Label[@id="MidbossTimerLabel"][@class="midbossTimerLabel"][@text="{s:midboss_timer}"]'),
        (top_bar_player, './CitadelHudTopBarPlayer[@class="HemlockKillStreakPlayer"]'),
        (top_bar_player, './/Panel[@id="KillStreakContainer"]/ParticleScenePanel[@id="KillStreakParticlePanel"]'),
        (top_bar_player, './/Panel[@id="StatusRow"]/Panel[@id="UltimateStatusSlot"]/Panel[@id="UltimateStatus"]/Panel[@id="UltimateAbilityIconMini"]'),
        (top_bar_player, './/Panel[@id="StatusRow"]/Panel[@id="UltimateStatusSlot"]/Panel[@id="UltimateStatus"]/Panel[@id="UltimateStatusBG"]/Label[@id="UltimateCooldownValue"][@text="{i:ult_cooldown}"]'),
        (top_bar_player, './/Panel[@id="StatusRow"]/Panel[@id="UltimateStatusSlot"]/Label[@class="UltimateCountdown"][@hittest="false"]'),
        (data_feed_info, './/Panel[@id="KillerContainer"]/ParticleScenePanel[@id="KillStreakParticlePanel"]'),
        (hud, './/Panel[@id="AbilitiesContainer"]/CitadelHudPassiveAbilities[@id="hud_passive_items"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/CitadelStatusEffect[@class="under_reticle"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="CrosshairItemRow"]/CitadelHudPassiveAbilities[@id="CrosshairPassiveItems"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="CrosshairItemRow"]/ActiveAbilitiesMenu[@id="CrosshairActiveItems"]'),
    ):
        if len(root.findall(selector)) != 1:
            raise ValueError(f'Generated layout is missing a unique element: {selector}')
    killstreak = general + '//Panel[@id="KillStreakSettings"]'
    modes = menu.findall(killstreak + '//Panel[@id="KillStreakAnimRow"]/Button')
    if [button.get('id') for button in modes] != ['KillStreakAnim_stylized', 'KillStreakAnim_none']:
        raise ValueError('Expected Stylized and None in the killstreak settings')
    picker = killstreak + '//Button[@id="KillStreakColorPicker"]/Label[@id="KillStreakColorValue"]'
    if len(menu.findall(picker)) != 1:
        raise ValueError('Expected one in-window killstreak color picker')
    for prefix in ('KillStreakColor', 'StatusIconColor', 'ReloadColor', 'HealthBarColor'):
        popup = shell + f'/Panel[@id="{prefix}PickerMenu"]'
        options = menu.findall(popup + f'/Panel[@id="{prefix}Options"][@hittest="false"]')
        if len(options) != 1 or len(options[0]) or len(menu.findall(popup + f'/Panel[@id="{prefix}Highlight"]')) != 1:
            raise ValueError(f'Expected the {prefix} popup with an empty options container')
    custom_color = shell + '/Panel[@id="CustomReticleColorEditor"]'
    if len(menu.findall(custom_color + '/CitadelColorPicker[@id="CustomReticleNativePicker"][@class="HemlockColorPicker"]')) != 1:
        raise ValueError('Expected the native color picker inside the floating Hemlock editor')
    if menu.find(custom_color + '/Panel[@id="HemlockHexRow"]/TextEntry[@id="HemlockHexValue"]'
                 '[@ontextentrychange="customReticleColorEditor.editHex()"]') is None:
        raise ValueError('Expected a live HEX change handler outside the native color picker')
    value_section = './CitadelColorPicker/Panel[@class="ColorPickerValueSection"]'
    if (color_picker.find(f'./styles/include[@src="{RETICLE_COLOR_PICKER_STYLE}"]') is None
            or color_picker.find(value_section + '/Panel[@class="ColorPickerValueRow"]'
                                 '/TextEntry[@id="HexValue"]') is None
            or color_picker.find(value_section + '/Button[@id="HemlockColorPickerApply"]') is not None):
        raise ValueError('Expected the Hemlock stylesheet and native HEX state field')
    cooldowns = content + '/Panel[@id="SettingsInterfacePane"]/Panel[@id="CrosshairCooldownSettings"]'
    for prefix, group in (
        ('StatusIconColor', cooldowns + '/Panel[@id="StatusIconSettingsColumn"]'),
        ('ReloadColor', cooldowns + '/Panel[@id="ReloadSettingsColumn"]'),
        ('HealthBarColor', health_bar + '/Panel[@class="SettingsOptionGroupContent"]'),
    ):
        picker = group + f'//Button[@id="{prefix}Picker"][@enabled="false"]/Label[@id="{prefix}Value"]'
        toggle = group + f'//ToggleButton[@id="{prefix}Toggle"]'
        if any(len(menu.findall(selector)) != 1 for selector in (picker, toggle)):
            raise ValueError(f'Expected the {prefix} toggle and color picker')
    for root in (gun, air_moves):
        if len(root.findall(f'./styles/include[@src="{RETICLE_ICON_STYLE}"]')) != 1:
            raise ValueError('Expected the status icon stylesheet in the reticle layouts')
    for pane, sliders in (
        (map_pane, ('MinimapHorizontal', 'MinimapVertical', 'MinimapOpacity', 'MinimapSize', 'MinimapTabZoom')),
        (general, ('AspectRatio', 'HeroFov')),
        (hit_editor, ('HitMarkerOffsetX', 'HitMarkerOffsetY', 'HitMarkerSpread', 'HitMarkerRotation', 'HitMarkerLength', 'HitMarkerOpacity')),
    ):
        for slider in sliders:
            control = pane + '//Panel[@class="SettingsRowControl"]/Panel[@class="SettingsSlider"][@hittest="true"][@hittestchildren="true"]'
            selector = control + f'/Slider[@id="{slider}"][@class="HorizontalSlider"][@direction="horizontal"][@hittest="true"]/..'
            wrappers = menu.findall(selector)
            track = f'./Panel[@id="{slider}Track"][@hittest="false"][@hittestchildren="false"]'
            value = pane + f'//Label[@id="{slider}Value"]'
            if len(wrappers) != 1 or len(wrappers[0].findall(track)) != 1 or len(menu.findall(value)) != 1:
                raise ValueError(f'Generated menu is missing the {slider} slider, cell track, or value label')
    item_layouts = [ET.parse(layouts / f'{name}.xml').getroot() for name in ITEM_LAYOUTS]
    swap_layouts = [ET.parse(layouts / f'{name}.xml').getroot() for name in SWAP_STYLE_LAYOUTS]
    for root in (menu, hud, top_bar_player, hero_badge, data_feed_info):
        if len(root.findall('./styles/include[@src="s2r://panorama/styles/killstreak.vcss"]')) != 1:
            raise ValueError('Generated layout is missing the killstreak stylesheet include')
    for name, fragment in ASPECT_STYLES.items():
        root = ET.parse(layouts / f'{name}.xml').getroot()
        if len(root.findall(f'./styles/include[@src="s2r://panorama/styles/{fragment}"]')) != 1:
            raise ValueError(f'Generated {name} is missing the {fragment} stylesheet include')
        if name in (SHOP_FILTERED_LAYOUT, SHOP_RECOMMENDED_LAYOUT):
            headers = root.findall('.//Panel[@id="TreeHeaders"]/Panel[@class="tree_header_all"]/Panel')
            expected = [
                'HemlockShopTreeHeaderInset', 'HemlockShopTreeHeader Weapon',
                'HemlockShopTreeHeader Spirit', 'HemlockShopTreeHeader Vitality',
            ]
            if [header.get('class') for header in headers] != expected:
                raise ValueError(f'Generated {name} has unexpected shop category headers')
    for root in (menu, hud, minimap, top_bar_player, button_hint, *item_layouts, *swap_layouts):
        stylesheets = root.findall('./styles/include[@src="s2r://panorama/styles/settings-overlay.vcss"]')
        if len(stylesheets) != 1:
            raise ValueError('Generated layout is missing the settings overlay stylesheet include')
    for root, scripts in (
        (menu, MENU_SCRIPTS), (hud, HUD_SCRIPTS),
        (settings, VIDEO_SCRIPTS), (gun, GUN_SCRIPTS),
    ):
        for script in select_scripts(scripts, include_hero_color):
            if len(root.findall(f'./scripts/include[@src="s2r://panorama/scripts/{script}.vts"]')) != 1:
                raise ValueError(f'Generated layout is missing the {script} script include')
    markers = gun.find(
        f'./Citadel_AbilityHUDElement_Gun[@onload="{GUN_ONLOAD}"]/Panel[@id="gun_data"]'
        '/Panel[@id="hit_markers"]'
    )
    if (markers is None or tuple(child.get('id') for child in markers) != HIT_MARKER_LINES
            or any('hit_marker' not in child.get('class', '').split() for child in markers)):
        raise ValueError('Expected the four native hit marker lines in stock order')
    if gun.find('.//Panel[@id="gun_data"]/Panel[@id="GunGrosshair"][@class="gun_crosshair"]') is None:
        raise ValueError('Expected the native reticle canvas for aligning the preview')
    sample = menu.find(preview_stage + '/Panel[@id="HitMarkerSample"]')
    if sample is None or len(sample) != len(HIT_MARKER_LINES):
        raise ValueError('Expected four lines in the hit marker preview')
    for name in CLASSIC_BAR_LAYOUTS:
        root = ET.parse(layouts / f'{name}.xml').getroot()
        selectors = ['./styles/include[@src="s2r://panorama/styles/classic-ability-bars.vcss"]']
        if name == CENTER_MODIFIER_LAYOUT:
            channel = './CitadelHudModifiers_Entry[@class="ClassicBarSource ClassicModifier"]/Panel[@id="channel_and_name"]'
            selectors.extend([
                channel + '/Panel[@id="fancy_progress_container"]',
                channel + '/Panel[@id="basic_progress_container"]//Panel[@id="modifier_progress"][@context="progress"][@progress="fill_right"]',
            ])
        elif name in CLASSIC_PROGRESS_LAYOUTS:
            channel = './Citadel_AbilityHUDElement_Progress[@class="ability_element_progress ClassicBarSource TextAbilityProgress"]/Panel[@id="channel_and_name"]'
            selectors.extend([
                channel + '/Panel[@id="text_container"]/Image[@context="progress"][@progress="clip_right"]',
                channel + '/Panel[@id="ClassicProgress"]/Panel[@id="ClassicAbilityTrack"]/Panel[@context="progress"][@progress="fill_right"]',
                channel + '/Panel[@id="hint_container"]',
            ])
        else:
            channel = './Citadel_AbilityHUDElement_Progress[@class="ability_element_progress ClassicBarSource NativeAbilityProgress"]/Panel[@id="channel_and_name"]'
            selectors.append(channel + '/Panel[@id="bar_container"]//Panel[@id="bar_fg"][@context="progress"][@progress="fill_right"]')
        selectors.append(channel + '//Label[@id="ClassicSourceName"]')
        for selector in selectors:
            if len(root.findall(selector)) != 1:
                raise ValueError(f'Generated {name} is missing a unique element: {selector}')

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game', type=Path, default=DEFAULT_GAME, help='Deadlock game directory')
    ap.add_argument('--viewer', type=Path, required=True, help='Source2Viewer-CLI.exe 21.1')
    variant = ap.add_mutually_exclusive_group()
    variant.add_argument('--with-hero-color', action='store_true', help='build the optional Hero Model version')
    variant.add_argument('--without-hero-color', dest='with_hero_color', action='store_false', help=argparse.SUPPRESS)
    ap.set_defaults(with_hero_color=False)
    args = ap.parse_args()
    include_hero_color = args.with_hero_color
    scripts = select_scripts(SCRIPTS, include_hero_color)
    viewer = args.viewer.resolve()
    gamepak = args.game.resolve() / 'citadel' / 'pak01_dir.vpk'
    if not viewer.is_file() or not gamepak.is_file():
        ap.error('Viewer or game/citadel/pak01_dir.vpk not found')
    output_dir = ROOT / ('build/with-hero-color' if include_hero_color else 'build')
    output = output_dir / 'pak01_dir.vpk'
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='panorama-build-', dir=output.parent) as temp:
        temp = Path(temp)
        stock = temp / 'stock'
        filters = ','.join([*(f'panorama/layout/{name}.vxml_c' for name in LAYOUTS),
                            *(f'panorama/styles/{name}.vcss_c' for name in ASPECT_STYLES)])
        run([viewer, '-i', gamepak, '-f', filters, '-d', '-o', stock, '--quiet'])
        layouts = stock / 'panorama/layout'
        prepared = temp / 'source'
        item_layouts = [layouts / f'{name}.xml' for name in ITEM_LAYOUTS]
        run([sys.executable, ROOT / 'tools/prepare.py', layouts / 'hud_escape_menu.xml',
             '--hud', layouts / 'hud.xml', '--minimap', layouts / 'hud_minimap.xml',
             '--top-bar', layouts / f'{TOP_BAR_LAYOUT}.xml',
             '--top-bar-player', layouts / f'{TOP_BAR_PLAYER_LAYOUT}.xml',
             '--hero-badge', layouts / f'{HERO_BADGE_LAYOUT}.xml',
             '--data-feed-info', layouts / f'{DATA_FEED_INFO_LAYOUT}.xml',
             '--game-announcements', layouts / f'{GAME_ANNOUNCEMENTS_LAYOUT}.xml',
             '--color-picker', layouts / f'{COLOR_PICKER_LAYOUT}.xml',
             '--shop', layouts / f'{SHOP_LAYOUT}.xml',
             '--shop-filtered', layouts / f'{SHOP_FILTERED_LAYOUT}.xml',
             '--shop-recommended', layouts / f'{SHOP_RECOMMENDED_LAYOUT}.xml',
             '--shop-mod-view', layouts / f'{SHOP_MOD_VIEW_LAYOUT}.xml',
             '--shop-tooltip', layouts / f'{SHOP_TOOLTIP_LAYOUT}.xml',
             '--settings', layouts / 'popups/popup_settings.xml',
             '--item-layouts', *item_layouts, '--classic-bars-stock', layouts, '--output', prepared,
             *([] if include_hero_color else ['--without-hero-color'])])
        source = prepared / 'panorama'
        for name in ASPECT_STYLES:
            stock_css = (stock / 'panorama/styles' / f'{name}.css').read_text(encoding='utf-8-sig')
            if '.AspectRatio4x3' in stock_css:
                raise ValueError(f'Stock {name} already has 4:3 rules; review before patching')
        validate_layouts(source / 'layout', include_hero_color)
        for name in MOD_STYLES:
            css = (source / 'styles' / f'{name}.vcss').read_text(encoding='utf-8-sig')
            if css.count('{') != css.count('}'):
                raise ValueError(f'Unbalanced stylesheet braces in {name}')
            css_without_comments = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
            if re.search(r':not\([^)]*\):not\(', css_without_comments):
                raise ValueError(f'Panorama does not support chained :not() selectors in {name}')
        stage = temp / 'stage'
        if include_hero_color:
            hero_materials = stage_hero_materials(viewer, gamepak, stock, stage)
            shield_material = stage_additive_particle_materials(viewer, gamepak, stock, stage)
        images = tuple(source / 'images' / name for name in MOD_IMAGES)
        script_sources = prepare_scripts(source, scripts)
        for name, compiled, version in (
            *((f'layout/{name}.xml', f'layout/{name}.vxml_c', 3) for name in LAYOUTS),
            *((f'styles/{name}.vcss', f'styles/{name}.vcss_c', 3) for name in MOD_STYLES),
            *((f'scripts/{name}.vts', f'scripts/{name}.vts_c', 2) for name in scripts),
            *((f'images/{image.name}', f'images/{image.stem}.vsvg_c', 2) for image in images),
        ):
            is_script = name.endswith('.vts')
            if is_script:
                text = script_sources[Path(name).stem]
            else:
                text = (source / name).read_text(encoding='utf-8-sig')
                if name.endswith('.xml'):
                    text = compact_layout(text)
                elif name.endswith('.vcss'):
                    text = compact_style(text)
            path = stage / 'panorama' / compiled
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resource(text, version, script=is_script))
        (stage / PICKER_MASK.with_suffix('.vtex_c')).write_bytes(color_picker_mask())
        for name, (width, height) in PICKER_MARKERS.items():
            path = stage / 'panorama/images' / f'{name}.vtex_c'
            pixels = bytes((34, 34, 34, 255)) * (width * height)
            path.write_bytes(texture_resource(width, height, pixels, pixel_format=28, flags=8))
        candidate = temp / output.name
        run([viewer, '-i', stage, '--vpk_create', candidate, '--quiet'])
        run([viewer, '-i', candidate, '--vpk_verify'])
        if include_hero_color:
            validate_hero_materials(viewer, candidate, temp / 'hero-material-readback', hero_materials)
            validate_shield_material(viewer, candidate, shield_material, gamepak.parent)
        else:
            entries, _ = vpk_directory(candidate)
            if any(name.endswith('.vmat_c') or name == f'panorama/scripts/{HERO_COLOR_SCRIPT}.vts_c' for name in entries):
                raise ValueError('The build without hero color includes a hero color resource')
        readback = temp / 'readback'
        run([viewer, '-i', candidate, '-f', 'panorama/', '-d', '-o', readback, '--quiet'])
        validate_layouts(readback / 'panorama/layout', include_hero_color)
        for suffix in (*(f'panorama/styles/{name}.css' for name in MOD_STYLES), *(f'panorama/scripts/{name}.js' for name in scripts)):
            if not (readback / suffix).is_file():
                raise ValueError(f'Missing decompiled resource: {suffix}')
        for image in images:
            if (readback / 'panorama/images' / image.name).read_text(encoding='utf-8') != image.read_text(encoding='utf-8'):
                raise ValueError(f'{image.name} changed during packaging')
        picker_mask_png = (readback / PICKER_MASK.with_suffix('.png')).read_bytes()
        if struct.unpack('>II', picker_mask_png[16:24]) != (PICKER_MASK_SIZE, PICKER_MASK_SIZE):
            raise ValueError('The color picker mask was not packaged at full resolution')
        for name, size in PICKER_MARKERS.items():
            png = (readback / 'panorama/images' / f'{name}.png').read_bytes()
            if struct.unpack('>II', png[16:24]) != size:
                raise ValueError(f'{name} changed size during packaging')
        for layout, fragment in ASPECT_STYLES.items():
            css = (readback / 'panorama/styles' / fragment.replace('.vcss', '.css')).read_text(encoding='utf-8-sig')
            if '.HudCompactAspect' not in css:
                raise ValueError(f'Missing 4:3 rules in {fragment} stylesheet')
            if layout == SHOP_LAYOUT and '.HudAspect16x10 #Shop' not in css:
                raise ValueError(f'Missing 16:10 rules in {fragment} stylesheet')
        size = candidate.stat().st_size
        digest = hashlib.sha256()
        with candidate.open('rb') as archive:
            for chunk in iter(lambda: archive.read(1024 * 1024), b''):
                digest.update(chunk)
        candidate.replace(output)
        print(f'Candidate: {output}\nSize: {size:,} bytes\nSHA-256: {digest.hexdigest()}')
        print('Archive and decompile checks passed; runtime compatibility is not verified.')

if __name__ == '__main__':
    main()
