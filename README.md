![Hemlock cover showing the mod's HUD, minimap, and crosshair settings](docs/images/hemlock-cover.png)

A HUD customization mod for Deadlock. Open **Esc → HEMLOCK** in game.

## Features

• **General.** Classic ability bars, top-bar timers and team soul difference, killstreak effects, and camera controls. In **Health Bar**, you can change the color of the frame and the plate behind the health numbers.

• **Minimap.** Position, size, opacity, Tab zoom, and rune and mid-boss timers. You can also swap the positions of the minimap and the item panel.

• **Crosshair.** Hit markers with a live preview, a reload timer and reload color, status icon colors, and item icons near the crosshair.

• **Video.** Adds a 4:3 option to Deadlock's video settings. When you change resolution in game, Hemlock updates the interface without a restart and fixes layout issues. It adjusts the HUD, shop, and Quick Buy for 4:3 and aligns the shop to the right in 16:10.

## Install

1. Close Deadlock and download `pak01_dir.vpk`. [Releases](https://github.com/hevyars/hemlock/releases)
2. Open **Mods Library → Add Local Mod** in [Deadlock Mod Manager](https://deadlockmods.app/download). Select the VPK and enable Hemlock.
3. Launch Deadlock and open **Esc → HEMLOCK**.

For manual installation, place the VPK in `Deadlock\game\citadel\addons` under an unused name such as `pak99_dir.vpk`. In `Deadlock\game\citadel\gameinfo.gi`, add `Game citadel/addons` above `Game citadel` in `SearchPaths`.

Settings save automatically when the helper page loads. Use **Reset** in Hemlock to restore defaults. [Settings helper](https://hevyars.github.io/hemlock-settings/)

## Build

Requires Windows, Deadlock, Python 3.9 or newer, and [Source 2 Viewer CLI 21.1](https://github.com/ValveResourceFormat/ValveResourceFormat/releases/tag/21.1).

```powershell
python tools\build.py --viewer "C:\Tools\Source2Viewer\Source2Viewer-CLI.exe"
```

Run from the repository root. For a custom Steam library, add `--game "D:\SteamLibrary\steamapps\common\Deadlock\game"`. The result is `build\pak01_dir.vpk`.

## Credits

Hemlock is an unofficial community mod. Deadlock and its original assets belong to Valve.

Thanks to Bezna for the 4:3 setting idea. [Original mod](https://gamebanana.com/mods/682834) · [Third-party notices](THIRD_PARTY_NOTICES.md)
