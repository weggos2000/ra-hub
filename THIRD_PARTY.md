# Third-party components

RA Hub's own code is MIT licensed (see `LICENSE`). The release also bundles:

| Component | Where | License |
|---|---|---|
| [PySDL2](https://github.com/py-sdl/py-sdl2) 0.9.17 | `app/lib/sdl2/` | Public domain (CC0), or zlib where that isn't recognised. See `app/lib/sdl2/LICENSE.txt` |
| [python-qrcode](https://github.com/lincolnloop/python-qrcode) 8.2 | `app/lib/qrcode/` | BSD. See `app/lib/qrcode/LICENSE` |
| [Noto Sans](https://notofonts.github.io/), Noto Sans Symbols 2 and [Noto Emoji](https://fonts.google.com/noto/specimen/Noto+Emoji) | `app/fonts/` | SIL Open Font License 1.1. See `app/fonts/OFL.txt` |
| Mozilla CA certificate bundle (via [certifi](https://github.com/certifi/python-certifi)) | `app/cacert.pem` | MPL 2.0 |

The sound effects and music in `app/rahub/sounds/` are original, synthesized by `scripts/make-sounds.py`, and MIT licensed like the code.

SDL2, SDL2_mixer, Python and Pillow are not bundled: they come with CrossMix-OS.

RA Hub is not affiliated with RetroAchievements. Game art, badges and avatars are loaded from retroachievements.org.
