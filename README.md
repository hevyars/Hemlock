![Hemlock logo and the General, Minimap, and Crosshair settings panels](docs/images/hemlock-github.png)

Hemlock adds an in-game settings menu for Deadlock’s HUD, camera controls, and other quality-of-life features. You can switch to classic ability bars, change health bar colors and killstreak effects, and show the soul difference between teams and the Unstable Rift timer in the top bar. You can also adjust the minimap’s position, size, and opacity and customize hit markers, reload indicators, and status icon colors. Hemlock is designed to have minimal impact on FPS.

Hemlock adds support for 4:3 resolutions and automatically adjusts the HUD and in-game shop when you switch resolutions in-game.

Open **Esc → HEMLOCK** to adjust settings over the live HUD. Choose **General**, **Minimap**, or **Crosshair**, then select a section on the left. Each tab remembers its last section while the menu is open. Close the window with **×** or **Esc** to return directly to gameplay.

## Features

- **General.** Classic ability bars, ultimate cooldown timers, team soul difference and the Unstable Rift timer in the top bar, killstreak effects, hideout testing tools, and camera controls (`aspect ratio` and `hero FOV`), plus an option to sync all custom HUD colors together. In **Health Bar**, you can customize the frame and number-plate colors and enable simplified hero health bars with five styles (`Blocks`, `Bars`, `Clean`, `Thin`, and `Pill`) and an option for creeps, neutrals, and towers.

- **Minimap.** Position, size, opacity, Tab zoom, rune and mid-boss timers, and map spawn alerts. You can also swap the positions of the minimap and the item panel.

- **Crosshair.** Hit markers with a live preview, a reload timer (with an option to hide the stock reload ring), custom reload and status icon colors with HEX support, and item icons near the crosshair.

- **Video.** Adds a 4:3 option to Deadlock's video settings. When you change resolution in game, Hemlock updates the interface without a restart and fixes layout issues. It adjusts the HUD, shop, and Quick Buy for 4:3 and aligns the shop to the right in 16:10.

## Install

1. Close Deadlock and download `pak01_dir.vpk`. [Releases](https://github.com/hevyars/hemlock/releases)
2. Import the VPK into your mod manager and enable Hemlock. [Deadlock Mod Manager](https://deadlockmods.app/download) · [Grimoire](https://grimoiremods.com/download)
3. Launch Deadlock and open **Esc → HEMLOCK**.

For manual installation, place the VPK in `Deadlock\game\citadel\addons` under an unused name such as `pak99_dir.vpk`. If addon loading is not configured, add `Game citadel/addons` above `Game citadel` in the `SearchPaths` section of `Deadlock\game\citadel\gameinfo.gi`.

Hemlock stores preferences on this PC through its settings helper. If the helper is unavailable, edits apply for the current session. Hemlock retries while the HUD is running and saves pending edits when the helper responds. To restore defaults for the visible section only, select **Reset** at the bottom of the sidebar and confirm. Switching sections cancels a pending reset. [Settings helper](https://hevyars.github.io/hemlock-settings/)

## Build

Requires Windows, Deadlock, Python 3.9 or newer, and [Source 2 Viewer CLI 21.1](https://github.com/ValveResourceFormat/ValveResourceFormat/releases/tag/21.1).

```powershell
python tools\build.py --viewer "C:\Tools\Source2Viewer\Source2Viewer-CLI.exe"
```

Run from the repository root. For a custom Steam library, add `--game "D:\SteamLibrary\steamapps\common\Deadlock\game"`. The build produces `build\pak01_dir.vpk`.

For a smaller VPK, install Node.js and place the Terser browser bundle at `build\terser.mjs`, or pass its path with `--terser`. The build uses the local bundle automatically when Node.js is available. Use `--no-minify` for debugging. With Node.js installed, the build also checks the syntax of every script extracted from the candidate VPK.

## Credits

Hemlock is an unofficial community mod. Deadlock and its original assets belong to Valve.

- Thanks to Predi for implementing classic progress bars in the new game client. [Old Abilities Progress Bars (Legacy Durations)](https://gamebanana.com/mods/658996)
- Thanks to Bezna for implementing the 4:3 option in the settings menu. [4:3/4x3 Ratio in Video Settings](https://gamebanana.com/mods/682834)
- Thanks to Hanturaya for implementing active and passive items. [Always Show Passive Items and Actives Icons](https://gamebanana.com/mods/601444)
- Thanks to bonclide for the Unstable Rift timer. [Top Bar Plus](https://gamebanana.com/mods/623518)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
