const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const read = file => fs.readFileSync(path.join(__dirname, "../src", file), "utf8");
const source = read("reticle-icons.vts");
const menu = read("window.xml");
const overlay = read("settings-overlay.vts");
const general = menu.slice(menu.indexOf('id="SettingsGeneralPane"'), menu.indexOf('id="SettingsMinimapPane"'));
assert(general.indexOf('id="BottomBarSettings"') > general.indexOf('id="CameraSettings"'));
assert(!overlay.slice(overlay.indexOf("function resetCrosshairSettings"), overlay.indexOf("function resetGeneralSettings")).includes("abilityIcon"));
const values = {};
const store = { get: (_, key, fallback) => values[key] ?? fallback };
function panel() { return { style: {}, IsValid: () => true }; }
function button() {
    const bg = panel(), image = panel(), keyHint = panel();
    const ids = { ability_image: image, cooldown_mask: panel(), active_toggle: panel() };
    const classes = { ability_bg: bg, ability_key_container: keyHint, ability_ring: panel(), cooldown_timer: panel() };
    const upgradeHost = panel();
    const upgrades = { ...panel(), GetParent: () => upgradeHost };
    const badge = panel();
    const label = { ...panel(), text: "RECOMMENDED", GetParent: () => badge };
    const slot = { ...panel(), label, charges: panel(), bonus: panel(),
        FindChildrenWithClassTraverse: name => name === "build_next" ? [label] : name === "stack_charges" ? [slot.charges] : [], BHasClass: name => !!slot[name],
        subcasts: { ...panel(), GetParent: () => slot },
        FindChildTraverse: id => id === "ability_subcasts" ? slot.subcasts : id === "BonusContainer" ? slot.bonus : id === "AbilityUpgradePips" && upgrades };
    return { ...panel(), bg, image, keyHint, ids, classes, GetParent: () => slot,
        FindChildTraverse: id => ids[id],
        FindChildrenWithClassTraverse: name => classes[name] ? [classes[name]] : [] };
}
let buttons = [];
const row = panel();
let shopOpen = false;
const hud = { IsValid: () => true, SetHasClass(name, on) { this[name] = on; }, FindChildTraverse: id => id === "hud_signature" && {
    GetParent: () => ({ BHasClass: name => name === "gShopOpen" && shopOpen }),
    FindChildTraverse: id => id === "abilities" && row,
    FindChildrenWithClassTraverse: name => name === "button_container" ? buttons : []
}};
const scheduled = [];
let now = 0;
const update = new Function("hud", "settingsStore", "Date", "$",
    source.slice(0, source.indexOf("function startReticleColors")) + "var painted = {};" +
    source.slice(source.indexOf("    function applyInlineStyle"), source.indexOf("    function syncPreset")) +
    source.slice(source.indexOf("    var abilityOverrides"), source.indexOf("    function readColors()")) +
    "return updateAbilityIcons")(hud, store, { now: () => now }, {
    Schedule(delay, callback) { scheduled.push(callback); },
    RegisterEventHandler(name, slot, callback) {
        assert.equal(name, "StyleClassesChanged");
        slot.refresh = callback;
    }
});
function frame(ms) {
    now += ms;
    assert(scheduled.length <= 1);
    scheduled.splice(0).forEach(callback => callback());
}
function run() {
    frame(16);
    return update();
}
values["abilities.iconSize"] = 50;
assert(run()); // HUD buttons can appear after the settings load.
buttons = Array.from({ length: 4 }, button);
for (let opacity = 0; opacity <= 100; opacity += 5) {
    values["abilities.iconOpacity"] = opacity;
    run();
    for (const b of buttons) {
        assert.equal(b.style.uiScale, "50%");
        assert.equal(b.style.preTransformScale2d, undefined);
        assert.equal(b.style.opacity, undefined);
        assert.equal(b.image.style.opacity, undefined);
        const alpha = opacity === 100 ? null : String(opacity / 100);
        assert.equal(b.bg.style.opacity, alpha);
        assert.equal(b.keyHint.style.opacity, alpha);
        for (const layer of [b.ids.cooldown_mask, b.ids.active_toggle, b.classes.ability_ring]) {
            assert.equal(layer.style.visibility, opacity === 0 ? "collapse" : null);
        }
        assert.deepEqual(b.classes.cooldown_timer.style, {});
        assert.deepEqual(b.image.style, {});
    }
}
const ultimate = buttons[3], slot = ultimate.GetParent();
for (const percent of [95, 25, 0, 100]) {
    values["abilities.iconOpacity"] = percent;
    run();
    slot.cooling_down = slot.ability_not_ready = true;
    slot.refresh();
    const alpha = native => percent === 100 ? null : String(Math.round(native * percent * 100) / 10000);
    assert.equal(ultimate.bg.style.opacity, alpha(0.05));
    assert.equal(ultimate.keyHint.style.opacity, alpha(0.2));
    assert.equal(ultimate.ids.cooldown_mask.style.opacity, alpha(0.9));
    assert.equal(ultimate.classes.ability_ring.style.opacity, alpha(1));
    assert.deepEqual(ultimate.classes.cooldown_timer.style, {});
    assert.deepEqual(ultimate.image.style, {});
    slot.cooling_down = slot.ability_not_ready = false;
    slot.refresh();
    assert.equal(ultimate.bg.style.opacity, alpha(1));
    assert.equal(ultimate.ids.cooldown_mask.style.opacity, null);
}
// Failed casts animate transform independently of the size slider.
for (let size = 50; size <= 100; size += 2.5) {
    values["abilities.iconSize"] = size;
    for (const offset of [2, -2]) {
        const shake = "translateX(" + offset + "px)";
        buttons[3].style.transform = shake;
        run();
        assert.equal(buttons[3].style.transform, shake);
        if (offset === 2 && size !== 50) {
            for (const b of buttons) {
                assert.equal(b.style.transitionDuration, "0s");
                assert.equal(b.GetParent().style.transitionDuration, "0s");
            }
            frame(16);
            assert.equal(buttons[3].style.transitionDuration, null);
        }
        assert.equal(buttons[3].style.uiScale, size === 100 ? null : size + "%");
        const centers = buttons.map((b, i) => {
            const slot = b.GetParent();
            const chargeStyle = slot.charges.style;
            const lift = size < 100 && (i === 1 || i === 2) ? size / 5 : 0;
            assert.equal(b.style.marginBottom ?? null, lift ? lift + "px" : null);
            assert.equal(slot.bonus.style.marginTop ?? null, lift ? (85 - lift) + "px" : null);
            assert.equal(slot.label.GetParent().style.marginBottom ?? null, lift ? (95 + 0.75 * lift) + "px" : null);
            assert.equal(hud.HemlockCompactAbilities, size < 100);
            const sub = slot.subcasts.style;
            if (size < 100) {
                const k = size / 100;
                const top = 103 * k + lift;
                const bottom = parseFloat(sub.marginBottom) + 18 * (1 - k) + 10 * k;
                assert.equal(sub.verticalAlign, "bottom");
                assert.equal(Number(sub.preTransformScale2d), k);
                const gap = size <= 80 ? 8 : 8 + (size - 80) / 5;
                assert(Math.abs(bottom - top - gap * k) < 0.001);
                assert(Math.abs(parseFloat(chargeStyle.marginBottom) - bottom) < 0.001);
                assert.equal(parseFloat(chargeStyle.height), 10 * k);
            } else {
                assert.equal(sub.verticalAlign, null);
                assert.equal(sub.marginTop, null);
                assert.equal(sub.marginBottom, null);
                assert.equal(sub.preTransformScale2d, null);
                assert.equal(chargeStyle.marginBottom, null);
            }
            const pitch = parseFloat(slot.style.width || "110px");
            if (size < 100) {
                assert.equal(slot.style.margin, "0px");
                assert.equal(slot.style.padding, "0px");
                assert.equal(b.style.margin, undefined);
                assert.equal(parseFloat(chargeStyle.width), 66 * (size / 100));
            }
            assert.equal(slot.label.GetParent().style.transform, size === 50 ? "translateY(4px)" : null);
            assert.equal(slot.label.text, size >= 85 ? "RECOMMENDED" :
                "RECOMMENDED".slice(0, Math.round(3 + (size - 50) * 0.14)) + "...");
            assert.equal(parseFloat(row.style.height || "250px") - parseFloat(slot.style.height || "245px"), 5);
            return (i - 1.5) * pitch;
        });
        assert.equal(centers[0] + centers[3], 0);
        if (size < 100) {
            centers.forEach((center, i) => {
                for (const x of [center - 43 * size / 100, center, center + 43 * size / 100]) {
                    const hits = centers.map((c, j) => Math.abs(x - c) < parseFloat(buttons[j].GetParent().style.width) / 2);
                    assert.deepEqual(hits, centers.map((_, j) => j === i));
                }
            });
        }
        for (let i = 1; i < centers.length; i++) {
            const list = buttons[i].GetParent().FindChildTraverse("AbilityUpgradePips");
            const bars = list.GetParent();
            assert.equal(list.style.width, undefined);
            const width = parseFloat(bars.style.width || "170px") * 0.6;
            // The native host has a 4px margin on each side before scaling.
            assert(width + 8 * 0.6 <= centers[i] - centers[i - 1]);
            const barGap = centers[i] - centers[i - 1] - width;
            assert(barGap >= 7.99 && barGap <= 8.61);
            assert.equal(bars.style.horizontalAlign, size === 100 ? null : "center");
            const gap = centers[i] - centers[i - 1] - 86 * size / 100;
            assert(Math.abs(gap - 24) <= 0.501);
        }
    }
}
delete buttons[3].style.transform;
values["abilities.iconSize"] = 50;
run();
const arc = () => buttons.map(b => parseFloat(b.style.marginBottom || "0"));
assert.deepEqual(arc(), [0, 10, 10, 0]);
shopOpen = true;
run();
assert.deepEqual(arc(), [0, 0, 0, 0]);
shopOpen = false;
run();
assert.deepEqual(arc(), [0, 10, 10, 0]);
for (const uiScale of [0.796, 1.25, 1.5]) {
    hud.actualuiscale_x = uiScale;
    for (const size of [50, 85, 97.5, 100]) {
        values["abilities.iconSize"] = size;
        run();
        assert.equal(hud.HemlockCompactAbilities, size < 100);
        for (const b of buttons) {
            const style = b.GetParent().style;
            assert.equal(b.style.margin, undefined);
            if (size === 100) {
                assert.equal(style.margin, null);
                assert.equal(style.width, null);
                assert.equal(style.padding, null);
                assert.equal(b.style.uiScale, null);
            } else {
                const px = parseFloat(style.width) * uiScale;
                assert(Math.abs(px - Math.round(px)) < 0.0001);
            }
        }
    }
}
hud.actualuiscale_x = 1;
values["abilities.iconSize"] = 50;
values["abilities.customColor"] = true;
values["abilities.color"] = "#123";
values["abilities.iconOpacity"] = 65;
buttons[2] = button();
run();
assert.equal(buttons[2].bg.style.washColor, "#112233");
assert.equal(buttons[2].bg.style.opacity, "0.65");
assert.equal(buttons[2].keyHint.style.opacity, "0.65");
assert.equal(buttons[2].image.style.opacity, undefined);
for (const opacity of [50, 100, 0]) {
    values["abilities.iconOpacity"] = opacity;
    values["abilities.color"] = "#1C9039";
    run();
    slot.cooling_down = slot.ability_not_ready = true;
    slot.refresh();
    assert.equal(ultimate.bg.style.washColor, "#1C9039");
    assert.equal(ultimate.ids.cooldown_mask.style.backgroundColor, "#1C9039ee");
    assert.equal(ultimate.classes.ability_ring.style.washColor, "#1C9039");
    assert.deepEqual(ultimate.classes.cooldown_timer.style, {});
    values["abilities.color"] = "#123";
    run();
    assert.equal(ultimate.ids.cooldown_mask.style.backgroundColor, "#112233ee");
    assert.equal(ultimate.image.style.washColor, opacity === 0 ? "#112233" : "#FFFFFF");
    slot.cooling_down = slot.ability_not_ready = false;
    slot.refresh();
    assert.equal(ultimate.ids.cooldown_mask.style.backgroundColor, null);
    assert.equal(ultimate.classes.ability_ring.style.washColor, null);
}
values["abilities.color"] = "#FF9933";
values["abilities.iconOpacity"] = 100;
run();
slot.ability_not_ready = true;
slot.refresh();
assert.equal(ultimate.image.style.washColor, "#161616");
assert.equal(ultimate.image.style.zIndex, "1");
assert.equal(ultimate.image.style.opacity, "0.55");
assert.equal(ultimate.ids.cooldown_mask.style.backgroundColor, "#FF9933ee");
assert.equal(ultimate.keyHint.style.opacity, "1");
assert.equal(ultimate.keyHint.style.brightness, "0.65");
slot.cooling_down = true;
slot.refresh();
assert.equal(ultimate.image.style.zIndex, "1");
assert.equal(ultimate.image.style.opacity, "0.25");
values["abilities.color"] = "#3163F6";
run();
assert.equal(ultimate.image.style.washColor, "#FFFFFF");
assert.equal(ultimate.image.style.zIndex, null);
assert.equal(ultimate.image.style.opacity, null);
values["abilities.color"] = "#FFCC33";
run();
assert.equal(ultimate.image.style.opacity, "0.25");
slot.cooling_down = false;
slot.refresh();
assert.equal(ultimate.image.style.zIndex, "1");
assert.equal(ultimate.image.style.opacity, "0.55");
slot.ability_not_ready = false;
slot.refresh();
assert.equal(ultimate.keyHint.style.opacity, null);
assert.equal(ultimate.keyHint.style.brightness, null);
assert.equal(ultimate.image.style.zIndex, null);
assert.equal(ultimate.image.style.opacity, null);
values["abilities.iconOpacity"] = 0;
values["abilities.color"] = "225";
slot.active = true;
run();
for (const b of buttons) assert.equal(b.image.style.washColor, "#3163F6");
slot.active = false;
values["abilities.iconOpacity"] = 5;
run();
assert.equal(ultimate.image.style.washColor, "#FFFFFF");
assert.equal(ultimate.bg.style.washColor, "#3163F6");
values["abilities.iconOpacity"] = 100;
values["abilities.color"] = "#FF29AE";
for (const state of ["active", "channeling", "toggled_on", "is_trigger", "mode_active"]) {
    slot[state] = true;
    run();
    assert.equal(ultimate.bg.style.washColor, "#FF29AE");
    assert.equal(ultimate.image.style.washColor, "#FFFFFF");
    assert.equal(ultimate.classes.ability_ring.style.washColor, null);
    slot[state] = false;
    slot.refresh();
    assert.equal(ultimate.bg.style.washColor, "#FF29AE");
}
buttons[0] = button();
buttons[0].GetParent().mode_active = true;
run();
assert.equal(buttons[0].bg.style.washColor, "#FF29AE");
values["abilities.iconOpacity"] = 50;
run();
assert.equal(buttons[0].bg.style.opacity, "0.5");
assert.equal(buttons[0].bg.style.washColor, "#FF29AE");
for (const key of Object.keys(values)) delete values[key];
assert.equal(run(), false);
for (const b of buttons) {
    assert.equal(b.style.uiScale, null);
    assert.equal(b.GetParent().style.margin, null);
    assert.equal(b.GetParent().style.width, null);
    assert.equal(b.GetParent().style.padding, null);
    assert.equal(b.style.margin, undefined);
    assert.equal(b.GetParent().charges.style.width, null);
    assert.equal(b.GetParent().charges.style.height, null);
    assert.equal(b.GetParent().charges.style.marginBottom, null);
    assert.equal(b.GetParent().label.text, "RECOMMENDED");
    assert.equal(b.GetParent().label.style.maxWidth, null);
    assert.equal(row.style.height, null);
    assert.equal(b.style.transform, undefined);
    assert.equal(b.style.transformOrigin, undefined);
    assert.equal(b.bg.style.opacity, null);
    assert.equal(b.keyHint.style.opacity, null);
    assert.equal(b.bg.style.washColor, null);
    assert.equal(b.image.style.washColor, null);
}
values["abilities.iconSize"] = 50;
update();
assert.equal(buttons[0].style.uiScale, "50%");
for (const size of [95, 55, 80, 62.5, 100, 60]) {
    values["abilities.iconSize"] = size;
    update();
    for (const b of buttons) {
        assert.equal(b.style.uiScale, size === 100 ? null : size + "%");
        for (const panel of [b, b.GetParent().charges, b.GetParent().subcasts])
            assert.equal(panel.style.horizontalAlign, size === 100 ? null : "center");
    }
}
assert.equal(scheduled.length, 1);
frame(16);
assert.equal(scheduled.length, 0);
for (const b of buttons) assert.equal(b.style.uiScale, "60%");
// The final mouse position can arrive only in SliderReleased.
const handlers = {};
const slider = { value: 0.1, SetValueNoEvents(v) { this.value = v; } };
const api = () => slider;
api.RegisterEventHandler = (name, panel, fn) => { handlers[name] = fn; };
let saved;
let released;
api.DispatchEvent = (channel, message) => {
    assert.equal(channel, "ClientUI_FireOutput");
    assert.equal(message, "hemlock:abilitySizeReleased");
    released = saved;
    values["abilities.iconSize"] = saved;
    update(hud, true);
};
new Function("$", "settingsStore", "showAbilitySlider", "cancelPendingReset",
    overlay.slice(overlay.indexOf("function sliderStepFromPosition"), overlay.indexOf("function showSliderStep")) +
    overlay.slice(overlay.indexOf("var abilitySliderSteps"), overlay.indexOf("function showAbilitySlider")) +
    overlay.slice(overlay.indexOf("function bindAbilitySlider"), overlay.indexOf("function bindMinimapSliders")) +
    'bindAbilitySlider({}, "AbilityIconSize", "size", 50);'
)(api, { set: (_, data) => saved = data.size }, () => {}, () => {});
handlers.SliderValueChanged();
assert.equal(saved, 55);
slider.value = 0.449;
handlers.SliderReleased();
assert.equal(saved, 72.5);
assert.equal(released, 72.5);
for (const b of buttons) assert.equal(b.style.uiScale, "72.5%");
assert.equal(slider.value, 0.45);
console.log("Ability icon tests passed");
