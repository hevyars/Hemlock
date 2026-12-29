#!/usr/bin/env python3
"""Prepare a patched Panorama source tree from locally decompiled game layouts."""
import argparse
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
ITEM_LAYOUTS = ('hud_abilities', 'hud_ability_icon_passive', 'hud_ability_icon_active')
TOP_BAR_LAYOUT = 'citadel_hud_top_bar'
TOP_BAR_PLAYER_LAYOUT = 'citadel_hud_top_bar_player'
HERO_BADGE_LAYOUT = 'hero_badge'
DATA_FEED_INFO_LAYOUT = 'citadel_hud_data_feed_info'
GAME_ANNOUNCEMENTS_LAYOUT = 'citadel_hud_game_announcements'
ITEM_DRAFT_LAYOUT = 'citadel_item_draft_panel'
COLOR_PICKER_LAYOUT = 'citadel_ui_color_picker'
SETTINGS_SCRIPT = 'settings'
VIDEO_SETTINGS_SCRIPT = 'video-settings'
FARM_SPAWN_SCRIPT = 'farm-spawn-alerts'
COMPACT_ASPECT_BUTTON = 'HemlockFourByThreeButton'
HIT_MARKERS_SCRIPT = 'hit-markers'
RELOAD_TIMER_SCRIPT = 'reload-timer'
VIDEO_SCRIPTS = (SETTINGS_SCRIPT, VIDEO_SETTINGS_SCRIPT)
GUN_SCRIPTS = (SETTINGS_SCRIPT, HIT_MARKERS_SCRIPT, RELOAD_TIMER_SCRIPT)
SIMPLE_ENEMY_HEALTHBAR_SCRIPT = 'simple-enemy-healthbar'
SHARED_SCRIPTS = (SETTINGS_SCRIPT, 'swap-hud', 'minimap', 'item-bindings', 'rune-timers', FARM_SPAWN_SCRIPT, 'ultimate-timer',
               'team-souls-diff', 'rift-timer', 'classic-ability-bars', 'killstreak', 'reticle-icons',
               HIT_MARKERS_SCRIPT, SIMPLE_ENEMY_HEALTHBAR_SCRIPT)
HUD_SCRIPTS = (*SHARED_SCRIPTS, 'settings-launcher', 'item-draft-intro')
POPUP_SCRIPTS = (*SHARED_SCRIPTS, RELOAD_TIMER_SCRIPT, 'settings-overlay')
GUN_LAYOUT = 'ability_hud_elements/element_gun'
BUTTON_HINT_LAYOUT = 'ability_hud_elements/element_button_hint'
AIR_MOVE_LAYOUT = 'ability_hud_elements/element_charges'
ASPECT_STYLES = {
    'hud': 'aspect-hud.vcss',
    'hud_quickbuy': 'aspect-quickbuy.vcss',
    'citadel_hud_hero_shop': 'aspect-shop.vcss',
    'citadel_shop_mods_build_category': 'aspect-shop.vcss',
    'citadel_shop_mods_filtered': 'aspect-shop.vcss',
    'citadel_shop_mods_recommended': 'aspect-shop.vcss',
    'citadel_shop_mod_view': 'aspect-shop.vcss',
    'tooltips/citadel_tooltip_mod_details': 'aspect-shop.vcss',
}
SHOP_LAYOUT = 'citadel_hud_hero_shop'
SHOP_BUILD_CATEGORY_LAYOUT = 'citadel_shop_mods_build_category'
SHOP_FILTERED_LAYOUT = 'citadel_shop_mods_filtered'
SHOP_RECOMMENDED_LAYOUT = 'citadel_shop_mods_recommended'
SHOP_MOD_VIEW_LAYOUT = 'citadel_shop_mod_view'
SHOP_TOOLTIP_LAYOUT = 'tooltips/citadel_tooltip_mod_details'
SWAP_STYLE_LAYOUTS = (
    'hud_health',
    'hud_quickbuy',
    'citadel_hud_active_player_stats',
    'citadel_hud_player_level',
    'hud_gold_and_ap_container',
    'citadel_status_effect',
)
HIT_MARKER_LINES = ('TopLeftHitMarker', 'TopRightHitMarker', 'BottomLeftHitMarker', 'BottomRightHitMarker')
GUN_ONLOAD = 'hitMarkerEditor.attachGun(); startReloadTimer()'
MENU_SCRIPTS = ('settings-launcher',)
SCRIPTS = (*POPUP_SCRIPTS, *MENU_SCRIPTS, VIDEO_SETTINGS_SCRIPT, 'party-lane', 'item-draft-intro')
UNIT_STATUS_LAYOUT = 'unit_status_overlay_v2'
MOD_STYLES = ('settings-overlay', 'crosshair-souls', 'classic-ability-bars', 'reload-effect', 'reticle-icons', 'killstreak', 'farm-spawn-alerts',
              'reticle-color-picker', 'aspect-hud', 'aspect-item-draft', 'aspect-quickbuy', 'aspect-shop', 'party-lane', 'simple-enemy-healthbar', 'objective-protection')
MOD_IMAGES = ('hemlock_health_ring.svg', 'hemlock_health_rect.svg',
              'hemlock_health_pill.svg')
RELOAD_EFFECT_STYLE = 's2r://panorama/styles/reload-effect.vcss'
RETICLE_ICON_STYLE = 's2r://panorama/styles/reticle-icons.vcss'
KILLSTREAK_STYLE = '<include src="s2r://panorama/styles/killstreak.vcss" />'
FARM_SPAWN_STYLE = 's2r://panorama/styles/farm-spawn-alerts.vcss'
RETICLE_COLOR_PICKER_STYLE = 's2r://panorama/styles/reticle-color-picker.vcss'
CLASSIC_BARS_STYLE = '<include src="s2r://panorama/styles/classic-ability-bars.vcss" />'
CLASSIC_PROGRESS_LAYOUTS = (
    'ability_hud_elements/element_progress_bar_text',
    'ability_hud_elements/element_baba_pigeon_assault_progress',
)
NATIVE_PROGRESS_LAYOUTS = (
    'ability_hud_elements/element_progress_bar',
    'ability_hud_elements/element_kinetic_carbine',
)
CENTER_MODIFIER_LAYOUT = 'hud_modifiers_entry_center'
CLASSIC_BAR_LAYOUTS = (*CLASSIC_PROGRESS_LAYOUTS, *NATIVE_PROGRESS_LAYOUTS, CENTER_MODIFIER_LAYOUT)
SIMPLE_ENEMY_HEALTHBAR_STYLE = 's2r://panorama/styles/simple-enemy-healthbar.vcss'
HUD_ONLOAD = (
    'swapItemsAndMap.start(); startMinimapLayout(); startItemBindings(); runeTimers.start(); farmSpawnAlerts.start(); '
    'ultimateTimer.start(); teamSoulsDiff.start(); riftTimer.start(); startClassicAbilityBars(); killStreakEditor.start(); '
    'startReticleColors(); startSettingsOverlay(); startSettingsStorage(); startSimpleEnemyHealthbarHud(); watchDraftIntro()'
)

def fragment(name):
    return (ROOT / 'src' / name).read_text(encoding='utf-8-sig').strip()

def script_includes(names):
    return [f'<include src="s2r://panorama/scripts/{name}.vts" />' for name in names]

def replace_once(text, old, new, description):
    if text.count(old) != 1:
        raise ValueError(f'Expected exactly one {description}; game layout may have changed')
    return text.replace(old, new, 1)

def include_overlay_style(layout):
    return replace_once(
        layout, '</styles>',
        '\t' + fragment('style-include.xml') + '\n\t</styles>',
        'styles closing tag',
    )

def include_aspect_style(layout, name):
    return replace_once(
        layout, '</styles>',
        f'\t<include src="s2r://panorama/styles/{ASPECT_STYLES[name]}" />\n\t</styles>',
        f'{name} aspect styles closing tag',
    )


def patch_shop_categories(layout, name):
    headers = '\n\t\t\t\t'.join(
        f'<Panel class="HemlockShopTreeHeader {category}" hittest="false" />'
        for category in ('Weapon', 'Spirit', 'Vitality')
    )
    layout = replace_once(
        layout, '<Panel class="tree_header_all" />',
        '<Panel class="tree_header_all">\n\t\t\t\t'
        '<Panel class="HemlockShopTreeHeaderInset" hittest="false" />\n\t\t\t\t'
        f'{headers}\n\t\t\t</Panel>',
        f'{name} category header',
    )
    return include_aspect_style(layout, name)


def include_scripts(layout, scripts, description='styles closing tag'):
    return replace_once(
        layout, '</styles>', '</styles>\n\t<scripts>\n\t\t' + '\n\t\t'.join(scripts) + '\n\t</scripts>',
        description,
    )

def party_layouts(stock):
    scripts = script_includes((SETTINGS_SCRIPT, 'party-lane'))
    party = (stock / 'citadel_party.xml').read_text(encoding='utf-8-sig')
    popup = (stock / 'popups/popup_join_or_create_party.xml').read_text(encoding='utf-8-sig')
    for value in ('0', '1'):
        if ET.fromstring(popup).find(f'.//DropDown[@id="LanePreferenceSelector"]/Label[@id="lanepreference_{value}"][@value="{value}"]') is None:
            raise ValueError('Unexpected party lane preference selector')
    party = replace_once(party, '</styles>',
                         '<include src="s2r://panorama/styles/party-lane.vcss" /></styles>', 'party styles')
    anchor = '<Button id="JoinCreateParty" onactivate="CitadelShowJoinOrCreatePartyPopup()" oncontextmenu="CitadelCopyPartyCode()" />'
    party = replace_once(party, anchor, anchor[:-2] + 'hittestchildren="false">' +
                         fragment('party-lane.xml') + '</Button>', 'native party settings button')
    party = replace_once(party, '<CitadelParty>', '<CitadelParty onload="partyLane.display()">', 'party root')
    popup = replace_once(popup, '<PopupJoinOrCreateParty ',
                         '<PopupJoinOrCreateParty onload="partyLane.observe()" ', 'party settings')
    return {'citadel_party.xml': include_scripts(party, scripts),
            'popups/popup_join_or_create_party.xml': include_scripts(popup, scripts)}

def include_overlay_resources(layout, scripts):
    return include_scripts(include_overlay_style(layout), scripts)

def include_reticle_icon_style(layout):
    return replace_once(layout, '</styles>', f'\t<include src="{RETICLE_ICON_STYLE}" />\n\t</styles>',
                        'reticle icon styles closing tag')


def patch_gun(layout):
    root = ET.fromstring(layout)
    if root.find('scripts') is not None:
        raise ValueError('Stock gun layout already has scripts; review the new game layout')
    layout = replace_once(
        layout, '</styles>', f'\t<include src="{RELOAD_EFFECT_STYLE}" />\n\t</styles>',
        'gun styles closing tag',
    )
    layout = include_reticle_icon_style(layout)
    ammo_icon = '<Image id="attackDelayedReloading" />'
    effect = '\n'.join('\t\t\t\t' + line for line in fragment('reload-effect.xml').splitlines())
    layout = replace_once(layout, ammo_icon, ammo_icon + '\n' + effect, 'reload ammo icon')
    anchor = '<Citadel_AbilityHUDElement_Gun class="ability_element_gun">'
    return replace_once(
        include_scripts(layout, script_includes(GUN_SCRIPTS)), anchor, anchor[:-1] + f' onload="{GUN_ONLOAD}">',
        'gun HUD root',
    )

def patch_objective_health(layout):
    root = ET.fromstring(layout)
    panel = root.find('./Panel[@class="objective"]')
    if panel is None or panel.find('./Panel[@id="BackdoorProtection"]') is None:
        raise ValueError('Stock objective protection layout changed')
    return replace_once(layout, '</styles>',
                        '<include src="s2r://panorama/styles/objective-protection.vcss" />\n</styles>',
                        'objective health styles')


def patch_unit_status(layout):
    root = ET.fromstring(layout)
    if root.find('scripts') is not None:
        raise ValueError('Stock unit_status_overlay_v2 layout already has scripts; review the new game layout')
    layout = replace_once(
        layout, '</styles>', f'\t<include src="{SIMPLE_ENEMY_HEALTHBAR_STYLE}" />\n\t</styles>',
        'unit_status_v2 styles closing tag',
    )
    layout = include_scripts(layout, script_includes((SIMPLE_ENEMY_HEALTHBAR_SCRIPT,)))
    match = re.search(r'<([A-Za-z0-9_]+)\b([^>]*)class="([^"]*\bWindowRoot\b[^"]*)"([^>]*)>', layout)
    if not match:
        raise ValueError('Expected a WindowRoot element in unit_status_v2 layout')
    tag = match.group(0)
    if 'onload=' in tag:
        patched_tag = re.sub(r'onload="([^"]*)"', r'onload="startSimpleEnemyHealthbarUnit(); \1"', tag, count=1)
    else:
        patched_tag = tag[:-1] + ' onload="startSimpleEnemyHealthbarUnit()">'
    return replace_once(layout, tag, patched_tag, 'unit_status_v2 WindowRoot')


def patch_hud(layout, scripts, onload):
    root = ET.fromstring(layout)
    for selector in (
        './/GlobalClassListener[@id="minimap_persp"]',
        './/GlobalClassListener[@id="minimap_persp"]/Panel[@id="minimap_hints"]',
        './/GlobalClassListener[@id="minimap_persp"]//Panel[@id="minimap_frame"]',
        './/GlobalClassListener[@id="minimap_persp"]//HudMinimap[@id="hud_minimap"]',
    ):
        if len(root.findall(selector)) != 1:
            raise ValueError(f'Expected a unique HUD minimap element: {selector}')
    if root.find('scripts') is not None:
        raise ValueError('Stock HUD already has scripts; review the new game layout')
    layout = include_overlay_resources(layout, scripts)
    layout = include_aspect_style(layout, 'hud')
    layout = replace_once(
        layout, '</styles>', f'\t{CLASSIC_BARS_STYLE}\n\t{KILLSTREAK_STYLE}\n\t'
        f'<include src="{FARM_SPAWN_STYLE}" />\n\t'
        '<include src="s2r://panorama/styles/aspect-item-draft.vcss" />\n\t</styles>', 'HUD styles closing tag',
    )
    announcements = '<CitadelHudGameAnnouncements id="CitadelHudGameAnnouncements" />'
    layout = replace_once(layout, announcements, announcements + '\n' + fragment('farm-spawn-alerts.xml'),
                          'game announcements')
    crosshair = '<Citadel_AbilityHUDPanels id="crosshair" />'
    column = '<Panel id="ClassicBarColumn" hittest="false" hittestchildren="false" />'
    layout = replace_once(layout, crosshair, crosshair + '\n\t\t\t\t\t' + column, 'HUD crosshair')
    status = '<CitadelStatusEffect id="StatusEffects" class="under_reticle" display_location="healthbar" max_modifiers="6" />'
    layout = replace_once(layout, status, fragment('item-row.xml'), 'under-reticle status effects')
    bottom_left_status = '<CitadelStatusEffect id="StatusEffects" display_location="bottom_left" />'
    layout = replace_once(layout, bottom_left_status, '', 'bottom-left status effects')
    # The enlarged Street Brawl upgrade reminder is display-only, even while fading.
    layout = replace_once(layout, '<Panel class="scoreboardBindMessages">',
                          '<Panel class="scoreboardBindMessages" hittest="false" hittestchildren="false">',
                          'ability upgrade reminder')
    escape_menu = '<CitadelHudEscapeMenu id="EscapeMenu" />'
    menu_mirror = ET.fromstring(fragment('window.xml')).find('.//CitadelSettingsSlider[@id="MenuAspectRatioMirror"]')
    menu_mirror.set('id', 'HudAspectRatioMirror')
    aspect_mirror = ET.tostring(menu_mirror, encoding='unicode').strip()
    layout = replace_once(layout, escape_menu, f'{aspect_mirror}\n\t\t{escape_menu}', 'HUD escape menu')
    return replace_once(
        layout, '<CitadelHud class="WindowRoot"',
        f'<CitadelHud class="WindowRoot HudSettingsRoot" onload="{onload}"',
        'HUD root',
    )

def patch_classic_bar(layout, name):
    layout = replace_once(layout, '</styles>', f'\t{CLASSIC_BARS_STYLE}\n\t</styles>', 'styles closing tag')
    if name == CENTER_MODIFIER_LAYOUT:
        layout = replace_once(
            layout, '<CitadelHudModifiers_Entry hittest=',
            '<CitadelHudModifiers_Entry class="ClassicBarSource ClassicModifier" hittest=',
            'center modifier root',
        )
        return replace_once(
            layout, '<Label class="modifier_name"',
            '<Label id="ClassicSourceName" class="modifier_name"',
            'center modifier name',
        )
    variant = 'TextAbilityProgress' if name in CLASSIC_PROGRESS_LAYOUTS else 'NativeAbilityProgress'
    layout = replace_once(
        layout, '<Citadel_AbilityHUDElement_Progress class="ability_element_progress">',
        f'<Citadel_AbilityHUDElement_Progress class="ability_element_progress ClassicBarSource {variant}">',
        'ability progress root',
    )
    if name in CLASSIC_PROGRESS_LAYOUTS:
        hint = '<Panel id="hint_container">'
        layout = replace_once(layout, hint, fragment('classic-ability-bar.xml') + '\n\t\t\t' + hint, 'ability hint')
    else:
        layout = replace_once(
            layout, '<Label class="castbar_name"',
            '<Label id="ClassicSourceName" class="castbar_name"',
            'native ability progress name',
        )
    return layout

def patch_minimap(layout):
    layout = include_overlay_style(layout)
    # Keep Tab compensation separate from the native urn animation.
    idol = '<Panel id="HeldIdolImage" class="held_idol_image" />'
    layout = replace_once(layout, idol,
                          '<Panel id="HemlockIdolAnchor" hittest="false" hittestchildren="false">'
                          + idol + '</Panel>', 'minimap carrier badge')
    player = '<Panel id="LocalSpecularImage" />'
    layout = replace_once(layout, player, player + '\n' + fragment('enemy-health.xml'), 'minimap player ring')
    # Keep the marker and urn at native size. Only scale the portrait layers.
    start = layout.index('<snippet name="MinimapPlayerSnippet">')
    end = layout.index('</snippet>', start)
    snippet = layout[start:end]
    for layer in ('MainImage', 'BackgroundImage', 'DeathImage', 'FrogImage', 'LocalSpecularImage', 'EnemyHealthRing'):
        token = f'id="{layer}"'
        snippet = replace_once(snippet, token, token + ' class="HemlockPortrait"', layer)
    layout = layout[:start] + snippet + layout[end:]
    anchor = '<Panel class="HudMinimap" hittest="true">'
    return replace_once(layout, anchor, anchor + '\n' + fragment('rune-timers.xml'), 'minimap root')


def patch_top_bar(layout):
    layout = include_overlay_style(layout)
    # The decorative gradient covers half the screen when Tab is held.
    layout = replace_once(layout, '<Panel id="GradientBacker" />',
                          '<Panel id="GradientBacker" hittest="false" />', 'top bar gradient')
    marker = '<Panel id="TeamScoreEnemy" class="TeamScore Right">'
    overlays = '\n'.join(
        '\t\t\t' + line
        for name in ('team-souls-diff.xml', 'rift-timer.xml')
        for line in fragment(name).splitlines()
    )
    return replace_once(layout, marker, overlays + '\n\t\t\t' + marker, 'enemy team score panel')


def patch_top_bar_player(layout):
    layout = include_overlay_style(layout)
    player = '<CitadelHudTopBarPlayer hittest="false">'
    layout = replace_once(layout, player, '<CitadelHudTopBarPlayer class="HemlockKillStreakPlayer" hittest="false">',
                          'top bar player root')
    layout = replace_once(layout, '</styles>', f'\t{KILLSTREAK_STYLE}\n\t</styles>', 'top bar player styles closing tag')
    background = '<Panel id="UltimateStatusBG" class="UltimateStatusBG" />'
    layout = replace_once(
        layout, background,
        '<Panel id="UltimateStatusBG" class="UltimateStatusBG">\n'
        '\t\t\t\t\t\t<Label id="UltimateCooldownValue" text="{i:ult_cooldown}" hittest="false" />\n'
        '\t\t\t\t\t</Panel>',
        'ultimate icon background',
    )
    icon = re.search(
        r'^\t{4}<Panel id="UltimateStatus" class="UltimateStatus">\n.*?^\t{4}</Panel>',
        layout, re.M | re.S,
    )
    if icon is None:
        raise ValueError('Expected the ultimate status panel in the top bar player layout')
    status = icon.group()
    return replace_once(
        layout, status,
        '\t\t\t\t<Panel id="UltimateStatusSlot">\n'
        + '\n'.join('\t' + line for line in status.splitlines())
        + '\n\t\t\t\t\t' + fragment('ultimate-timer.xml')
        + '\n\t\t\t\t</Panel>',
        'ultimate status panel',
    )

def patch_hero_badge(layout):
    return replace_once(layout, '</styles>', f'\t{KILLSTREAK_STYLE}\n\t</styles>', 'hero badge styles closing tag')


def patch_data_feed_info(layout):
    return replace_once(layout, '</styles>', f'\t{KILLSTREAK_STYLE}\n\t</styles>',
                        'data feed info styles closing tag')


def patch_game_announcements(layout):
    snippet = re.search(r'<snippet name="GenericAnnouncement">.*?</snippet>', layout, re.DOTALL)
    if not snippet or ET.fromstring(layout).find('scripts') is not None:
        raise ValueError('Stock game announcements layout changed')
    stock = snippet.group()
    patched = replace_once(stock, 'class="GenericAnnouncement"',
                           'class="GenericAnnouncement HemlockGameAnnouncement"', 'generic announcement panel')
    for label in ('Title', 'Description'):
        patched = replace_once(patched, f'class="Announcement{label}"',
                               f'id="HemlockAnnouncement{label}" class="Announcement{label}"',
                               f'generic announcement {label.lower()}')
    layout = replace_once(layout, stock, patched, 'generic announcement snippet')
    layout = replace_once(layout, '</styles>', f'\t<include src="{FARM_SPAWN_STYLE}" />\n\t</styles>',
                          'game announcements styles closing tag')
    return replace_once(
        include_scripts(layout, script_includes((SETTINGS_SCRIPT, FARM_SPAWN_SCRIPT))),
        '<CitadelHudGameAnnouncements hittest="false" hittestchildren="false">',
        '<CitadelHudGameAnnouncements hittest="false" hittestchildren="false" '
        'onload="farmSpawnAlerts.startRiftAnnouncements()">',
        'game announcements root',
    )


def patch_color_picker(layout):
    return replace_once(layout, '</styles>', f'\t<include src="{RETICLE_COLOR_PICKER_STYLE}" />\n\t</styles>',
                        'color picker styles closing tag')


def patch_settings(layout):
    root = ET.fromstring(layout)
    if root.find('scripts') is not None:
        raise ValueError('Stock settings already have scripts; review the new game layout')
    panels = root.findall('.//Panel[@id="AspectRatioPanel"]')
    if len(panels) != 1 or any(button.get("id") in ("4x3Button", COMPACT_ASPECT_BUTTON)
                               for button in panels[0].findall("RadioButton")):
        raise ValueError('Expected one aspect ratio panel without a 4:3 button')
    native_buttons = panels[0].findall('./RadioButton[@id="21x9Button"][@group="AspectRatioButtons"]')
    if len(native_buttons) != 1:
        raise ValueError('Expected one native 21:9 aspect ratio button')
    anchor = ET.tostring(native_buttons[0], encoding='unicode').strip()
    compact = ET.Element(native_buttons[0].tag, native_buttons[0].attrib)
    compact.set('id', COMPACT_ASPECT_BUTTON)
    compact.set('text', '4x3')
    compact.attrib.pop('onactivate', None)
    button = ET.tostring(compact, encoding='unicode')
    layout = replace_once(layout, anchor, anchor + '\n\t\t\t\t\t\t\t\t\t' + button, '21:9 aspect ratio button')
    layout = replace_once(
        layout, '<PopupSettings class="Hidden"', '<PopupSettings class="Hidden" onload="bindCompactVideoSettings()"',
        'settings popup root',
    )
    apply_button = re.search(r'<CitadelButton id="ApplyResolutionButton"[^>]*>\s*<Label[^>]*/>\s*</CitadelButton>', layout)
    if not apply_button:
        raise ValueError('Could not find the native resolution Apply button')
    proxy = (apply_button.group(0)
             .replace('id="ApplyResolutionButton"', 'id="ApplyCompactResolutionButton" visible="false"', 1)
             .replace('onactivate="CitadelApplyResolutionChoice()"', 'onactivate="applyCompactResolution()"', 1)
             .replace('searchable="true"', 'searchable="false"'))
    native_apply = apply_button.group(0).replace('id="ApplyResolutionButton"', 'id="ApplyResolutionButton" visible="false"', 1)
    layout = replace_once(layout, apply_button.group(0), native_apply + '\n\t\t\t\t\t\t\t' + proxy,
                          'native resolution Apply button')
    resolution = '<CitadelDropDown id="ResolutionDropDown" />'
    native_picker = '<CitadelDropDown id="ResolutionDropDown" visible="false" hittest="false" hittestchildren="false" />'
    layout = replace_once(layout, resolution, native_picker + '\n\t\t\t\t\t\t\t\t' +
                          '<CitadelDropDown id="CompactResolutionDropDown" visible="false" />',
                          'native resolution picker')
    layout = replace_once(layout, proxy, proxy + '\n\t\t\t\t\t\t\t' +
                          '<Label id="CompactResolutionStatus" class="SettingLabel LabelRight" '
                          'style="margin-left: 24px; width: fill-parent-flow(1); padding-right: 0px;" visible="false" />',
                          'guarded resolution Apply button')
    return include_scripts(layout, script_includes(VIDEO_SCRIPTS), 'settings styles closing tag')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout', type=Path, help='locally decompiled hud_escape_menu XML')
    parser.add_argument('--hud', required=True, type=Path, help='locally decompiled hud XML')
    parser.add_argument('--minimap', required=True, type=Path, help='locally decompiled hud_minimap XML')
    parser.add_argument('--top-bar', required=True, type=Path, help='locally decompiled citadel_hud_top_bar XML')
    parser.add_argument('--top-bar-player', required=True, type=Path, help='locally decompiled citadel_hud_top_bar_player XML')
    parser.add_argument('--hero-badge', required=True, type=Path, help='locally decompiled hero_badge XML')
    parser.add_argument('--data-feed-info', required=True, type=Path, help='locally decompiled citadel_hud_data_feed_info XML')
    parser.add_argument('--game-announcements', required=True, type=Path, help='locally decompiled game announcements XML')
    parser.add_argument('--color-picker', required=True, type=Path, help='locally decompiled color picker XML')
    parser.add_argument('--shop', required=True, type=Path, help='locally decompiled citadel_hud_hero_shop XML')
    parser.add_argument('--shop-filtered', type=Path, default=None, help='locally decompiled citadel_shop_mods_filtered XML')
    parser.add_argument('--shop-recommended', type=Path, help='locally decompiled citadel_shop_mods_recommended XML')
    parser.add_argument('--shop-mod-view', type=Path, default=None, help='locally decompiled citadel_shop_mod_view XML')
    parser.add_argument('--shop-tooltip', type=Path, default=None, help='locally decompiled citadel_tooltip_mod_details XML')
    parser.add_argument('--settings', required=True, type=Path, help='locally decompiled popup_settings XML')
    parser.add_argument('--item-layouts', nargs='+', type=Path, default=[], help='locally decompiled item layouts')
    parser.add_argument('--classic-bars-stock', required=True, type=Path, help='directory containing the stock ability HUD, button hint and center modifier layouts')
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'source')
    args = parser.parse_args()
    layout = args.layout.read_text(encoding='utf-8-sig')
    root = ET.fromstring(layout)
    if 'HudSettingsButton' in layout or 'SettingsOverlay' in layout:
        raise ValueError('Input already contains the settings overlay; use an unmodified game layout')
    if root.find('scripts') is not None:
        raise ValueError('Stock escape menu already has scripts; review the new game layout')
    hud_scripts = script_includes(HUD_SCRIPTS)
    layout = include_overlay_resources(layout, script_includes(MENU_SCRIPTS))
    layout = replace_once(layout, '</styles>', f'\t{KILLSTREAK_STYLE}\n\t</styles>', 'escape menu styles closing tag')
    marker = '<Button id="changehero" class="nav_menu_item primary"'
    layout = replace_once(
        layout, marker,
        '<Panel id="EscapeMenuActions" hittest="false">\n\t\t\t\t\t'
        + fragment('play-button.xml') + '\n\t\t\t\t\t'
        + fragment('watch-button.xml') + '\n\t\t\t\t\t'
        + marker + ' hittestchildren="false"',
        'change hero button',
    )
    layout = replace_once(layout, '<Panel id="SubOptions">', '<Panel id="SubOptions" hittest="false">', 'suboptions panel')
    marker = '\n\t\t\t</Panel>\n\t\t</Panel>\n\t\t<CitadelPrivilegedFeatures'
    layout = replace_once(layout, marker, '\n\t\t\t\t</Panel>' + marker, 'end of left menu')
    marker = '<Panel class="SettingsRow">'
    layout = replace_once(layout, marker, fragment('menu-button.xml') + '\n\t\t\t\t\t' + marker, 'settings row')
    layouts = {
        **party_layouts(args.classic_bars_stock),
        'hud_escape_menu.xml': layout,
        'popups/hemlock.xml': include_overlay_resources(
            '<root><styles><include src="s2r://panorama/styles/citadel_base_styles.vcss" />'
            + KILLSTREAK_STYLE + '</styles>'
            '<Panel class="PopupPanel HemlockPopup" popupbackground="none" acceptsfocus="true" '
            'onload="openSettingsOverlay()" oncancel="handleEscapeMenuCancel()">'
            + fragment('window.xml') + '</Panel></root>', script_includes(POPUP_SCRIPTS),
        ),
        'hud.xml': patch_hud(args.hud.read_text(encoding='utf-8-sig'), hud_scripts, HUD_ONLOAD),
        'hud_minimap.xml': patch_minimap(args.minimap.read_text(encoding='utf-8-sig')),
        f'{TOP_BAR_LAYOUT}.xml': patch_top_bar(args.top_bar.read_text(encoding='utf-8-sig')),
        f'{TOP_BAR_PLAYER_LAYOUT}.xml': patch_top_bar_player(args.top_bar_player.read_text(encoding='utf-8-sig')),
        f'{HERO_BADGE_LAYOUT}.xml': patch_hero_badge(args.hero_badge.read_text(encoding='utf-8-sig')),
        f'{DATA_FEED_INFO_LAYOUT}.xml': patch_data_feed_info(args.data_feed_info.read_text(encoding='utf-8-sig')),
        f'{GAME_ANNOUNCEMENTS_LAYOUT}.xml': patch_game_announcements(args.game_announcements.read_text(encoding='utf-8-sig')),
        f'{COLOR_PICKER_LAYOUT}.xml': patch_color_picker(args.color_picker.read_text(encoding='utf-8-sig')),
        f'{SHOP_LAYOUT}.xml': include_aspect_style(args.shop.read_text(encoding='utf-8-sig'), SHOP_LAYOUT),
        f'{SHOP_BUILD_CATEGORY_LAYOUT}.xml': include_aspect_style(
            args.shop.with_name(f'{SHOP_BUILD_CATEGORY_LAYOUT}.xml').read_text(encoding='utf-8-sig'),
            SHOP_BUILD_CATEGORY_LAYOUT,
        ),
        f'{SHOP_FILTERED_LAYOUT}.xml': patch_shop_categories(
            (args.shop_filtered or args.shop.with_name(f'{SHOP_FILTERED_LAYOUT}.xml')).read_text(encoding='utf-8-sig'),
            SHOP_FILTERED_LAYOUT,
        ),
        f'{SHOP_RECOMMENDED_LAYOUT}.xml': patch_shop_categories(
            (args.shop_recommended or args.shop.with_name(f'{SHOP_RECOMMENDED_LAYOUT}.xml')).read_text(encoding='utf-8-sig'),
            SHOP_RECOMMENDED_LAYOUT,
        ),
        f'{SHOP_MOD_VIEW_LAYOUT}.xml': include_aspect_style(
            (args.shop_mod_view or args.shop.with_name(f'{SHOP_MOD_VIEW_LAYOUT}.xml')).read_text(encoding='utf-8-sig'),
            SHOP_MOD_VIEW_LAYOUT,
        ),
        f'{SHOP_TOOLTIP_LAYOUT}.xml': include_aspect_style(
            (args.shop_tooltip or args.shop.parent / f'{SHOP_TOOLTIP_LAYOUT}.xml').read_text(encoding='utf-8-sig'),
            SHOP_TOOLTIP_LAYOUT,
        ),
        'popups/popup_settings.xml': patch_settings(args.settings.read_text(encoding='utf-8-sig')),
        'hud_objective_health.xml': patch_objective_health(
            (args.classic_bars_stock / 'hud_objective_health.xml').read_text(encoding='utf-8-sig'),
        ),
        f'{UNIT_STATUS_LAYOUT}.xml': patch_unit_status(
            (args.classic_bars_stock / f'{UNIT_STATUS_LAYOUT}.xml').read_text(encoding='utf-8-sig'),
        ),
        f'{BUTTON_HINT_LAYOUT}.xml': include_overlay_style(
            (args.classic_bars_stock / f'{BUTTON_HINT_LAYOUT}.xml').read_text(encoding='utf-8-sig'),
        ),
        'hud_event_indicator.xml': replace_once(
            (args.classic_bars_stock / 'hud_event_indicator.xml').read_text(encoding='utf-8-sig'),
            '</styles>', '<include src="s2r://panorama/styles/crosshair-souls.vcss" /></styles>',
            'soul pickup indicator styles',
        ),
        **{
            f'{name}.xml': (
                include_aspect_style(
                    include_overlay_style((args.classic_bars_stock / f'{name}.xml').read_text(encoding='utf-8-sig')),
                    name,
                ) if name in ASPECT_STYLES else
                include_overlay_style((args.classic_bars_stock / f'{name}.xml').read_text(encoding='utf-8-sig'))
            )
            for name in SWAP_STYLE_LAYOUTS
        },
        f'{AIR_MOVE_LAYOUT}.xml': include_reticle_icon_style(
            (args.classic_bars_stock / f'{AIR_MOVE_LAYOUT}.xml').read_text(encoding='utf-8-sig'),
        ),
        f'{GUN_LAYOUT}.xml': patch_gun(
            (args.classic_bars_stock / f'{GUN_LAYOUT}.xml').read_text(encoding='utf-8-sig'),
        ),
    }
    for layout in layouts.values():
        ET.fromstring(layout)
    output = args.output.resolve()
    target = output / 'panorama'
    for name, layout in layouts.items():
        path = target / 'layout' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(layout, encoding='utf-8')
    for path in args.item_layouts:
        item_layout = include_overlay_style(path.read_text(encoding='utf-8-sig'))
        ET.fromstring(item_layout)
        (target / 'layout' / path.name).write_text(item_layout, encoding='utf-8')
    for name in CLASSIC_BAR_LAYOUTS:
        relative_path = Path(f'{name}.xml')
        stock = (args.classic_bars_stock / relative_path).read_text(encoding='utf-8-sig')
        patched = patch_classic_bar(stock, name)
        ET.fromstring(patched)
        path = target / 'layout' / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(patched, encoding='utf-8')
    for directory, resources in (
        ('styles', (ROOT / 'src' / f'{name}.vcss' for name in MOD_STYLES)),
        ('scripts', (ROOT / 'src' / f'{name}.vts' for name in SCRIPTS)),
        ('images', (ROOT / 'src' / 'images' / name for name in MOD_IMAGES)),
    ):
        destination = target / directory
        destination.mkdir(parents=True, exist_ok=True)
        for path in resources:
            output_path = destination / path.name
            shutil.copyfile(path, output_path)
    print(f'Prepared source in {output}; no compiled addon was produced.')

if __name__ == '__main__':
    main()

