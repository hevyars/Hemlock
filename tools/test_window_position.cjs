const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const code = fs.readFileSync(process.argv[2] || __dirname + "/../src/settings-overlay.vts", "utf8");
const noop = () => {};
let visible = false, laidOut = false;
const saved = { "window.x": 340, "window.y": -210 };
const overlay = { IsSizeValid: () => laidOut, actuallayoutwidth: 1920, actuallayoutheight: 1080 };
const shell = {
    style: {}, IsValid: () => true, IsSizeValid: () => laidOut,
    actualxoffset: 276, actualyoffset: 336, actuallayoutwidth: 600, actuallayoutheight: 500,
    GetParent: () => overlay
};
const menu = {
    IsValid: () => true, BHasClass: () => visible,
    AddClass(name) {
        assert.equal(name, "HemlockOpen");
        assert.equal(shell.style.transform, "translate3d(340.000px, -210.000px, 0px)");
        visible = true;
    }
};
const windowPanel = { IsValid: () => true, IsSizeValid: () => laidOut, actuallayoutwidth: 600, actualuiscale_x: 1 };
const row = { IsSizeValid: () => laidOut, IsValid: () => true, actualxoffset: 18, actuallayoutwidth: 566,
    GetParent: () => windowPanel, FindChildrenWithClassTraverse: name => [name === "SettingsSlider" ? slider : value] };
const value = { style: {}, IsValid: () => true, IsSizeValid: () => laidOut, actualxoffset: 518,
    actuallayoutwidth: 48, GetParent: () => row };
const slider = { style: {}, IsSizeValid: () => laidOut, actualxoffset: 0, actuallayoutwidth: 566 };
const groups = {};
let tab = "General";
for (const name of ["General", "Minimap", "Interface"]) {
    groups["#Settings" + name + "Pane"] = Array.from({length: 3}, () => ({ ...row, style: {} }));
}
shell.BHasClass = name => name === "Settings" + tab + "Selected";
const panes = {};
for (const id of Object.keys(groups)) {
    panes[id] = { style: {}, IsValid: () => true,
        FindChildrenWithClassTraverse: cls => cls === "SettingsOptionGroup" ? groups[id] : [row] };
}
const $ = id => id === "#SettingsShell" ? shell : id === "#SettingsWindow" ? windowPanel :
    panes[id] || { SetFocus: noop };
const queue = [];
$.GetContextPanel = () => menu;
$.Schedule = (delay, fn) => queue.push(fn);
const ctx = {
    $, settingsStore: { get: (_, key) => saved[key] },
    killStreakEditor: { createColorDropdown: noop }, reticleColorPresets: []
};
for (const name of ["abilityIconColor", "statusIconColor", "reloadColor", "healthBarColor"]) {
    ctx[name + "EnabledKey"] = name;
    ctx[name + "Key"] = name;
}
vm.runInNewContext(code, ctx);
Object.assign(ctx, {
    windowDragBound: true, minimapSlidersBound: true,
    setMinimapPreview: noop, syncSettingsOverlay: noop,
    titleLogoWave: { sync: noop }, watchAspectRatio: noop, watchFov: noop,
    repositionOpenColorPopups: noop
});
ctx.openSettingsOverlay();
assert(visible);
assert.equal(panes["#SettingsGeneralPane"].style.opacity, "0");
laidOut = true;
while (queue.length) queue.shift()();
assert.equal(panes["#SettingsGeneralPane"].style.opacity, null);
assert.equal(shell.style.transform, "translate3d(340.000px, -210.000px, 0px)");
assert.equal(value.style.transform, "translateX(-2.000px)");
assert.equal(slider.style.width, "555.000px");
tab = "Minimap";
ctx.clampWindowAfterLayout();
queue.shift()();
assert.equal(panes["#SettingsMinimapPane"].style.opacity, "0");
for (const group of groups["#SettingsMinimapPane"]) group.actuallayoutwidth = 564;
slider.actuallayoutwidth = 555;
while (queue.length) queue.shift()();
assert.equal(panes["#SettingsMinimapPane"].style.opacity, null);
ctx.clampWindowAfterLayout();
assert.equal(panes["#SettingsMinimapPane"].style.opacity, null);
while (queue.length) queue.shift()();
for (tab of ["General", "Minimap", "Interface"]) {
    ctx.alignSettingsRows(shell);
    for (const group of groups["#Settings" + tab + "Pane"]) {
        assert.equal(group.style.width, "564.000px");
        assert.equal(windowPanel.actuallayoutwidth - group.actualxoffset - parseFloat(group.style.width), 18);
        group.actualxoffset = 14;
    }
}
windowPanel.actualuiscale_x = 0.8;
windowPanel.actuallayoutwidth = 480;
row.actualxoffset = 14;
row.actuallayoutwidth = 452;
value.actualxoffset = 404;
for (tab of ["General", "Minimap", "Interface"]) {
    ctx.alignSettingsRows(shell);
    for (const group of groups["#Settings" + tab + "Pane"]) assert.equal(group.style.width, "560.000px");
}
assert.equal(value.style.transform, "translateX(-5.000px)");
assert.equal(slider.style.width, "548.750px");
overlay.actuallayoutwidth = 800;
ctx.clampWindowAfterLayout();
while (queue.length) queue.shift()();
assert.equal(shell.style.transform, "translate3d(-76.000px, -210.000px, 0px)");
console.log("Window placement tests passed");
