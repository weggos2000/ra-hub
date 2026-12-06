"""RA Hub: a RetroAchievements browser for CrossMix-OS handhelds."""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "lib"))
sys.path.insert(0, BASE)

from rahub.app import main  # noqa: E402

if __name__ == "__main__":
    main(BASE)
