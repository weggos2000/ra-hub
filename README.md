# RA Hub

A RetroAchievements app for handhelds running **CrossMix-OS** (made on a TrimUI Smart Pro S). Browse your games, achievements, friends and profile in a fast, controller-friendly interface, with six layouts and ten color themes.

![Hybrid layout](docs/screenshots/home-hybrid.png)

## Features

- **Home widgets:** last played game, profile, recent unlocks, leaderboard, Achievement of the Week, stats, trophy case, friends, games, Want to Play and head-to-head. Choose which are on Home and their order (per layout) in Settings > Home screen; hidden ones are on page 2 (R2)
- **Games:** every game with progress, sortable; open one to see all its achievements with filters (all, unlocked, locked, hardcore, softcore, missable)
- **Missable achievements** are tagged in red, and each game shows how many missables you still need. Progression and win-condition achievements are tagged too
- **Compare with friends:** open a game from a friend's page to see their unlocks next to yours
- **Add friends:** search any username, add them to RA Hub, or scan a QR code to follow them on RetroAchievements from your phone. People who follow you show up as suggestions
- **Leaderboard:** you and the people you follow, ranked by hardcore points, softcore points, both, or RetroPoints
- **Game leaderboards:** every leaderboard of a game, with your rank and the top entries
- **Head-to-head:** you against a friend across all games you both play
- **Stats:** points per day, week or month over 7 days, 30 days, 90 days, a year or all time, plus streaks, best day and top consoles
- **Trophy case:** every badge you've earned
- **Want to Play:** your RetroAchievements list, plus games you add in RA Hub from any game page or by browsing any console's games (Find games)
- **Achievement of the Week:** this week's challenge and whether you have it
- **Profile:** points, rank, beaten and mastered games, and awards
- **Hardcore-only mode:** hide everything you unlocked in softcore
- **Sign in from your phone:** scan a QR code and type your API key on your phone, or use the on-screen keyboard
- **Six layouts** with a live preview: Hybrid, Console, Dashboard, Spotlight, Sidebar and Minimal
- **Ten themes** (including a light one) plus accent colors
- **Sound:** UI sound effects and three background music tracks (Ambient, Lo-fi, Arcade), each with its own volume, or off
- Wi-Fi signal and battery in the status bar, auto refresh, offline cache

| | |
|---|---|
| ![Spotlight](docs/screenshots/home-spotlight.png) | ![Sidebar](docs/screenshots/home-sidebar.png) |
| ![Console](docs/screenshots/home-console.png) | ![Minimal](docs/screenshots/home-minimal.png) |
| ![Games](docs/screenshots/games.png) | ![Game](docs/screenshots/game.png) |
| ![Settings](docs/screenshots/settings.png) | ![Layout preview](docs/screenshots/layout-preview.png) |
| ![Stats](docs/screenshots/stats.png) | |

## Install

1. Download `RAHub-vX.Y.zip` from the [latest release](../../releases/latest).
2. Unzip it into `Apps/` on your SD card, so you get `/mnt/SDCARD/Apps/RAHub/`.
3. Start **RA Hub** from the Apps section.

On first start you sign in with your RetroAchievements **username** and **Web API key**. Find the key at [retroachievements.org/settings](https://retroachievements.org/settings) under *Keys*. If RetroArch is already signed in to RetroAchievements, the username is filled in for you.

Your username and key are stored only on the handheld, in `Apps/RAHub/data/settings.json`. Sign out in Settings to remove them.

## Controls

| Button | Action |
|---|---|
| D-pad / stick | Move |
| A | Open / select |
| B | Back (from a tab: back to Home) |
| L1 / R1 | Switch tabs |
| X / Y | Context actions (shown in the bottom bar) |
| R2 | On Home: page 2 with your hidden widgets |
| L2 / R2 | Switch hardcore / all counting when comparing |
| Right stick | Scroll the preview in the layout preview and Home screen editor |
| Select | Settings |
| Start | Refresh |
| Menu | Quit |

## Requirements

Built for CrossMix-OS, which ships Python 3.11, SDL2 and Pillow. PySDL2 and qrcode are bundled in `app/lib`. It should work on other Linux handhelds with Python 3, SDL2 and Pillow, but the paths in `launch.sh` are CrossMix-specific.

## Running on a PC

```sh
pip install pillow
cd app
python3 main.py --data /path/to/some/folder
```

Keyboard: arrows, Enter = A, Backspace = B, X/Y, Q/E = L1/R1, Z/C = L2/R2, Tab = Select, S = Start, Esc = quit. Useful flags: `--offline` (use cached data), `--layout NAME`, `--theme NAME`, and `--shot out.png --keys "r1 a" --wait 5` for screenshots (`SDL_VIDEODRIVER=offscreen` to run headless).

## Building a release

```sh
./scripts/build-release.sh   # writes dist/RAHub-v<version>.zip
```

The version lives in `app/rahub/__init__.py`.

## License

MIT, see [LICENSE](LICENSE). Bundled components are listed in [THIRD_PARTY.md](THIRD_PARTY.md).

RA Hub is a fan-made app and is not affiliated with RetroAchievements. All data comes from the public [RetroAchievements Web API](https://api-docs.retroachievements.org/).
