const fs = require("node:fs");
const assert = require("node:assert/strict");
const code = (process.argv.length > 2 ? process.argv.slice(2) :
    ["settings", "minimap"].map(n => __dirname + "/../src/" + n + ".vts"))
    .map(path => fs.readFileSync(path, "utf8")).join("\n");

function panel(parent) {
    const classes = new Set(), attrs = {};
    return {
        style: {}, actualuiscale_x: 1, actualuiscale_y: 1, actualxoffset: 0, actualyoffset: 0,
        GetParent: () => parent, IsValid: () => true, IsSizeValid: () => true,
        FindChildTraverse(id) { return this[id]; },
        GetAttributeInt: (key, fallback) => attrs[key] ?? fallback,
        GetAttributeString: (key, fallback) => attrs[key] ?? fallback,
        SetAttributeString(key, value) { attrs[key] = value; },
        BHasClass: key => classes.has(key),
        SetHasClass(key, value) {
            if (value === classes.has(key)) return;
            if (value) classes.add(key); else classes.delete(key);
            this.changed?.();
        }
    };
}

for (const swapped of [false, true]) {
    const hud = Object.assign(panel(null), {actuallayoutwidth: 1920, actuallayoutheight: 1080});
    const map = hud.minimap_persp = panel(hud);
    const box = map.minimap_container = panel(map);
    const hints = map.minimap_hints = panel(map);
    hints.IsSizeValid = () => false;
    const timers = new Map(), listeners = [];
    const api = {
        Schedule(delay, fn) { timers.set(fn, delay); return fn; },
        CancelScheduled(fn) { timers.delete(fn); },
        GetContextPanel: () => hud,
        RegisterForUnhandledEvent(name, fn) { if (name === "ClientUI_FireOutput") listeners.push(fn); },
        DispatchEvent(name, msg) { listeners.forEach(fn => fn(msg)); },
        RegisterEventHandler(name, target, fn) { target.changed = fn; }
    };
    const layout = new Function("$", "swapItemsAndMap", code + "\nstartMinimapLayout(); return minimapLayout;")(
        api, { isEnabled: () => swapped });
    function frame() {
        const scale = parseFloat(map.style.uiScale || "100%") / 100;
        Object.assign(map, {actualuiscale_x:scale, actualuiscale_y:scale,
            actuallayoutwidth:440*scale, actuallayoutheight:520*scale,
            actualxoffset:swapped ? 0 : 1920-440*scale, actualyoffset:1080-520*scale});
        Object.assign(box, {actuallayoutwidth:420*scale, actuallayoutheight:420*scale,
            actualxoffset:10*scale, actualyoffset:82*scale});
        hints.actuallayoutheight = 150*scale;
        for (const [fn, delay] of [...timers]) if (!delay && timers.delete(fn)) fn();
    }
    frame();
    frame();
    const baseTransform = map.style.transform;
    function visibleSize() {
        assert.equal(parseFloat(map.style.uiScale), 200);
        return Math.round(200 * Number(map.style.preTransformScale2d) * 1000) / 1000;
    }
    assert.equal(visibleSize(), 100);
    const settings = layout.load(hud);
    Object.assign(settings, {tabZoomEnabled:true, tabZoom:100});
    layout.save(hud, settings);
    assert.equal(layout.load(hud).tabZoom, 125);
    map.SetHasClass("gScoreboardOpen", true);
    assert.equal(visibleSize(), 125);
    frame();
    hud.SetHasClass("wants_scoreboard", true);
    map.SetHasClass("gScoreboardOpen", false);
    assert.equal(visibleSize(), 100);
    frame();
    assert.equal(visibleSize(), 100);
    hud.SetHasClass("wants_scoreboard", false);
    frame();
    settings.tabZoom = 200;
    layout.save(hud, settings, "tabZoom");
    map.SetHasClass("gScoreboardOpen", true);
    const scale = visibleSize();
    assert(scale > 175 && scale < 185);
    const first = map.style.transform;
    hints.IsSizeValid = () => true;
    frame();
    assert.equal(map.style.transform, first);
    map.SetHasClass("gMinimapTargeting", true);
    assert.equal(parseFloat(map.style.uiScale), 100);
    assert.equal(map.style.preTransformScale2d, null);
    frame();
    map.SetHasClass("gMinimapTargeting", false);
    assert.equal(visibleSize(), scale);
    map.SetHasClass("gScoreboardOpen", false);
    frame();
    assert.equal(visibleSize(), 100);
    assert.equal(map.style.transform, baseTransform);

    Object.assign(settings, {size: 115, horizontal: 12, vertical: 8, tabZoom: 160});
    layout.save(hud, settings);
    layout.apply(hud, settings);
    frame();
    const normal = map.style.transform;
    map.SetHasClass("gScoreboardOpen", true);
    frame();
    assert.equal(visibleSize(), 160);
    box.IsSizeValid = () => false;
    map.SetHasClass("gScoreboardOpen", false);
    assert.equal(visibleSize(), 115);
    assert.equal(map.style.transform, normal);
    box.IsSizeValid = () => true;
    frame();
    assert.equal(visibleSize(), 115);
}
console.log("Tab zoom tests passed");
