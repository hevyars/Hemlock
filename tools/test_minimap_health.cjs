const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(__dirname + "/../src/minimap.vts", "utf8");
const { updateRings } = new Function("$", "killStreakEditor", "clamp", "cachedChild",
    source.slice(source.indexOf("    function heroFromPath"), source.indexOf("    function start()", source.indexOf("    function updateRings"))) +
    "return {updateRings}")({ Msg() {}, RegisterEventHandler(event, image, callback) { image.loaded = callback; } }, { heroSlug: id => ({20:"tengu", 13:"haze", 8:"engineer", 79:"familiar", 87:"nurse", 78:"deadpack", 16:"nano"})[id] },
        (n,a,b) => Math.min(b,Math.max(a,n)), (hud,parent,id) => hud[id]);

function panel(children = {}, classes = [], attrs = {}) {
    const flags = new Set(classes);
    return {
        IsValid: () => true, style: {}, actuallayoutheight: 50, GetParent: () => null,
        GetAttributeInt: (key, fallback = -1) => (key in attrs ? attrs[key] : fallback),
        GetAttributeString: () => "",
        FindChildTraverse: id => children[id],
        BHasClass: name => flags.has(name),
        SetHasClass: (name,on) => on ? flags.add(name) : flags.delete(name)
    };
}
function player(id, handle = -1) {
    const bar = panel(), mask = panel(), fill = panel(), badge = panel();
    const contents = panel({}, [], handle === -1 ? {} : { PingableEntity: handle });
    badge.heroid = id;
    fill.GetParent = () => mask;
    mask.GetParent = () => bar;
    return panel({ HeroBadge: badge, HeroContents: contents, HealthBar_Fill: fill }, ["HealthVisible"]);
}
function marker(name, handle = -1, accurateOnly = false) {
    const image = panel();
    image.GetImageSrc = () => ({});
    image.GetImagePath = () => name && "s2r://panorama/images/heroes/" + name + "_mm_psd.vtex_c";
    const hoverAttrs = !accurateOnly && handle !== -1 ? { PingableEntity: handle } : {};
    const accurateAttrs = accurateOnly && handle !== -1 ? { PingableEntity: handle } : {};
    return panel({
        HoverPanel: panel({}, [], hoverAttrs),
        HoverPanelAccurate: panel({}, [], accurateAttrs),
        MainImage: image,
        EnemyHealthArc: panel()
    }, ["map_button","enemy"]);
}
const ivy = player(20), haze = player(13), a = marker("tengu"), b = marker("haze");
const players = [ivy,haze], markers = [b,a];
const hud = { TopBar: panel({ TeamEnemy: { IsValid: () => true, FindChildrenWithClassTraverse: () => players } }),
    hud_minimap: { FindChildrenWithClassTraverse: () => markers } };
function arc(m) {
    const style = m.FindChildTraverse("EnemyHealthArc").style;
    return style.opacity === "1" ? style.clip : null;
}
const fill = ivy.FindChildTraverse("HealthBar_Fill");
fill.style.clip = "rect(40%, 100%, 100%, 0%)";
updateRings(hud);
assert.match(arc(a), /, 216deg\)/);
assert.match(arc(b), /, 359.99deg\)/);
markers.reverse();
fill.style.clip = "";
fill.actuallayoutheight = 40;
updateRings(hud);
assert.match(arc(a), /, 288deg\)/);
ivy.SetHasClass("HealthVisible",false);
updateRings(hud);
assert.equal(arc(a),null);
ivy.SetHasClass("HealthVisible",true);
markers.splice(0,2,marker(),marker());
updateRings(hud);
assert.deepEqual(markers.map(arc), [null,null]);
markers[1] = b;
updateRings(hud);
assert.equal(arc(markers[0]), "radial(50% 50%, 0deg, 288deg)");
// Replay the six bots in the 11:18:39 session with a different map order.
players.splice(0,2,...[13,8,79,87,78,16].map(player));
markers.splice(0,2,...players.map(() => marker()));
const target = markers[1];
const hp = players[4].FindChildTraverse("HealthBar_Fill");
for (const angle of [360,352,353,338,339,330,331,332,309,310]) {
    hp.actuallayoutheight = 50*angle/360;
    updateRings(hud);
    assert(markers.every(m => arc(m) === null));
    markers.reverse();
}
target.SetHasClass("Frog",true);
players[4].SetHasClass("Frog",true);
updateRings(hud);
assert.equal(arc(target), "radial(50% 50%, 0deg, 310deg)");
target.SetHasClass("Frog",false);
players[4].SetHasClass("Frog",false);
markers.reverse();
updateRings(hud);
assert.equal(arc(target), "radial(50% 50%, 0deg, 310deg)");
markers[0].SetHasClass("invert_map",true);
updateRings(hud);
assert.equal(arc(target), "radial(50% 50%, 180deg, 310deg)");
const known = markers[2];
known.FindChildTraverse("MainImage").loaded("file://{images}/heroes/deadpack_mm.psd");
updateRings(hud);
assert.equal(arc(target), null);
assert.equal(arc(known), "radial(50% 50%, 180deg, 310deg)");
// Live Deadlock scenario: anonymous MainImage panels matched by PingableEntity on HoverPanel(Accurate) <-> HeroContents.
const handles = [101, 202, 303, 404, 505, -0x7fff0001 | 0];
players.splice(0, players.length, ...[13, 8, 79, 87, 78, 16].map((id, i) => player(id, handles[i])));
markers.splice(0, markers.length,
    marker(undefined, handles[5], true),
    marker(undefined, handles[2]),
    marker(undefined, handles[0]),
    marker(undefined, handles[4], true));
markers.forEach(m => { delete m.FindChildTraverse("MainImage").GetImagePath; });
players[0].FindChildTraverse("HealthBar_Fill").style.clip = "rect(11.39%, 100%, 100%, 0%)"; // ~319deg
players[2].FindChildTraverse("HealthBar_Fill").style.clip = "rect(50%, 100%, 100%, 0%)"; // 180deg
players[4].FindChildTraverse("HealthBar_Fill").style.clip = "rect(100%, 100%, 100%, 0%)"; // 0deg known empty
players[5].FindChildTraverse("HealthBar_Fill").actuallayoutheight = 0; // unlaid out -> unknown
updateRings(hud);
assert.equal(arc(markers[2]), "radial(50% 50%, 0deg, 319deg)");
assert.equal(arc(markers[1]), "radial(50% 50%, 0deg, 180deg)");
assert.equal(arc(markers[3]), null);
assert.equal(markers[3].BHasClass("HemlockHealthKnown"), true);
assert.equal(arc(markers[0]), null);
assert.equal(markers[0].BHasClass("HemlockHealthKnown"), false);
// Sync live HP decrease and PlayerDead/HealthVisible transitions on TopBar.
players[2].FindChildTraverse("HealthBar_Fill").style.clip = "rect(75%, 100%, 100%, 0%)";
players[5].FindChildTraverse("HealthBar_Fill").actuallayoutheight = 50;
updateRings(hud);
assert.equal(arc(markers[1]), "radial(50% 50%, 0deg, 90deg)");
assert.equal(arc(markers[0]), "radial(50% 50%, 0deg, 359.99deg)");
players[2].SetHasClass("HealthVisible", false);
updateRings(hud);
assert.equal(arc(markers[1]), null);
assert.equal(markers[1].BHasClass("HemlockHealthKnown"), false);
players[2].SetHasClass("HealthVisible", true);
// The scoreboard can announce death before a hidden marker returns as a skull.
players[0].SetHasClass("Dead", true);
markers[2].SetHasClass("active", true);
updateRings(hud);
assert.equal(markers[2].BHasClass("HemlockPendingDeath"), true);
assert.equal(arc(markers[2]), null);
markers[2].SetHasClass("PlayerDead", true);
updateRings(hud);
assert.equal(markers[2].BHasClass("HemlockPendingDeath"), false);
assert.equal(arc(markers[2]), null);
assert.equal(markers[2].BHasClass("HemlockHealthKnown"), false);
assert.equal(markers[2].BHasClass("HemlockMarkerReady"), false);
players[0].SetHasClass("Dead", false);
markers[2].SetHasClass("PlayerDead", false);
updateRings(hud);
assert.equal(markers[2].BHasClass("HemlockMarkerReady"), true);
players[0].SetHasClass("HealthVisible", false);
updateRings(hud);
assert.equal(markers[2].BHasClass("HemlockMarkerReady"), true);
// String attributes and signed handles identify the same player, even without a portrait.
players.splice(0, players.length, player(20, -2147483647), player(13, 55));
const anonymous = marker();
anonymous.FindChildTraverse("HoverPanelAccurate").GetAttributeString =
    key => key === "PingableEntity" ? "2147483649" : "";
markers.splice(0, markers.length, anonymous);
updateRings(hud);
assert.match(arc(anonymous), /359.99deg/);
// A stale portrait must not override a different entity after respawn.
markers[0] = marker("tengu", 777);
updateRings(hud);
assert.equal(arc(markers[0]), null);
markers[0] = marker();
markers[0].FindChildTraverse("MainImage").GetImageSrc = () => "heroes/hero_haze_mm.psd";
updateRings(hud);
assert.match(arc(markers[0]), /359.99deg/);
// Shared root handles and different hover targets must not mask child matches.
const order = [4, 0, 5, 2, 1, 3];
players.splice(0, players.length, ...[13,8,79,87,78,16].map((id,i) => player(id, 101+i)));
players.forEach((p,i) => {
    p.GetAttributeInt = () => 999;
    p.FindChildTraverse("HealthBar_Fill").actuallayoutheight = 5*(i+1);
});
markers.splice(0, markers.length, ...order.map(i => marker(undefined, 101+i, true)));
markers.forEach((m,i) => {
    m.GetAttributeInt = () => 999;
    m.FindChildTraverse("HoverPanel").GetAttributeInt = () => 200+i;
});
function checkOrder() {
    updateRings(hud);
    markers.forEach((m,i) => assert.equal(arc(m), "radial(50% 50%, 0deg, " + (order[i]+1)*36 + "deg)"));
}
checkOrder();
// Full handles on one side, indices on the other.
markers.splice(0, markers.length, ...order.map(i => marker(undefined, 0x18000+101+i)));
checkOrder();
// Disjoint IDs with independently recognizable portraits.
const names = ["haze","engineer","familiar","nurse","deadpack","nano"];
markers.splice(0, markers.length, ...order.map(i => marker(names[i], 400+i)));
checkOrder();
// One coincidental index is insufficient evidence.
markers.splice(0, markers.length, ...order.map(i => marker(undefined, i ? 400+i : 0x18000+101)));
updateRings(hud);
assert(markers.every(m => arc(m) === null));
// 12:24:48 dl_midtown: team 3 contains local Haze and five allies.
const amber = panel(), sapphire = panel();
amber.FindChildrenWithClassTraverse = () => players;
sapphire.FindChildrenWithClassTraverse = () => [54,67,69,71,73,75].map(id => player(13,id));
hud.TopBar = panel({TeamFriendly: amber, TeamEnemy: sapphire});
players.splice(0, players.length, ...[13,8,79,87,78,16].map((id,i) => player(id,55+i*2)));
players.forEach((p,i) => p.FindChildTraverse("HealthBar_Fill").actuallayoutheight = 5*(i+1));
markers.splice(0, markers.length, ...[61,63,59,55,65,57].map(id => marker(undefined,id)));
function checkMidtown() {
    updateRings(hud);
    assert.deepEqual(markers.map(arc), [144,180,108,36,216,72].map(n => "radial(50% 50%, 0deg, " + n + "deg)"));
}
amber.SetHasClass("enemy",true);
sapphire.SetHasClass("friend",true);
checkMidtown();
amber.SetHasClass("enemy",false);
sapphire.SetHasClass("friend",false);
checkMidtown();
hud.TopBar = panel({TeamFriendly: sapphire, TeamEnemy: amber});
amber.SetHasClass("enemy",true);
sapphire.SetHasClass("friend",true);
checkMidtown();
// Toggling HP during Tab zoom must leave native marker transforms untouched.
const sizeHeroMarker = new Function(source.slice(source.indexOf("    var markerScales"),
    source.indexOf("    function syncHeroScale")) + "return sizeHeroMarker")();
const tabMarker = marker("haze");
const tabImage = tabMarker.FindChildTraverse("MainImage");
for (const native of ["scaleY(1.3) scaleX(1.3)", "scaleY(1.5) scaleX(1.5)"]) {
    tabMarker.style.transform = native;
    for (const scale of [1, 0.8, undefined, 0.5, 1]) {
        sizeHeroMarker(tabMarker, scale);
        assert.equal(tabMarker.style.transform, native);
        assert.equal(tabImage.style.transform || "", scale && scale !== 1 ? "scale3d(" + scale + ", " + scale + ", 1)" : "");
    }
}
console.log("Minimap HP tests passed");
