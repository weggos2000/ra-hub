#!/bin/sh
# RA Hub: RetroAchievements browser for CrossMix-OS (Python + SDL2).
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"
export PATH="/mnt/SDCARD/System/bin:$PATH"
export LD_LIBRARY_PATH="/mnt/SDCARD/System/lib:/usr/trimui/lib:/usr/lib:$LD_LIBRARY_PATH"
export PYSDL2_DLL_PATH=/usr/lib
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$APP_DIR/data"
LOG="$APP_DIR/data/log.txt"
echo "=== $(date) ===" >"$LOG"
/mnt/SDCARD/System/bin/python3 "$APP_DIR/main.py" >>"$LOG" 2>&1
echo "exit code $?" >>"$LOG"
