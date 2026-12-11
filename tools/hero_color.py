"""Build the switchable materials for Hero Model."""
import re
import struct
import subprocess
from uuid import UUID

from vpk import directory, read_entry

PARRY_MODEL_MATERIAL = "materials/models/particle/melee_parry_model.vmat_c"
WHITE = "materials/particle/model/white_self_illum_var_trans.vmat_c"
DEFAULT_METAL = "materials/default/default_metal_tga_9e174e3d.vtex"
COLOR_ATTRIBUTE = "$hemlockcolor"
OPACITY_ATTRIBUTE = "$hemlockopacity"
COLOR_TOKEN = 0x64918379
OPACITY_TOKEN = 0xBEC29207
ALT_AMOUNT = "g_flAltTextureAmount"
ALT_TEXTURE = "g_tAltColor_Reveal"
BASE_TEXTURE = "g_tColor"
METAL_TEXTURE = "g_tMetalness"
OPACITY_SCALE = "g_flOpacityScale1"
ALPHA_TEST_REFERENCE = "g_flAlphaTestReference1"
VERTEX_MASK = "g_bMaskVertexColorTint1"
VERTEX_STRENGTH = "g_fVertexColorStrength1"
INCOMPATIBLE_FEATURES = {
    "F_ALPHA_TEST",
    "F_CLOAK",
    "F_GLASS",
    "F_OVERRIDE_BLOOM_AMOUNT",
    "F_OVERRIDE_NPR_OUTLINE",
    "F_SHEEN",
    "F_SOLID_COLOR_OUTLINE",
    "F_USE_FRONT_FACE_NORMALS_FOR_BACK_FACES",
}
HAZE_HEAD_SMOKE = {
    "models/heroes_staging/haze/materials/hazev2_headsmoke.vmat_c",
    "models/heroes_staging/haze/materials/hazev2_headsmoke_invis.vmat_c",
}
INFERNUS_HEAD_GLOW = "models/heroes_staging/inferno_v4/materials/inferno_headglow.vmat_c"
PARTICLE_MATERIAL_FILTERS = (
    "materials/models/particle/",
    "materials/particle/upgrades/",
    "materials/particle/shield/",
    "materials/particle/abilities/",
    "materials/particle/npc/",
)


def viewer(cli, *args):
    return subprocess.check_output([str(cli), *map(str, args)], encoding="utf-8", errors="replace")


class ResourceRef(str):
    """KV3 resource handle."""


class ResourceName(str):
    """KV3 resource name."""


def binary_kv3(root):
    strings = {}

    def index(s):
        return struct.pack("<I", strings.setdefault(s, len(strings)))

    def encode(v):
        if v is None:
            return b"\x01"
        if isinstance(v, bool):
            return bytes((2, v))
        if isinstance(v, dict):
            return b"\x09" + struct.pack("<I", len(v)) + b"".join(index(k) + encode(a) for k, a in v.items())
        if isinstance(v, list):
            return b"\x08" + struct.pack("<I", len(v)) + b"".join(map(encode, v))
        if isinstance(v, str):
            flag = {ResourceRef: b"\x86\x01", ResourceName: b"\x86\x02"}.get(type(v), b"\x06")
            return flag + index(v)
        if isinstance(v, int):
            if v >= 1 << 63:
                return b"\x04" + struct.pack("<Q", v)
            return b"\x03" + struct.pack("<q", v)
        if isinstance(v, bytes):
            return b"\x07" + struct.pack("<I", len(v)) + v
        return b"\x05" + struct.pack("<d", v)

    body = encode(root)
    return (b"VKV\x03" + UUID("1b860500-f7d8-40c1-ad82-75a48267e714").bytes_le
            + UUID("7412167c-06e9-4698-aff2-e63eb59037e7").bytes_le + struct.pack("<I", len(strings))
            + b"".join(s.encode() + b"\0" for s in strings) + body + b"\xff" * 4)


def blocks(resource):
    offset, count = struct.unpack_from("<II", resource, 8)
    for i in range(count):
        pos = 8 + offset + i * 12
        name, relative, size = struct.unpack_from("<4sII", resource, pos)
        start = pos + 4 + relative
        yield name, resource[start:start + size]


def pack_blocks(parts):
    header = bytearray(struct.pack("<IHHII", 0, 12, 1, 8, len(parts)) + bytes(12 * len(parts)))
    for i, (name, data) in enumerate(parts):
        header.extend(bytes(-len(header) % 16))
        pos = 16 + 12 * i
        struct.pack_into("<4sII", header, pos, name, len(header) - pos - 4, len(data))
        header.extend(data)
    struct.pack_into("<I", header, 0, len(header))
    return header


def read_references(data):
    offset, count = struct.unpack_from("<II", data)
    refs = {}
    for pos in range(offset, offset + count * 16, 16):
        token, relative = struct.unpack_from("<Qq", data, pos)
        name_start = pos + 8 + relative
        name = data[name_start:data.index(b"\0", name_start)].decode()
        refs[name] = token
    return refs


def pack_references(refs):
    entries = bytearray(struct.pack("<II", 8, len(refs)) + bytes(len(refs) * 16))
    for i, (name, token) in enumerate(sorted(refs.items())):
        pos = 8 + i * 16
        struct.pack_into("<Qq", entries, pos, token, len(entries) - pos - 8)
        entries.extend(name.encode() + b"\0")
    return entries


def attribute_value(token, default, start=0):
    # VfxEval: exists(attribute) ? attribute : default
    token = struct.pack("<I", token)
    return (b"\x1f" + token + struct.pack("<BHH", 0x04, start + 10, start + 18)
            + b"\x19" + token + struct.pack("<BH", 0x02, start + 23)
            + struct.pack("<Bf", 0x07, default))


def set_dynamic(data, name, expression, *attributes):
    params = data["m_dynamicParams"]
    params[:] = [param for param in params if param["m_name"] != name]
    params.append(dict(m_name=name, m_value=expression + b"\x00"))
    for attribute in attributes:
        if attribute not in data["m_renderAttributesUsed"]:
            data["m_renderAttributesUsed"].append(attribute)


def set_haze_smoke_opacity(data):
    # Retain the stock alpha test and adjust its coverage as the hero fades.
    reference = next(param["m_flValue"] for param in data["m_floatParams"]
                     if param["m_name"] == ALPHA_TEST_REFERENCE)
    # VfxEval: reference / clamp(exists($hemlockopacity) ? $hemlockopacity : 1, 0.001, 1)
    threshold = struct.pack("<Bf", 0x07, reference)
    opacity = attribute_value(OPACITY_TOKEN, 1, start=len(threshold))
    clamp_and_divide = struct.pack("<BfBfBHB", 0x07, 0.001, 0x07, 1.0, 0x06, 0x07, 0x16)
    set_dynamic(data, ALPHA_TEST_REFERENCE, threshold + opacity + clamp_and_divide, OPACITY_ATTRIBUTE)


def material_dumps(cli, folder):
    dump = viewer(cli, "-i", folder, "--recursive", "-b", "DATA")
    sections = re.split(r"^\[\d+/\d+\]\s+([^\r\n]+)\r?$", dump, flags=re.M)
    return {path.strip(): data for path, data in zip(sections[1::2], sections[2::2])}


def stage_hero_materials(cli, pak, scratch, stage):
    heroes = viewer(cli, "-i", pak, "-f", "scripts/heroes.vdata_c", "-d", "-o", "-")
    models = {path + "_c" for path in re.findall(r'm_strModelName = resource_name:"([^"]+\.vmdl)"', heroes)}
    entries, inline_offset = directory(pak)
    hero_materials = {}
    for model in sorted(models & entries.keys()):
        reference_block = dict(blocks(read_entry(pak, entries[model], inline_offset))).get(b"RERL")
        if reference_block:
            materials = {name + "_c" for name in read_references(reference_block)
                         if name.startswith("models/heroes") and name.endswith(".vmat")}
            if materials:
                hero_materials[model] = materials

    stock = scratch / "hero_materials"
    for name in sorted(set().union(*hero_materials.values()) | {WHITE}):
        path = stock / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(read_entry(pak, entries[name], inline_offset))

    dumps = material_dumps(cli, stock)
    white_material = parse_kv3(dumps[str(stock / WHITE)])
    white = next(param["m_pValue"] for param in white_material["m_textureParams"]
                 if param["m_name"] == BASE_TEXTURE)
    white_token = read_references(dict(blocks((stock / WHITE).read_bytes()))[b"RERL"])[white]
    metal_source = next(path for path in stock.rglob("*.vmat_c")
                        if f'resource:"{DEFAULT_METAL}"' in dumps[str(path)])
    metal_token = read_references(dict(blocks(metal_source.read_bytes()))[b"RERL"])[DEFAULT_METAL]

    staged = {}
    for path in stock.rglob("*.vmat_c"):
        name = path.relative_to(stock).as_posix()
        if name == WHITE:
            continue
        data = parse_kv3(dumps[str(path)])
        floats = {param["m_name"]: param for param in data["m_floatParams"]}
        dynamic = data["m_dynamicParams"]
        if data["m_shaderName"] != "pbr.vfx":
            raise ValueError(f"Unexpected shader for hero material: {name}")
        raw = dict(blocks(path.read_bytes()))
        refs = read_references(raw[b"RERL"])

        output = stage / name
        output.parent.mkdir(parents=True, exist_ok=True)
        if name in HAZE_HEAD_SMOKE:
            set_haze_smoke_opacity(data)
            output.write_bytes(pack_blocks([(b"RERL", raw[b"RERL"]), (b"DATA", binary_kv3(data)),
                                           (b"INSG", raw[b"INSG"])]))
            staged[name] = data
            continue

        int_params = data["m_intParams"]
        stock_flags = {param["m_name"] for param in int_params if param["m_nValue"]}
        had_blending = "F_TRANSLUCENT" in stock_flags
        has_alpha_map = had_blending or "F_ALPHA_TEST" in stock_flags
        int_params[:] = [param for param in int_params if param["m_name"] not in
                         INCOMPATIBLE_FEATURES | {VERTEX_MASK, "F_TRANSLUCENT", "F_DISABLE_NPR_OUTLINE"}]
        int_params.extend([dict(m_name=VERTEX_MASK, m_nValue=0), dict(m_name="F_TRANSLUCENT", m_nValue=1)])
        if "F_USE_NPR_LIGHTING" in stock_flags:
            int_params.append(dict(m_name="F_DISABLE_NPR_OUTLINE", m_nValue=1))
        if not had_blending:
            int_params[:] = [param for param in int_params if param["m_name"] != "F_WRITE_DEPTH_BEFORE_ALPHA_BLENDING"]
            int_params.append(dict(m_name="F_WRITE_DEPTH_BEFORE_ALPHA_BLENDING", m_nValue=1))

        textures = data["m_textureParams"]
        if not any(param["m_name"] == METAL_TEXTURE for param in textures):
            textures.append(dict(m_name=METAL_TEXTURE, m_pValue=ResourceRef(DEFAULT_METAL)))
            refs[DEFAULT_METAL] = metal_token
        authored_alternate = (floats.get(ALT_AMOUNT, {}).get("m_flValue", 0) != 0
                              or any(param["m_name"] == ALT_AMOUNT for param in dynamic))
        if name != INFERNUS_HEAD_GLOW and not (has_alpha_map and authored_alternate):
            base = next(param for param in textures if param["m_name"] == BASE_TEXTURE)
            alternate = white
            # Opaque PBR packs metalness in the base texture's alpha. Keep the original RGB
            # in the alternate slot and give the translucent base a known opaque alpha.
            # Cutout and translucent materials already have a usable alpha channel.
            if not has_alpha_map:
                alternate, base["m_pValue"] = base["m_pValue"], white
            textures[:] = [param for param in textures if param["m_name"] != ALT_TEXTURE]
            textures.append(dict(m_name=ALT_TEXTURE, m_pValue=alternate))
            refs[white] = white_token
            # Convert the color flag to 0 or 1. The delayed local refresh can use
            # 2 and -1 without changing which texture is selected.
            comparison = struct.pack("<BfB", 0x07, 0, 0x0F if has_alpha_map else 0x12)
            set_dynamic(data, ALT_AMOUNT, attribute_value(COLOR_TOKEN, 0) + comparison, COLOR_ATTRIBUTE)
            floats[ALT_AMOUNT] = dict(m_name=ALT_AMOUNT, m_flValue=0.0 if has_alpha_map else 1.0)

        opacity = floats.get(OPACITY_SCALE, {}).get("m_flValue", 1.0)
        opacity_multiplier = b"" if opacity == 1.0 else struct.pack("<BfB", 0x07, opacity, 0x15)
        opacity_value = attribute_value(OPACITY_TOKEN, 1) + opacity_multiplier
        if name == INFERNUS_HEAD_GLOW:
            # The additive flame is part of the stock skin. It washes out the selected color.
            stock_skin = attribute_value(COLOR_TOKEN, 0, start=len(opacity_value)) + struct.pack("<BfB", 0x07, 0, 0x12)
            set_dynamic(data, OPACITY_SCALE, opacity_value + stock_skin + b"\x15", OPACITY_ATTRIBUTE, COLOR_ATTRIBUTE)
        else:
            set_dynamic(data, OPACITY_SCALE, opacity_value, OPACITY_ATTRIBUTE)
        floats[OPACITY_SCALE] = dict(m_name=OPACITY_SCALE, m_flValue=opacity)
        if VERTEX_STRENGTH in floats:
            floats[VERTEX_STRENGTH]["m_flValue"] = 1.0
        data["m_floatParams"] = list(floats.values())

        output.write_bytes(pack_blocks([(b"RERL", pack_references(refs)),
                                       (b"DATA", binary_kv3(data)), (b"INSG", raw[b"INSG"])]))
        staged[name] = data

    uncovered = [model for model, names in hero_materials.items() if not names & staged.keys()]
    if not staged or uncovered:
        raise ValueError(f"Missing color materials for hero models: {uncovered}")
    print(f"Staged {len(staged)} materials for {len(hero_materials)} hero models.")
    return staged


def validate_hero_materials(cli, candidate, scratch, expected):
    viewer(cli, "-i", candidate, "-f", "models/heroes", "-e", "vmat_c", "-o", scratch, "--quiet")
    dumps = material_dumps(cli, scratch)
    for name, data in expected.items():
        path = scratch / name
        if data != parse_kv3(dumps.get(str(path), "")):
            raise ValueError(f"Hero material data failed readback: {name}")


def parse_kv3(text):
    """Parse KV3 text printed by Source2Viewer-CLI -b DATA."""
    start = text.find("<!-- kv3")
    if start < 0:
        raise ValueError("Missing KV3 header in DATA block")
    src = text[start:]
    length = len(src)
    pos = 0

    def skip_ws():
        nonlocal pos
        while pos < length:
            ch = src[pos]
            if ch in " \t\r\n,":
                pos += 1
            elif src.startswith("<!--", pos):
                end = src.find("-->", pos + 4)
                if end < 0:
                    raise ValueError("Unclosed KV3 comment")
                pos = end + 3
            elif src.startswith("//", pos):
                end = src.find("\n", pos + 2)
                pos = length if end < 0 else end + 1
            else:
                break

    def read_string():
        nonlocal pos
        if src.startswith('"""\n', pos):
            end = src.index('\n"""', pos + 4)
            value = src[pos + 4:end]
            pos = end + 4
            return value
        pos += 1
        out = []
        escapes = {"n": "\n", "r": "\r", "t": "\t"}
        while pos < length:
            ch = src[pos]
            pos += 1
            if ch == '"':
                return "".join(out)
            if ch == "\\" and pos < length:
                esc = src[pos]
                pos += 1
                out.append(escapes.get(esc, esc))
            else:
                out.append(ch)
        raise ValueError("Unterminated KV3 string")

    def read_value():
        nonlocal pos
        skip_ws()
        ch = src[pos]
        if ch == "{":
            pos += 1
            obj = {}
            while True:
                skip_ws()
                if src[pos] == "}":
                    pos += 1
                    return obj
                if src[pos] == '"':
                    key = read_string()
                else:
                    k_start = pos
                    while pos < length and (src[pos].isalnum() or src[pos] in "_$"):
                        pos += 1
                    key = src[k_start:pos]
                skip_ws()
                if src[pos] != "=":
                    raise ValueError(f"Expected '=' after key {key}")
                pos += 1
                obj[key] = read_value()
        if ch == "[":
            pos += 1
            items = []
            while True:
                skip_ws()
                if src[pos] == "]":
                    pos += 1
                    return items
                items.append(read_value())
        if src.startswith("#[", pos):
            pos += 2
            raw = bytearray()
            while True:
                skip_ws()
                if src[pos] == "]":
                    pos += 1
                    return bytes(raw)
                raw.append(int(src[pos:pos + 2], 16))
                pos += 2
        if ch == '"':
            return read_string()
        if src.startswith('resource:"', pos):
            pos += len("resource:")
            return ResourceRef(read_string())
        if src.startswith('resource_name:"', pos):
            pos += len("resource_name:")
            return ResourceName(read_string())
        for kw, val in (("true", True), ("false", False), ("null", None)):
            if src.startswith(kw, pos) and (pos + len(kw) >= length or not src[pos + len(kw)].isalnum()):
                pos += len(kw)
                return val
        n_start = pos
        if ch in "+-":
            pos += 1
        while pos < length and (src[pos].isdigit() or src[pos] in ".eE+-"):
            pos += 1
        num = src[n_start:pos]
        if not num:
            raise ValueError(f"Unexpected KV3 token near {src[pos:pos + 20]!r}")
        return float(num) if any(c in num for c in ".eE") else int(num)

    return read_value()


def _int_param_map(data):
    return {entry["m_name"]: entry for entry in data.get("m_intParams", [])}


def stage_additive_particle_materials(cli, pak, scratch, stage):
    """Disable depth writes on additive pbr.vfx shields so translucent heroes stay visible."""
    stock = scratch / "particle_materials"
    viewer(cli, "-i", pak, "-f", ",".join(PARTICLE_MATERIAL_FILTERS), "-e", "vmat_c", "-o", stock, "--quiet")
    sections = material_dumps(cli, stock)

    parry_staged = False
    for path in sorted(stock.rglob("*.vmat_c")):
        text = sections.get(str(path), "")
        if ('m_shaderName = "pbr.vfx"' not in text
                or '"F_ADDITIVE_BLEND"' not in text
                or '"F_DISABLE_DEPTH_WRITE"' in text
                or '"F_DISABLE_Z_PREPASS"' in text):
            continue
        data = parse_kv3(text)
        params = _int_param_map(data)
        add = params.get("F_ADDITIVE_BLEND", {}).get("m_nValue")
        if add != 1 or "F_DISABLE_DEPTH_WRITE" in params or "F_DISABLE_Z_PREPASS" in params:
            continue
        data.setdefault("m_intParams", []).append({"m_name": "F_DISABLE_DEPTH_WRITE", "m_nValue": 1})
        orig_blocks = dict(blocks(path.read_bytes()))
        rel = path.relative_to(stock)
        out = stage / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(pack_blocks([(b"RERL", orig_blocks[b"RERL"]), (b"DATA", binary_kv3(data)), (b"INSG", orig_blocks[b"INSG"])]))
        if rel.as_posix() == PARRY_MODEL_MATERIAL:
            parry_staged = True
    if not parry_staged:
        raise ValueError(f"Expected additive shield material not staged: {PARRY_MODEL_MATERIAL}")
    return PARRY_MODEL_MATERIAL


def validate_shield_material(cli, candidate, material, game):
    """Confirm additive shield materials disable depth writes in the packed VPK."""
    source = viewer(cli, "-i", candidate, "-f", material, "-d", "-o", "-", "--game", game)
    if '"F_ADDITIVE_BLEND"\t"1"' not in source or '"F_DISABLE_DEPTH_WRITE"\t"1"' not in source:
        raise ValueError(f"Shield material {material} is missing F_DISABLE_DEPTH_WRITE")
