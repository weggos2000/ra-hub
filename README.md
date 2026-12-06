# RA Hub

A RetroAchievements app for handhelds running **CrossMix-OS** (made on a TrimUI Smart Pro S). Browse your games, achievements, friends and profile in a fast, controller-friendly interface, with six layouts and ten color themes.

![Hybrid layout](docs/screenshots/home-hybrid.png)

## Features

- **Home:** your last played game, recent unlocks, and a leaderboard widget against the people you follow
- **Games:** every game with progress, sortable; open one to see all its achievements with filters (all, unlocked, locked, hardcore, softcore)
- **Compare with friends:** open a game from a friend's page to see their unlocks next to yours
- **Add friends:** search any username, add them to RA Hub, or scan a QR code to follow them on RetroAchievements from your phone. People who follow you show up as suggestions
- **Leaderboard:** you and the people you follow, ranked by hardcore points, softcore points, both, or RetroPoints
- **Profile:** points, rank, beaten and mastered games, and awards
- **Hardcore-only mode:** hide everything you unlocked in softcore
- **Sign in from your phone:** scan a QR code and type your API key on your phone, or use the on-screen keyboard
- **Six layouts** with a live preview: Hybrid, Console, Dashboard, Spotlight, Sidebar and Minimal
- **Ten themes** (including a light one) plus accent colors
- Wi-Fi signal and battery in the status bar, auto refresh, offline cache

| | |
|---|---|
| ![Spotlight](docs/screenshots/home-spotlight.png) | ![Sidebar](docs/screenshots/home-sidebar.png) |
| ![Console](docs/screenshots/home-console.png) | ![Minimal](docs/screenshots/home-minimal.png) |
| ![Games](docs/screenshots/games.png) | ![Game](docs/screenshots/game.png) |
| ![Settings](docs/screenshots/settings.png) | ![Layout preview](docs/screenshots/layout-preview.png) |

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
| L2 / R2 | Switch hardcore / all counting when comparing |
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
