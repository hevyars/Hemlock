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
from prepare import (
    AIR_MOVE_LAYOUT, ASPECT_STYLES, BUTTON_HINT_LAYOUT, CENTER_MODIFIER_LAYOUT, CLASSIC_BAR_LAYOUTS, COMPACT_ASPECT_BUTTON,
    CLASSIC_PROGRESS_LAYOUTS, COLOR_PICKER_LAYOUT, DATA_FEED_INFO_LAYOUT, FARM_SPAWN_STYLE, GAME_ANNOUNCEMENTS_LAYOUT,
    GUN_LAYOUT, GUN_ONLOAD, GUN_SCRIPTS, HERO_BADGE_LAYOUT, HIT_MARKER_LINES,
    HUD_ONLOAD, HUD_SCRIPTS, ITEM_LAYOUTS, MENU_SCRIPTS, POPUP_SCRIPTS, MOD_IMAGES, MOD_STYLES, RELOAD_EFFECT_STYLE,
    RETICLE_COLOR_PICKER_STYLE, RETICLE_ICON_STYLE, SCRIPTS, SHOP_BUILD_CATEGORY_LAYOUT, SHOP_FILTERED_LAYOUT, SHOP_LAYOUT, SHOP_MOD_VIEW_LAYOUT,
    SHOP_RECOMMENDED_LAYOUT, SHOP_TOOLTIP_LAYOUT, SWAP_STYLE_LAYOUTS, TOP_BAR_LAYOUT, TOP_BAR_PLAYER_LAYOUT, UNIT_STATUS_LAYOUT, VIDEO_SCRIPTS,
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
LAYOUTS = ('hud_escape_menu', 'hud', 'hud_minimap', 'hud_objective_health', 'hud_event_indicator', TOP_BAR_LAYOUT, TOP_BAR_PLAYER_LAYOUT, HERO_BADGE_LAYOUT,
           DATA_FEED_INFO_LAYOUT, GAME_ANNOUNCEMENTS_LAYOUT, COLOR_PICKER_LAYOUT, SHOP_LAYOUT,
           SHOP_BUILD_CATEGORY_LAYOUT, SHOP_FILTERED_LAYOUT, SHOP_RECOMMENDED_LAYOUT, SHOP_MOD_VIEW_LAYOUT, SHOP_TOOLTIP_LAYOUT,
           *ITEM_LAYOUTS, *SWAP_STYLE_LAYOUTS, 'citadel_party', 'popups/popup_join_or_create_party',
           'popups/popup_settings', *CLASSIC_BAR_LAYOUTS, GUN_LAYOUT, BUTTON_HINT_LAYOUT, AIR_MOVE_LAYOUT, UNIT_STATUS_LAYOUT)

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
    shorter = re.sub(r'<([\w.-]+)(\s[^<>]*?)?(?<!/)></\1>', r'<\1\2/>', compact.replace(' />', '/>'))
    # Apostrophes in double-quoted XML attributes do not need an entity.
    if "='" not in shorter:
        shorter = shorter.replace('&apos;', "'")
    if ET.tostring(ET.fromstring(compact)) == ET.tostring(ET.fromstring(shorter)):
        return shorter
    return compact


# Only static Hemlock classes. Keep native selectors, IDs and script hooks intact.
MENU_CLASSES = {
    name: f'hm{i:x}' for i, name in enumerate((
        'SettingsToggle', 'ToggleSetting', 'SettingsSliderTrack', 'SettingInfo',
        'SettingName', 'SettingsOptionGroupContent', 'SettingsOptionGroupHeading',
        'SettingsOptionGroupTitle', 'SettingsOptionColumn', 'SettingsTabRow',
        'SettingsTabLabel', 'SettingsTabButton', 'SettingsCooldownColumn',
    ))
}
MENU_CLASS_PATTERN = re.compile(r'(?<=\.)(' + '|'.join(MENU_CLASSES) + r')(?![\w-])')


def private_ui_alias(index):
    # Uppercase second letter keeps this namespace separate from hm/hp
    # and from generated selector prefixes. All aliases remain reversible.
    alphabet = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
    group, offset = divmod(index, len(alphabet))
    return 'h' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[group] + alphabet[offset]


HUD_CLASSES = {
    'HudSettingsRoot': 'hmR',
    'HudCompactAspect': 'hmA',
    'SwapItemsAndMap': 'hmS',
    'ShowEnemyHealthRings': 'hmH',
    'HemlockMapTargeting': 'hmT',
    'HemlockSimpleEnemyHP': 'hmE',
    'HemlockStyledUnit': 'hmU',
    'HemlockEnemyHPExtra': 'hmX',
    'KillStreakAnim_none': 'hmK',
    'HudAspect5x4': 'hmF',
    'HemlockCompactAbilities': 'hmP',
    'HemlockTintedAbilities': 'hmI',
    # Private, literal names only. Dynamic names (e.g. Settings + tab + Pane),
    # game selectors, storage keys and event names must stay intact.
    **{name: private_ui_alias(i) for i, name in enumerate((
        'SettingsOptionGroup', 'SettingsSliderValue', 'SectionPage',
        'SectionPair', 'HpOption', 'HitPreviewLine', 'StatusPreviewIcon',
        'KillStreakControl', 'IndicatorOptions', 'SettingsResetPrompt', 'SettingsResetLabel',
        'AlignedPreview', 'PreviewLayout', 'SettingsPane', 'SectionNav',
        'SettingsWindow', 'SettingsWindowBody', 'SettingsShell', 'SettingsOverlay',
        'SettingsTitleBar', 'SettingsDragHandle', 'SettingsTitleLogo', 'SettingsTitleHem',
        'SettingsTitleLock', 'SettingsTitleLockText', 'ClassicAbilityBarsToggle',
        'ClassicBarSource', 'ClassicColumnReady', 'ClassicBarColumn', 'ClassicBarTrack',
        'ClassicBarName', 'ClassicColumnRow', 'ClassicColumnFill', 'ClassicColumnStatus',
        'HemlockReloadTimer', 'HemlockColorPicker', 'HemlockShopTreeHeader',
        'HemlockShopTreeHeaderInset', 'HemlockRiftSpawnAlert', 'HemlockInlineColorReady',
        'HemlockTabZoom', 'HemlockMarkerReady', 'HemlockMapPreview', 'HemlockTargetLayoutPending',
        'HemlockNormalSwap', 'HemlockNormalReady', 'HemlockOpen', 'HemlockReloadColorInline',
        'HemlockHexValue', 'HemlockHpReady', 'HemlockAnnouncementTitle',
        'HemlockAnnouncementDescription', 'HemlockHiddenItem', 'HemlockNormalHeroImage',
        'HemlockKillStreakPlayer', 'HemlockPendingDeath', 'HemlockReloadEffect',
        'HemlockHideReloadRing', 'HemlockStatusIconColorInline', 'HemlockSoulTint',
        'HemlockLaneMark', 'HemlockLaneStroke', 'HemlockHealthKnown', 'HemlockReloadTimed',
        'HemlockJarNeck', 'HemlockTopBarExtraRow', 'HemlockLaneIcon', 'HemlockLaneGlyph',
        'HemlockGameAnnouncement', 'HemlockWaitForHealth',
        'HitMarkerPreviewReticle', 'HitMarkerPreview', 'HitMarkerControls', 'HitMarkerSample',
        'DisableKillStreakAnimations', 'ShowCrosshairPassiveItems', 'ShowCrosshairActiveItems',
        'SwapItemsAndMapToggle', 'SimpleEnemyHealthbarToggle', 'EnemyCreepHealthbarToggle',
        'ShowEnemyHealthRingsToggle', 'ShowFarmSpawnAlertsToggle', 'HideoutTestingToolsToggle',
        'AlwaysShowPartyIconToggle', 'HideInvestmentBarsToggle', 'ShowUltimateTimerToggle',
        'ShowTeamSoulsDiffToggle', 'ShowMidBossTimerToggle', 'ShowRuneTimersToggle',
        'ShowRiftTimerToggle', 'HideItemGridToggle', 'AutoPartyLaneToggle', 'HideReloadRingToggle',
        'HpStylePicker', 'HpStyleList', 'HpDemoTrack', 'HpDemoFill',
        'SettingsTitleCredit', 'CustomReticleColorEditor',
        'HemlockPortrait', 'HemlockIdolAnchor', 'HemlockObjectiveTint',
        'EnemyHealthRing', 'EnemyHealthTrack', 'EnemyHealthArc',
        'HideoutTestingToolsEnabled', 'SettingsResetButton', 'SettingsPopupShade',
        'CrosshairItemRow', 'CrosshairPassiveItems', 'CrosshairActiveItems',
        'HideCrosshairItemRow', 'HideCrosshairPassiveItems', 'HideCrosshairActiveItems',
        'KillStreakColorDismiss', 'PreviewCriticalHitButton', 'KillStreakCustomColor',
        'PaletteOpen', 'PaletteRow', 'PaletteCell', 'PaletteChip', 'PaletteAction',
        'HpStyleMenuOpen', 'HpStyleRow', 'HpStylePreview', 'HpDemoNumber', 'HpDemoDamage',
        'HpColorOptions', 'HpColorOptionsRow', 'EnemyHpPickers', 'EnemyHpOptionsRow',
        'SettingsRowControl', 'SettingsSlider', 'SettingsSliderCell', 'SettingsSliderCellLast',
        'SettingsSliderCellFilled', 'SettingsSliderCellBaseSize', 'SettingsButtonPressed',
        'SettingsResetPending', 'SettingsTabs', 'SettingsMirror', 'SettingsResetRow',
        'KillStreakColorPicker', 'KillStreakColorPickerMenu', 'KillStreakColorOptions',
        'KillStreakColorMenuOpen', 'KillStreakControls', 'KillStreakAnimationControl',
        'SharedColorPicker', 'SharedColorPickerMenu', 'SharedColorOptions', 'SharedColorMenuOpen',
        'CustomReticleColorOpen', 'HitMarkersEnabled', 'HitMarkerPreviewColumn', 'HitPreviewStage',
        'PreviewMovement', 'PreviewJump', 'PreviewDash', 'CrosshairStatusRow',
        'MinimapTabZoomSetting', 'MinimapTabZoomDisabled', 'ShowMinimapMidBossTimer',
        'ClassicModifier', 'ClassicSourceName', 'ClassicBarStacks', 'ClassicProgress',
        'ClassicAbilityFill', 'ClassicAbilityLabel', 'HideItemGrid',
        'NativeAbilityProgress', 'TextAbilityProgress', 'SectionActive',
        'SettingsSliderTrackReady', 'SegmentPositionsReady', 'SettingsSliderPulse',
        'SettingsSliderPulseTail', 'MinimapTabZoomToggle', 'RuneTimers', 'RuneTimersUnavailable',
        'TeamSoulsDiff', 'TeamSoulsDiffLabel', 'TeamSoulsDiffLive', 'HideTeamSoulsDiff',
        'UltimateCountdown', 'HideUltimateTimers', 'FarmSpawnAlerts', 'FarmSpawnAlert',
        'FarmSpawnItems', 'FarmSpawnItem', 'FarmSpawnIcon', 'FarmSpawnTitle', 'FarmMapIcon',
        'FarmCrateIcon', 'FarmSmallCampIcon', 'FarmMediumCampIcon', 'FarmLargeCampIcon',
        'HeroColorPicker', 'HeroColorList', 'HeroColorRow', 'HeroColorValue', 'HeroColorLabel',
        'HeroColorOption', 'GlobalColorOption', 'HeroColorMenuOpen', 'SharedColorToggle',
        'SharedColorContent', 'SharedColorValue', 'SharedColorSwatch',
        'TitleLockWaveActive', 'TitleLockSliceVisible', 'TitleLockMinimap', 'TitleLockInterface',
        'SettingsTitleLockSlice', 'StatusPreview', 'StatusIconsSynced', 'StockIconBackground',
        'HideMinimapLocation', 'HideMinimapLocationToggle', 'PreviewHeld', 'PreviewParry',
    ))},
}

# Color editors concatenate their prefix and suffix at runtime. Keep those
# suffixes intact in XML, style rules, and literal script references.
for index, prefix in enumerate(('AbilityIconColor', 'StatusIconColor', 'HealthBarColor',
                                'EnemyHpColor', 'ReloadColor')):
    for suffix in ('', 'Picker', 'PickerMenu', 'Options', 'Value', 'Toggle', 'MenuOpen'):
        HUD_CLASSES[prefix + suffix] = f'hc{index}{suffix}'

# Alias both the JS prefix and each matching CSS selector. Generated class
# names must still resolve when Panorama appends the selected value at runtime.
for prefix, alias in (
    ('KillStreakColor_', 'hk_'), ('HemlockReloadColor_', 'hr_'),
    ('HemlockStatusIconColor_', 'hs_'), ('LocalIconSize', 'hl_'), ('EnemyIconSize', 'he_'),
):
    HUD_CLASSES[prefix] = alias
    for suffix in ('white', *range(0, 360, 5)):
        HUD_CLASSES[f'{prefix}{suffix}'] = f'{alias}{suffix}'


# Terser reserves XML handlers. Shorten the private popup entry points in
# both XML and JS using the same reversible table as the HUD selectors.
popup_hooks = sorted(set(re.findall(
    r'\bon\w+="([a-z]\w{7,})(?=[.(])', (ROOT / 'src/window.xml').read_text(encoding='utf-8-sig')
)))
HUD_CLASSES.update({name: f'hp{i:x}' for i, name in enumerate(popup_hooks)})

HUD_ORIGINAL = {short: name for name, short in HUD_CLASSES.items()}
HUD_TOKEN = re.compile(r'\b(?:' + '|'.join((*HUD_CLASSES, *HUD_ORIGINAL)) + r')\b')


def compact_hud_classes(text):
    def shorten(match):
        if match[0] in HUD_ORIGINAL:
            raise ValueError(f'Class alias already used: {match[0]}')
        return HUD_CLASSES[match[0]]
    return HUD_TOKEN.sub(shorten, text)


def restore_hud_names(text):
    return HUD_TOKEN.sub(lambda m: HUD_ORIGINAL.get(m[0], m[0]), text)


def compact_style(text):
    text = re.sub(r'/\*[\s\S]*?\*/', '', text)
    # Inline literal menu constants only, keeping expressions and imports intact.
    literals = re.compile(r'^@define ((?:settings|crosshair|hitPreview|minimap)\w+):\s*(\d+px|#[0-9a-fA-F]{6});$', re.M)
    values = dict(literals.findall(text))
    text = literals.sub('', text)
    if values:
        text = re.sub(r'\b(?:' + '|'.join(values) + r')\b', lambda m: values[m[0]], text)
    text = MENU_CLASS_PATTERN.sub(lambda m: MENU_CLASSES[m[0]], text)
    compact = '\n'.join(line.strip() for line in text.splitlines() if line.strip())
    compact = re.sub(r'^([a-z][a-z-]*:)[ \t]+([^\n]+;)$', r'\1\2', compact, flags=re.M)
    # Keep descendant selector spaces and quoted strings intact.
    compact = re.sub(r'''("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\s*([{},;])\s*''',
                     lambda m: m[1] or m[2], compact)
    return re.sub(r'([;{][a-z][a-z-]*:) +', r'\1', compact)


JS_KEYWORDS = {
    'break', 'case', 'catch', 'continue', 'debugger', 'default', 'delete', 'do', 'else',
    'finally', 'for', 'function', 'if', 'in', 'instanceof', 'new', 'return', 'switch',
    'this', 'throw', 'try', 'typeof', 'var', 'void', 'while', 'with', 'class', 'const',
    'enum', 'export', 'extends', 'import', 'super', 'implements', 'interface', 'let',
    'package', 'private', 'protected', 'public', 'static', 'yield', 'null', 'true',
    'false', 'undefined', 'NaN', 'Infinity', 'arguments', 'eval',
}


def mangle_tokens(tokens):
    """Safely rename function-local vars and params without touching globals or properties."""
    all_ids = {val for kind, val in tokens if kind == 'id'}
    colon_ids = {
        tokens[k][1] for k in range(len(tokens) - 1)
        if tokens[k][0] == 'id' and tokens[k + 1][1] == ':'
    }

    def short_names():
        chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$'
        for c in chars:
            if c not in JS_KEYWORDS and c not in all_ids:
                yield c
        for c1 in chars:
            for c2 in chars + '0123456789':
                name = c1 + c2
                if name not in JS_KEYWORDS and name not in all_ids:
                    yield name

    n = len(tokens)
    scopes = []
    stack = [{'start': 0, 'locals': set(), 'brace_depth': 0, 'is_func': False}]
    brace_depth = 0
    i = 0
    while i < n:
        kind, val = tokens[i]
        if kind == 'id' and val == 'function':
            j = i + 1
            func_name = None
            if j < n and tokens[j][0] == 'id':
                func_name = tokens[j][1]
                j += 1
            if j < n and tokens[j][1] == '(':
                params = []
                k = j + 1
                while k < n and tokens[k][1] != ')':
                    if tokens[k][0] == 'id':
                        params.append(tokens[k][1])
                    k += 1
                if k + 1 < n and tokens[k + 1][1] == '{':
                    if func_name and stack[-1]['is_func']:
                        stack[-1]['locals'].add(func_name)
                    scope = {
                        'start': j,
                        'locals': set(params),
                        'brace_depth': brace_depth,
                        'is_func': True,
                    }
                    stack.append(scope)
                    scopes.append(scope)
                    i = k + 1
                    continue
        if val == '{':
            brace_depth += 1
        elif val == '}':
            brace_depth -= 1
            if stack[-1]['is_func'] and brace_depth == stack[-1]['brace_depth']:
                stack[-1]['end'] = i
                stack.pop()
        elif kind == 'id' and val == 'var' and stack[-1]['is_func']:
            j = i + 1
            paren = 0
            while j < n:
                tk, tv = tokens[j]
                if tv in '([':
                    paren += 1
                elif tv in ')]':
                    if paren == 0:
                        break
                    paren -= 1
                elif paren == 0 and tv in ';{}':
                    break
                elif paren == 0 and tk == 'id':
                    prev = j - 1
                    while prev > i and tokens[prev][0] == 'nl':
                        prev -= 1
                    if prev == i or tokens[prev][1] == ',':
                        stack[-1]['locals'].add(tv)
                j += 1
        i += 1

    for s in scopes:
        if 'end' not in s:
            continue
        s['locals'] = {
            name for name in s['locals']
            if name not in JS_KEYWORDS and name not in colon_ids and len(name) > 2
        }

    token_map = [{} for _ in range(n)]
    for idx_s, s in enumerate(scopes):
        if 'end' not in s:
            continue
        overlapping = set()
        used_in_enclosing = set()
        for idx_o, o in enumerate(scopes):
            if idx_o != idx_s and 'end' in o:
                if o['start'] <= s['start'] and s['end'] <= o['end']:
                    overlapping.update(o['locals'])
                    used_in_enclosing.update(o.get('mapped', ()))
                elif s['start'] <= o['start'] and o['end'] <= s['end']:
                    overlapping.update(o['locals'])
        local_gen = (name for name in short_names() if name not in used_in_enclosing)
        mapping = {}
        freq = {}
        for idx in range(s['start'], s['end'] + 1):
            tk, tv = tokens[idx]
            if tk == 'id' and tv in s['locals'] and tv not in overlapping and (idx == 0 or tokens[idx - 1][1] != '.'):
                freq[tv] = freq.get(tv, 0) + 1
        for name, _ in sorted(freq.items(), key=lambda x: -x[1]):
            short = next(local_gen, None)
            if short and len(short) < len(name):
                mapping[name] = short
        s['mapped'] = set(mapping.values())
        if mapping:
            for idx in range(s['start'], s['end'] + 1):
                token_map[idx].update(mapping)

    result = []
    for idx, (kind, val) in enumerate(tokens):
        if kind == 'id' and (idx == 0 or tokens[idx - 1][1] != '.') and val in token_map[idx]:
            result.append((kind, token_map[idx][val]))
        else:
            result.append((kind, val))
    return result


def compact_script(text):
    """Minify JS in pure Python when Terser is unavailable, preserving strings, regexes, and ASI."""
    tokens = []
    i = 0
    n = len(text)
    regex_prev = set('=(,[!&|?:;{}+-*%/<>~^\n')
    regex_keywords = {'return', 'throw', 'case', 'delete', 'void', 'typeof', 'in', 'instanceof', 'new', 'else'}
    last_word = ''
    prev_char = ''

    def is_id(ch):
        return ch.isalnum() or ch in '_$'

    while i < n:
        ch = text[i]
        if ch in ' \t\r':
            i += 1
        elif ch == '\n':
            if not tokens or tokens[-1][0] != 'nl':
                tokens.append(('nl', '\n'))
            i += 1
        elif ch == '/' and i + 1 < n and text[i + 1] == '/':
            i += 2
            while i < n and text[i] != '\n':
                i += 1
        elif ch == '/' and i + 1 < n and text[i + 1] == '*':
            i += 2
            while i + 1 < n and not (text[i] == '*' and text[i + 1] == '/'):
                i += 1
            i += 2
        elif ch in ('"', "'", '`'):
            quote = ch
            j = i + 1
            while j < n:
                if text[j] == '\\':
                    j += 2
                elif text[j] == quote:
                    j += 1
                    break
                else:
                    j += 1
            tok = text[i:j]
            tokens.append(('str', tok))
            prev_char = quote
            last_word = ''
            i = j
        elif ch == '/' and (not tokens or prev_char in regex_prev or last_word in regex_keywords):
            j = i + 1
            in_class = False
            while j < n:
                c = text[j]
                if c == '\\':
                    j += 2
                elif c == '[':
                    in_class = True
                    j += 1
                elif c == ']':
                    in_class = False
                    j += 1
                elif c == '/' and not in_class:
                    j += 1
                    while j < n and text[j].isalpha():
                        j += 1
                    break
                else:
                    j += 1
            tok = text[i:j]
            tokens.append(('regex', tok))
            prev_char = tok[-1]
            last_word = ''
            i = j
        elif is_id(ch):
            j = i + 1
            while j < n and is_id(text[j]):
                j += 1
            tok = text[i:j]
            tokens.append(('id', tok))
            prev_char = tok[-1]
            last_word = tok
            i = j
        else:
            kind = 'close' if ch in ')]}' else ('open' if ch in '([{' else 'op')
            if ch == ';':
                kind = 'semi'
            tokens.append((kind, ch))
            prev_char = ch
            last_word = ''
            i += 1

    tokens = mangle_tokens(tokens)

    out = []
    prev_kind = ''
    prev_ch = ''
    pending_nl = False
    for kind, val in tokens:
        if kind == 'nl':
            pending_nl = True
            continue
        tok_kind = 'id' if kind in ('id', 'str', 'regex') else kind
        first_ch = val[0]
        last_ch = val[-1]
        if out:
            if pending_nl and (
                prev_kind in ('id', 'close') or (prev_ch in '+-' and len(out) >= 2 and out[-2] == prev_ch)
            ) and tok_kind in ('id', 'open') and first_ch not in '.[':
                out.append('\n')
            elif (prev_kind == 'id' and tok_kind == 'id') or (
                (prev_ch == '+' and first_ch == '+') or (prev_ch == '-' and first_ch == '-')
            ):
                out.append(' ')
        out.append(val)
        prev_kind = tok_kind
        prev_ch = last_ch
        pending_nl = False
    return ''.join(out)


def prepare_scripts(source, names, terser=None, minify=True):
    scripts = {name: (source / 'scripts' / f'{name}.vts').read_text(encoding='utf-8-sig')
               for name in names}
    if not terser:
        return {name: compact_script(text) for name, text in scripts.items()} if minify else scripts
    # Reserve every identifier used by any layout, including inline event handlers.
    reserved = sorted({word for path in (source / 'layout').rglob('*.xml')
                       for word in re.findall(r'[\w$]+', path.read_text(encoding='utf-8-sig'))})
    result = subprocess.run(
        ['node', Path(__file__).with_name('minify.mjs'), terser.resolve()],
        input=json.dumps(dict(scripts=scripts, reserved=reserved)), stdout=subprocess.PIPE, encoding='utf-8', check=True)
    return json.loads(result.stdout)



def validate_layouts(layouts):
    escape = ET.parse(layouts / 'hud_escape_menu.xml').getroot()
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
    unit_status = ET.parse(layouts / f'{UNIT_STATUS_LAYOUT}.xml').getroot()
    player_health = ET.parse(layouts / 'hud_health.xml').getroot()
    indicator = ET.parse(layouts / 'hud_event_indicator.xml').getroot()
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
    if escape.find('.//*[@id="SettingsOverlay"]') is not None:
        raise ValueError('Hemlock must be independent of Escape')
    menu = ET.parse(layouts / 'popups/hemlock.xml').getroot()
    # Validate the same selectors on source and decompiled layouts.
    original = {short: name for name, short in MENU_CLASSES.items()}
    for node in menu.iter():
        if node.get('class') in original:
            node.set('class', original[node.get('class')])
    if hud.find('.//*[@id="SettingsOverlay"]') is not None:
        raise ValueError('Hemlock must be hosted by the popup manager')
    shell = './Panel[@onload="openSettingsOverlay()"][@oncancel="handleEscapeMenuCancel()"][@popupbackground="none"]/Panel[@id="SettingsOverlay"][@hittest="true"]/Panel[@id="SettingsShell"]'
    window = shell + '/Panel[@id="SettingsWindow"]'
    header = window + '/Panel[@id="SettingsTitleBar"]'
    drag_handle = header + '/Panel[@id="SettingsDragHandle"][@draggable="true"][@hittest="true"]'
    title = menu.findall(drag_handle + '/Panel[@id="SettingsTitleLogo"][@draggable="true"][@hittest="true"][@hittestchildren="false"]')
    if (len(title) != 1 or title[0].get('onactivate') is not None
            or [(node.tag, node.get('id'), node.get('hittest')) for node in title[0]]
            != [('Panel', 'SettingsTitleHem', 'false'), ('Panel', 'SettingsTitleLock', 'false')]
            or title[0].find(
                './Panel[@id="SettingsTitleLock"][@hittestchildren="false"]'
                '/Panel[@id="SettingsTitleLockText"][@class="SettingsTitleLockText"][@hittest="false"]'
            ) is None):
        raise ValueError('Expected HEM and animated LOCK masks in the draggable title bar')
    body = window + '/Panel[@id="SettingsWindowBody"]'
    content = body + '/Panel[@id="SettingsContent"]'
    general = content + '/Panel[@id="SettingsGeneralPane"]'
    bottom_bar = general + '/Panel[@id="PageBottomBar"]'
    camera = general + '/Panel[@id="PageCamera"]/Panel[@id="CameraSettings"]'
    hud_colors = general + '/Panel[@id="PageCamera"]//Panel[@id="HeroColorRow"]'
    health_bar = general + '/Panel[@id="PageHealth"]/Panel[@id="HealthBarSettings"]'
    map_pane = content + '/Panel[@id="SettingsMinimapPane"]'
    crosshair = content + '/Panel[@id="SettingsInterfacePane"]'
    hit_editor = crosshair + '/Panel[@id="PageMarkers"]/Panel/Panel[@id="HitMarkerEditor"]'
    for parent, keys in (
        (general, ('TopBar', 'BottomBar', 'Health', 'Camera')),
        (map_pane, ('Layout', 'Heroes', 'Events')),
        (crosshair, ('Markers', 'Reload', 'Items')),
    ):
        for index, key in enumerate(keys):
            suffix = ' SectionActive' if index == 0 else ''
            button = menu.find(parent + f'/Panel[@class="SectionNav"]/Button[@id="Nav{key}"]')
            page = menu.find(parent + f'/Panel[@id="Page{key}"]')
            if (button is None or button.get('onactivate') != f"selectSettingsSection('{key}')"
                    or button.get('class') != 'SectionButton' + suffix
                    or len(button) != 1 or button.find('./Label[@text][@hittest="false"]') is None
                    or page is None or page.get('class') != 'SectionPage' + suffix):
                raise ValueError(f'Invalid settings section: {key}')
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
        (escape, './/Panel[@id="EscapeMenuActions"][@hittest="false"]/Button[@id="EscapePlayButton"][@hittestchildren="false"][@onactivate="CitadelShowPlayPage()"]/Label[@text="#menu_play"]'),
        (escape, './/Panel[@id="EscapeMenuActions"]/Button[@id="EscapeWatchButton"][@hittestchildren="false"][@onactivate="CitadelShowWatchPage( true )"]/Label[@text="#menu_watch"]'),
        (escape, './/Panel[@id="EscapeMenuActions"]/Button[@id="changehero"][@hittestchildren="false"][@onactivate="CitadelEscapeMenuChangeHero()"]/Label[@text="#menu_changehero"]'),
        (escape, './/Panel[@id="EscapeMenuActions"]/Panel[@id="SubOptions"][@hittest="false"]'),
        (escape, './/Button[@id="HudSettingsButton"][@onactivate="launchHemlock()"]/Label[@text="HEMLOCK"]'),
        (escape, './CitadelHudEscapeMenu/CitadelBindingButton[@id="EscapeButton"][@action="MenuBack"][@onactivate="CitadelResumePlaying()"]'),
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
        (menu, crosshair + '/Panel[@id="PageItems"]//ToggleButton[@id="StatusIconColorToggle"]'
              '[@onactivate="saveStatusIconColor()"]'),
        (menu, hit_editor + '/Panel[@id="HitMarkerPreviewColumn"]/ToggleButton[@id="HitMarkersEnabled"][@onactivate="hitMarkerEditor.saveEnabled()"]'),
        (menu, hit_editor + '/Panel[@id="HitMarkerPreviewColumn"]/Button[@id="PreviewCriticalHitButton"]'
               '[@onmousedown="hitMarkerEditor.setCriticalPreview(true)"]'
               '[@onmouseup="hitMarkerEditor.setCriticalPreview(false)"]'
               '[@onmouseout="hitMarkerEditor.setCriticalPreview(false)"]'
               '[@onblur="hitMarkerEditor.setCriticalPreview(false)"]'),
        (menu, preview_stage + '/Citadel_AbilityHUDElement_Gun[@id="HitMarkerPreviewReticle"][@is_reticle_preview="true"]'),
        (settings, './/Panel[@id="ReticlePreviewContainer"]/Citadel_AbilityHUDElement_Gun[@id="ReticlePreview"][@is_reticle_preview="true"]'),
        (menu, './/ToggleButton[@id="ShowRuneTimersToggle"][@onactivate="saveRuneTimerToggle()"]'),
        (menu, map_pane + '//ToggleButton[@id="ShowFarmSpawnAlertsToggle"][@onactivate="saveFarmSpawnAlertsToggle()"]'
                         '[@text="show map spawn alerts"]'),
        (menu, map_pane + '//ToggleButton[@id="MinimapTabZoomToggle"][@onactivate="saveMinimapTabZoomToggle()"]'),
        (menu, map_pane + '//ToggleButton[@id="ShowEnemyHealthRingsToggle"][@onactivate="saveEnemyHealthRingsToggle()"]'),
        (menu, map_pane + '//Slider[@id="MinimapTabZoom"][@enabled="false"]'),
        (menu, './/ToggleButton[@id="ShowMidBossTimerToggle"][@onactivate="saveMidBossTimerToggle()"]'),
        (menu, './/ToggleButton[@id="ShowUltimateTimerToggle"][@onactivate="saveUltimateTimerToggle()"]'),
        (menu, './/ToggleButton[@id="ShowTeamSoulsDiffToggle"][@onactivate="saveTeamSoulsDiffToggle()"]'),
        (menu, general + '//Panel[@id="GeneralTopBarColumn"]//ToggleButton[@id="ShowRiftTimerToggle"]'
                         '[@onactivate="saveRiftTimerToggle()"]'),
        (menu, './/ToggleButton[@id="SwapItemsAndMapToggle"][@onactivate="saveSwapItemsAndMapToggle()"]'),
        (menu, bottom_bar + '//Label[@class="SettingsOptionGroupTitle"][@text="abilities"]'),
        (menu, bottom_bar + '//ToggleButton[@id="HideItemGridToggle"][@onactivate="saveHideItemGrid()"]'),
        (menu, bottom_bar + '//ToggleButton[@id="HideInvestmentBarsToggle"][@onactivate="saveHideInvestmentBars()"]'),
        (menu, general + '//ToggleButton[@id="AlwaysShowPartyIconToggle"][@onactivate="savePartyIconVisibility()"]'),
        (menu, './/ToggleButton[@id="ClassicAbilityBarsToggle"][@onactivate="saveClassicAbilityBars()"]'),
        (menu, './/ToggleButton[@id="SimpleEnemyHealthbarToggle"][@onactivate="saveSimpleEnemyHealthbar()"]'),
        (menu, './/Panel[@id="EnemyHpOptions"]/ToggleButton[@id="EnemyCreepHealthbarToggle"][@onactivate="saveSimpleEnemyHealthbar()"]'),
        (menu, './/Button[@id="HpStylePicker"]/Panel[@id="HpStylePreview"]/Panel[@id="HpDemoTrack"]/Panel[@id="HpDemoFill"]'),
        (menu, shell + '/Panel[@id="HpStyleList"]'),
        (indicator, './styles/include[@src="s2r://panorama/styles/crosshair-souls.vcss"]'),
        (indicator, './Panel[@class="WindowRoot"]/Panel[@class="HudIndicatorContainer"]/Label[@id="Value"]'),
        (indicator, './Panel[@class="WindowRoot"]/Panel[@class="HudIndicatorContainer"]/Panel[@id="Image"]'),
        (player_health, './/Panel[@class="health_bar_border"]/Panel[@id="health_bar_frame"]'),
        *((player_health, f'.//Panel[@class="health_bar_border"]/ProgressBarWithMiddle[@id="{bar}"][@vertical="true"]')
          for bar in ('health_bar', 'pending_incoming_damage', 'pending_incoming_heal', 'shield_bar_2', 'ratking_armor_bar')),
        (unit_status, './Panel[@class="WindowRoot"][@onload="startSimpleEnemyHealthbarUnit()"]'
                      '//Panel[@id="UnitHealthbar"]/Panel[@id="UnitHealthbarInner"]/Panel[@id="unit_healthbar_lagging"]'),
        (unit_status, './/Panel[@id="unit_info_bg"]/Image[@id="unit_ult_ready_icon"]'),
        (unit_status, './styles/include[@src="s2r://panorama/styles/simple-enemy-healthbar.vcss"]'),
        (unit_status, './scripts/include[@src="s2r://panorama/scripts/simple-enemy-healthbar.vts"]'),
        (menu, general + '//Panel[@id="HideoutTestingToolsSetting"]/ToggleButton[@id="HideoutTestingToolsToggle"]'
                          '[@class="SettingsToggle"][@text="#HeroTesting_TestTools"][@onactivate="setHideoutTestingToolsVisible()"]'),
        (menu, general + '/Panel[@id="PageCamera"]//ToggleButton[@id="DisablePlayButtonToggle"][@onactivate="saveEscapeButtons()"]'),
        (menu, general + '/Panel[@id="PageCamera"]//ToggleButton[@id="DisableWatchButtonToggle"][@onactivate="saveEscapeButtons()"]'),
        (menu, general + '/Panel[@id="PageCamera"]//Label[@class="SettingsOptionGroupTitle"][@text="HUD color synchronization"]'),
        (menu, hud_colors + '/ToggleButton[@id="SharedColorToggle"][@class="SettingsToggle"][@onactivate="saveSharedColorToggle()"]'),
        (menu, hud_colors + '/Button[@id="HeroColorPicker"][@enabled="false"][@onactivate="heroColorEditor.toggleColorMenu()"]/Label[@id="HeroColorValue"]'),
        (menu, hud_colors + '/Button[@id="SharedColorPicker"][@enabled="false"][@onactivate="sharedColorEditor.toggleColorMenu()"]'
                            '/Panel[@id="SharedColorContent"]/Label[@id="SharedColorValue"]'),
        (menu, hud_colors + '/Button[@id="SharedColorPicker"]/Panel[@id="SharedColorContent"]/Panel[@id="SharedColorSwatch"]'),
        (menu, shell + '/Panel[@id="HeroColorList"]/Button[@id="GlobalColorOption"][@onactivate="selectHeroColors(false)"]'),
        (menu, shell + '/Panel[@id="HeroColorList"]/Button[@id="HeroColorOption"][@onactivate="selectHeroColors(true)"]/Label[@id="HeroColorLabel"]'),
        (hud, f'./CitadelHud[@onload="{HUD_ONLOAD}"]'),
        (hud, './CitadelHud/CitadelSettingsSlider[@id="HudAspectRatioMirror"][@convar="r_aspectratio"]'),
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
        (hud, './/Panel[@class="hideout_alt_interact"]/Panel[@id="HideoutAltInteractProgress"]'),
        (hud, './CitadelHud/Panel[@class="HudCore"]/CitadelHudHeroTesting[@id="hud_hero_testing"]'),
        (hud, './/GlobalClassListener[@id="minimap_persp"]//HudMinimap[@id="hud_minimap"]'),
        (minimap, './Panel[@class="HudMinimap"]/Panel[@id="RuneTimers"][@hittest="false"][@hittestchildren="false"]/Panel[@id="WestRune"]/Label'),
        (minimap, './Panel[@class="HudMinimap"]/Panel[@id="RuneTimers"]/Panel[@id="EastRune"]/Label'),
        (minimap, './snippets/snippet[@name="MinimapMidBossSnippet"]/Panel/Panel[@id="NextSpawnTimer"]/Label[@class="midboss_timer"][@text="{s:value}"]'),
        (minimap, './Panel[@class="HudMinimap"]/Panel[@id="RuneTimers"]/Panel[@id="MidBossTimer"]/Label[@id="MidBossClock"]'),
        (hud, './/CitadelHudTopBar[@id="TopBar"]'),
        (top_bar, './/Panel[@id="TeamsContainer"]'),
        (top_bar_player, './/CitadelHeroBadge[@id="HeroBadge"]'),
        (top_bar_player, './/Label[@class="HeroName"]'),
        (top_bar, './styles/include[@src="s2r://panorama/styles/settings-overlay.vcss"]'),
        (top_bar, './/Panel[@class="TeamNetworth"]/Panel[@id="TeamSoulsDiff"][@hittest="false"][@hittestchildren="false"]/Label[@id="TeamSoulsDiffLabel"]'),
        (top_bar, './/Panel[@class="TeamNetworth"]/Panel[@id="RiftTimer"][@class="Right"]'
                  '[@hittest="false"][@hittestchildren="false"]/Label[@id="RiftTimerLabel"]'),
        (minimap, './snippets/snippet[@name="MinimapKothSnippet"]/Panel[@class="map_button ability_castrange capture_point"]'),
        (top_bar, './/Panel[@id="RejuvenatorTimer"]/Label[@id="MidbossTimerLabel"][@class="midbossTimerLabel"][@text="{s:midboss_timer}"]'),
        (top_bar_player, './CitadelHudTopBarPlayer[@class="HemlockKillStreakPlayer"]'),
        (top_bar_player, './/Panel[@id="HeroContents"]//Panel[@id="HealthBar"]/Panel[@id="HealthBar_Contents"]/Panel[@id="HealthBar_Fill"]'),
        (minimap, './snippets/snippet[@name="MinimapPlayerSnippet"]/Panel[@class="map_button player"]'
                  '/Panel[@id="HemlockIdolAnchor"]/Panel[@id="HeldIdolImage"][@class="held_idol_image"]'),
        (minimap, './snippets/snippet[@name="MinimapPlayerSnippet"]/Panel[@class="map_button player"]/Panel[@id="EnemyHealthRing"]/Panel[@id="EnemyHealthArc"]'),
        (top_bar_player, './/Panel[@id="KillStreakContainer"]/ParticleScenePanel[@id="KillStreakParticlePanel"]'),
        (top_bar_player, './/Panel[@id="StatusRow"]/Panel[@id="UltimateStatusSlot"]/Panel[@id="UltimateStatus"]/Panel[@id="UltimateAbilityIconMini"]'),
        (top_bar_player, './/Panel[@id="StatusRow"]/Panel[@id="UltimateStatusSlot"]/Panel[@id="UltimateStatus"]/Panel[@id="UltimateStatusBG"]/Label[@id="UltimateCooldownValue"][@text="{i:ult_cooldown}"]'),
        (top_bar_player, './/Panel[@id="StatusRow"]/Panel[@id="UltimateStatusSlot"]/Label[@class="UltimateCountdown"][@hittest="false"]'),
        (data_feed_info, './/Panel[@id="KillerContainer"]/ParticleScenePanel[@id="KillStreakParticlePanel"]'),
        (hud, './/Panel[@id="AbilitiesContainer"]/CitadelHudPassiveAbilities[@id="hud_passive_items"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="CrosshairStatusRow"]'
              '/CitadelStatusEffect[@class="under_reticle"][@display_location="healthbar"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="CrosshairStatusRow"]'
              '/CitadelStatusEffect[@id="CrosshairBuffs"][@display_location="bottom_left"]'),
        (hud, './/CitadelStatusEffect[@display_location="bottom_left"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="CrosshairItemRow"]/CitadelHudPassiveAbilities[@id="CrosshairPassiveItems"]'),
        (hud, './/Panel[@id="gameplay_hud_alive"]/Panel[@id="CrosshairItemRow"]/ActiveAbilitiesMenu[@id="CrosshairActiveItems"]'),
    ):
        if len(root.findall(selector)) != 1:
            raise ValueError(f'Generated layout is missing a unique element: {selector}')
    killstreak = general + '/Panel[@id="PageTopBar"]/Panel[@id="KillStreakSettings"]'
    if menu.find(killstreak + '//ToggleButton[@id="DisableKillStreakAnimations"][@onactivate="killStreakEditor.saveDisabled()"]') is None:
        raise ValueError('Missing killstreak animation toggle')
    animation = killstreak + '//Panel[@id="KillStreakAnimationControl"]'
    picker = animation + '/Button[@id="KillStreakColorPicker"]/Label[@id="KillStreakColorValue"]'
    if menu.find(animation + '/DropDown') is not None:
        raise ValueError('Killstreak animation and colors must share a single picker')
    if len(menu.findall(picker)) != 1:
        raise ValueError('Expected one in-window killstreak color picker')
    for prefix in ('KillStreakColor', 'AbilityIconColor', 'StatusIconColor', 'ReloadColor',
                   'HealthBarColor', 'EnemyHpColor', 'SharedColor'):
        popup = shell + f'/Panel[@id="{prefix}PickerMenu"]'
        options = menu.findall(popup + f'/Panel[@id="{prefix}Options"][@hittest="false"]')
        if len(options) != 1 or len(options[0]):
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
    for prefix, group in (
        ('AbilityIconColor', bottom_bar),
        ('StatusIconColor', crosshair + '/Panel[@id="PageItems"]'),
        ('ReloadColor', crosshair + '/Panel[@id="PageReload"]'),
        ('HealthBarColor', health_bar + '/Panel[@class="SettingsOptionGroupContent"]'),
        ('EnemyHpColor', general + '/Panel[@id="PageHealth"]/Panel[@id="EnemyHealthBarSettings"]'),
    ):
        picker = group + f'//Button[@id="{prefix}Picker"][@enabled="false"]/Label[@id="{prefix}Value"]'
        toggle = group + f'//ToggleButton[@id="{prefix}Toggle"]'
        if any(len(menu.findall(selector)) != 1 for selector in (picker, toggle)):
            raise ValueError(f'Expected the {prefix} toggle and color picker')
    for root in (gun, air_moves):
        if len(root.findall(f'./styles/include[@src="{RETICLE_ICON_STYLE}"]')) != 1:
            raise ValueError('Expected the status icon stylesheet in the reticle layouts')
    for pane, sliders in (
        (bottom_bar, ('AbilityIconSize', 'AbilityIconOpacity')),
        (map_pane, ('MinimapHorizontal', 'MinimapVertical', 'MinimapOpacity', 'MinimapSize', 'MinimapTabZoom')),
        (map_pane + '/Panel[@id="PageHeroes"]/Panel[@id="MapIconsSection"]', ('MinimapLocalIconSize', 'MinimapEnemyIconSize')),
        (camera, ('AspectRatio', 'HeroFov')),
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
    for root in (escape, menu, hud, top_bar_player, hero_badge, data_feed_info):
        if len(root.findall('./styles/include[@src="s2r://panorama/styles/killstreak.vcss"]')) != 1:
            raise ValueError('Generated layout is missing the killstreak stylesheet include')
    for name, fragment in ASPECT_STYLES.items():
        root = ET.parse(layouts / f'{name}.xml').getroot()
        if len(root.findall(f'./styles/include[@src="s2r://panorama/styles/{fragment}"]')) != 1:
            raise ValueError(f'Generated {name} is missing the {fragment} stylesheet include')
        if name == SHOP_LAYOUT:
            for tab in ('ShopModsSelectedBuild', 'ShopModsFiltered', 'ShopModsRecommended'):
                if len(root.findall(f'.//Panel[@id="ShopModListsContainer"]/*[@id="{tab}"]')) != 1:
                    raise ValueError(f'Missing shop tab for compact scaling: {tab}')
        if name == SHOP_BUILD_CATEGORY_LAYOUT:
            for panel in ('BuildCategoryHeader', 'ModsContainer'):
                if len(root.findall(f'./CitadelShopModsBuildCategory/Panel[@id="{panel}"]')) != 1:
                    raise ValueError(f'Missing build category panel: {panel}')
        if name in (SHOP_FILTERED_LAYOUT, SHOP_RECOMMENDED_LAYOUT):
            headers = root.findall('.//Panel[@id="TreeHeaders"]/Panel[@class="tree_header_all"]/Panel')
            expected = [
                'HemlockShopTreeHeaderInset', 'HemlockShopTreeHeader Weapon',
                'HemlockShopTreeHeader Spirit', 'HemlockShopTreeHeader Vitality',
            ]
            if [header.get('class') for header in headers] != expected:
                raise ValueError(f'Generated {name} has unexpected shop category headers')
    for root in (escape, menu, hud, minimap, top_bar_player, button_hint, *item_layouts, *swap_layouts):
        stylesheets = root.findall('./styles/include[@src="s2r://panorama/styles/settings-overlay.vcss"]')
        if len(stylesheets) != 1:
            raise ValueError('Generated layout is missing the settings overlay stylesheet include')
    for root, scripts in (
        (escape, MENU_SCRIPTS), (hud, HUD_SCRIPTS), (menu, POPUP_SCRIPTS),
        (settings, VIDEO_SCRIPTS), (gun, GUN_SCRIPTS),
    ):
        for script in scripts:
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
    minify = ap.add_mutually_exclusive_group()
    minify.add_argument('--terser', type=Path, help='Terser browser bundle (.mjs), defaults to build/terser.mjs if available')
    minify.add_argument('--no-minify', action='store_true', help='Keep original scripts for debugging')
    args = ap.parse_args()
    bundle = ROOT / 'build/terser.mjs'
    if not args.no_minify and not args.terser and bundle.is_file() and shutil.which('node'):
        args.terser = bundle
    print('Script minification:', args.terser or ('disabled' if args.no_minify else 'python'))
    viewer = args.viewer.resolve()
    gamepak = args.game.resolve() / 'citadel' / 'pak01_dir.vpk'
    if not viewer.is_file() or not gamepak.is_file():
        ap.error('Viewer or game/citadel/pak01_dir.vpk not found')
    output = ROOT / 'build/pak01_dir.vpk'
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='panorama-build-', dir=output.parent) as temp:
        temp = Path(temp)
        stock = temp / 'stock'
        filters = ','.join([*(f'panorama/layout/{name}.vxml_c' for name in LAYOUTS),
                            *(f'panorama/styles/{name}.vcss_c' for name in ASPECT_STYLES)])
        run([viewer, '-i', gamepak, '-f', filters, '-d', '-o', stock, '--quiet'])
        layouts = stock / 'panorama/layout'
        for layout in layouts.rglob('*.xml'):
            conflict = HUD_TOKEN.search(layout.read_text(encoding='utf-8-sig'))
            if conflict:
                raise ValueError(f'Private name overlaps stock {layout.name}: {conflict[0]}')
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
             '--item-layouts', *item_layouts, '--classic-bars-stock', layouts, '--output', prepared])
        source = prepared / 'panorama'
        for name in ASPECT_STYLES:
            stock_css = (stock / 'panorama/styles' / f'{name}.css').read_text(encoding='utf-8-sig')
            if '.AspectRatio4x3' in stock_css:
                raise ValueError(f'Stock {name} already has 4:3 rules; review before patching')
        validate_layouts(source / 'layout')
        for name in MOD_STYLES:
            css = (source / 'styles' / f'{name}.vcss').read_text(encoding='utf-8-sig')
            if css.count('{') != css.count('}'):
                raise ValueError(f'Unbalanced stylesheet braces in {name}')
            css_without_comments = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
            if re.search(r':not\([^)]*\):not\(', css_without_comments):
                raise ValueError(f'Panorama does not support chained :not() selectors in {name}')
        stage = temp / 'stage'
        images = tuple(source / 'images' / name for name in MOD_IMAGES)
        script_sources = prepare_scripts(source, SCRIPTS, args.terser, minify=not args.no_minify)
        for cls in MENU_CLASSES:
            if any(re.search(r'\b' + cls + r'\b', script) for script in script_sources.values()):
                raise ValueError(f'Cannot shorten script-visible class {cls}')
        expected_text = {}
        for name, compiled, version in (
            *((f'layout/{name}.xml', f'layout/{name}.vxml_c', 3) for name in (*LAYOUTS, 'popups/hemlock')),
            *((f'styles/{name}.vcss', f'styles/{name}.vcss_c', 3) for name in MOD_STYLES),
            *((f'scripts/{name}.vts', f'scripts/{name}.vts_c', 2) for name in SCRIPTS),
            *((f'images/{image.name}', f'images/{image.stem}.vsvg_c', 2) for image in images),
        ):
            is_script = name.endswith('.vts')
            if is_script:
                text = script_sources[Path(name).stem]
            else:
                text = (source / name).read_text(encoding='utf-8-sig')
                if name.endswith('.xml'):
                    text = compact_layout(text)
                    if name == 'layout/popups/hemlock.xml':
                        for cls, short in MENU_CLASSES.items():
                            text = text.replace(f' class="{cls}"', f' class="{short}"')
                elif name.endswith('.vcss'):
                    text = compact_style(text)
                    # Panorama rejects child combinators glued to either selector.
                    if re.search(r'\S>|>\S', text):
                        raise ValueError(f'Panorama requires spaces around > in {name}')
            if not name.endswith('.svg'):
                suffix = '.js' if is_script else '.css' if name.endswith('.vcss') else '.xml'
                expected_text[Path(name).with_suffix(suffix)] = text
                text = compact_hud_classes(text)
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
        entries, _ = vpk_directory(candidate)
        expected = {f'panorama/layout/{name}.vxml_c' for name in (*LAYOUTS, 'popups/hemlock')}
        expected.update(f'panorama/styles/{name}.vcss_c' for name in MOD_STYLES)
        expected.update(f'panorama/scripts/{name}.vts_c' for name in SCRIPTS)
        expected.update(f'panorama/images/{image.stem}.vsvg_c' for image in images)
        expected.add(PICKER_MASK.with_suffix('.vtex_c').as_posix())
        expected.update(f'panorama/images/{name}.vtex_c' for name in PICKER_MARKERS)
        if expected != entries.keys():
            raise ValueError(f'Unexpected or missing resources: {sorted(expected ^ entries.keys())}')
        readback = temp / 'readback'
        run([viewer, '-i', candidate, '-f', 'panorama/', '-d', '-o', readback, '--quiet'])
        # Verify the full decoded text, including references between resources.
        # Only the temporary validation copy of XML needs its long names back.
        for relative, original in expected_text.items():
            path = readback / 'panorama' / relative
            restored = restore_hud_names(path.read_text(encoding='utf-8-sig'))
            if restored.strip() != original.strip():
                raise ValueError(f'Packaged text changed during name round trip: {relative}')
            if path.suffix == '.xml':
                path.write_text(restored, encoding='utf-8')
        validate_layouts(readback / 'panorama/layout')
        node = shutil.which('node')
        if node:
            for name in SCRIPTS:
                run([node, '--check', readback / 'panorama/scripts' / f'{name}.js'])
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
            if '.' + HUD_CLASSES['HudCompactAspect'] not in css:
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
