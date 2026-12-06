"""Color themes and persisted settings."""
import json
import os

THEMES = {
    "RetroAchievements": {
        "bg_top": (20, 26, 44, 255), "bg_bottom": (9, 11, 20, 255),
        "panel": (29, 36, 58), "panel_hi": (42, 52, 82), "panel_lo": (21, 26, 43),
        "text": (238, 241, 248), "dim": (152, 163, 188), "faint": (92, 103, 130),
        "accent": (245, 197, 66), "accent_text": (24, 20, 8),
        "accent2": (96, 156, 255), "good": (92, 206, 128), "online": (92, 214, 120),
        "mastered": (245, 197, 66), "beaten": (170, 184, 212), "track": (16, 20, 34),
    },
    "Midnight": {
        "bg_top": (14, 14, 18, 255), "bg_bottom": (4, 4, 6, 255),
        "panel": (26, 26, 32), "panel_hi": (40, 40, 50), "panel_lo": (18, 18, 22),
        "text": (240, 240, 244), "dim": (150, 150, 162), "faint": (88, 88, 100),
        "accent": (64, 200, 255), "accent_text": (4, 18, 26),
        "accent2": (170, 120, 255), "good": (92, 214, 140), "online": (92, 214, 140),
        "mastered": (255, 205, 80), "beaten": (176, 184, 200), "track": (12, 12, 16),
    },
    "Ember": {
        "bg_top": (34, 16, 18, 255), "bg_bottom": (12, 6, 8, 255),
        "panel": (48, 26, 30), "panel_hi": (68, 38, 42), "panel_lo": (36, 19, 22),
        "text": (250, 238, 232), "dim": (196, 160, 152), "faint": (130, 96, 92),
        "accent": (255, 120, 72), "accent_text": (32, 10, 4),
        "accent2": (255, 196, 92), "good": (140, 214, 110), "online": (140, 214, 110),
        "mastered": (255, 205, 92), "beaten": (210, 186, 178), "track": (24, 12, 14),
    },
}


def _theme(bg_top, bg_bottom, panel, panel_hi, panel_lo, text, dim, faint, accent, accent_text, accent2,
           good, mastered, beaten, track, online=None):
    return {"bg_top": bg_top + (255,), "bg_bottom": bg_bottom + (255,), "panel": panel, "panel_hi": panel_hi,
            "panel_lo": panel_lo, "text": text, "dim": dim, "faint": faint, "accent": accent,
            "accent_text": accent_text, "accent2": accent2, "good": good, "online": online or good,
            "mastered": mastered, "beaten": beaten, "track": track}


THEMES.update({
    "Ocean": _theme((12, 34, 46), (4, 14, 22), (20, 48, 62), (30, 68, 86), (14, 36, 48), (230, 246, 250),
                    (140, 180, 194), (78, 112, 126), (64, 214, 200), (4, 30, 28), (110, 160, 255), (100, 220, 150),
                    (250, 210, 90), (170, 196, 206), (8, 24, 32)),
    "Forest": _theme((18, 34, 22), (6, 14, 8), (28, 50, 34), (40, 70, 48), (20, 38, 26), (236, 246, 232),
                     (160, 186, 158), (96, 120, 96), (150, 214, 90), (16, 30, 6), (240, 196, 90), (120, 220, 140),
                     (250, 206, 92), (182, 198, 176), (12, 24, 14)),
    "Sakura": _theme((40, 20, 36), (16, 8, 16), (58, 30, 52), (82, 44, 74), (44, 22, 40), (252, 236, 246),
                     (206, 160, 190), (140, 100, 128), (255, 140, 186), (40, 6, 24), (180, 150, 255), (140, 220, 160),
                     (255, 208, 110), (214, 190, 206), (30, 14, 26)),
    "Grape": _theme((28, 18, 46), (10, 6, 20), (42, 30, 66), (60, 44, 92), (32, 22, 52), (242, 236, 255),
                    (176, 160, 210), (110, 96, 146), (190, 140, 255), (24, 8, 44), (255, 121, 198), (120, 220, 150),
                    (255, 210, 100), (196, 186, 220), (20, 12, 34)),
    "Mono": _theme((26, 26, 28), (8, 8, 9), (38, 38, 41), (56, 56, 60), (28, 28, 30), (242, 242, 244),
                   (160, 160, 166), (100, 100, 106), (236, 236, 240), (18, 18, 20), (150, 150, 160), (170, 220, 170),
                   (236, 236, 240), (150, 150, 158), (18, 18, 20)),
    "Pocket": _theme((34, 60, 30), (14, 30, 14), (48, 84, 44), (66, 110, 58), (38, 68, 34), (214, 232, 170),
                     (160, 190, 120), (110, 140, 84), (176, 214, 40), (16, 40, 12), (232, 210, 110), (176, 214, 40),
                     (232, 210, 110), (170, 194, 140), (24, 44, 22)),
    "Paper": _theme((242, 239, 232), (220, 215, 205), (255, 255, 255), (246, 238, 220), (234, 229, 219),
                    (30, 30, 36), (96, 96, 108), (150, 148, 156), (214, 140, 20), (255, 255, 255), (40, 110, 220),
                    (40, 150, 80), (206, 150, 20), (120, 130, 150), (226, 221, 211)),
})

# Accent colour on top of any theme ("Theme" keeps the theme's own)
ACCENTS = {
    "Theme": None,
    "Gold": (245, 197, 66), "Sky": (80, 170, 255), "Rose": (255, 110, 150), "Mint": (80, 220, 160),
    "Coral": (255, 120, 90), "Violet": (170, 130, 255), "Lime": (170, 220, 60), "Ice": (200, 230, 255),
}


def readable_on(rgb):
    """Dark or light text for a given background colour."""
    r, g, b = rgb[:3]
    return (20, 20, 24) if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else (255, 255, 255)


LAYOUTS = ["Hybrid", "Console", "Dashboard", "Spotlight", "Sidebar", "Minimal"]
LAYOUT_INFO = {
    "Hybrid": "Tabs on top, your widgets as a grid of cards",
    "Console": "Tabs on top, a big 'continue' card and rows you scroll through",
    "Dashboard": "Everything as tiles on one screen, no tabs",
    "Spotlight": "Your game's art fills the screen, widgets in a strip below",
    "Sidebar": "Navigation in a rail on the left instead of tabs",
    "Minimal": "Calm and text-first: a greeting and one line per widget",
}

DEFAULTS = {
    "username": "",
    "api_key": "",
    # look
    "layout": "Hybrid",
    "theme": "RetroAchievements",
    "accent": "Theme", "local_friends": [], "local_wtp": [], "stats_range": "30 days",
    "home_widgets": {},  # layout -> widget keys; a layout not listed uses its own defaults,
    "art_backgrounds": True,
    "animations": True,
    "clock": "24-hour",
    "battery": True,
    # achievements
    "hardcore_only": False,
    "show_softcore": True,
    "game_sort": "Recent",
    "ach_order": "Unlocked first",
    "ach_filter": "All",
    "hide_empty_games": False,
    # friends
    "show_offline_friends": True,
    "friend_sort": "Online first",
    "leaderboard_mode": "Hardcore",
    # general
    "start_tab": "Home",
    "auto_refresh": "Off",
    # sound
    "sfx_volume": "Medium",
    "music": "Ambient",
    "music_volume": "Low",
}

CHOICES = {
    "layout": LAYOUTS,
    "clock": ["24-hour", "12-hour", "Off"],
    "game_sort": ["Recent", "Progress", "Name", "Console"],
    "ach_order": ["Unlocked first", "Game order", "Points", "Rarest first", "Locked first"],
    "ach_filter": ["All", "Unlocked", "Hardcore", "Softcore", "Locked", "Missable"],
    "friend_sort": ["Online first", "Points", "Name"],
    "leaderboard_mode": ["Hardcore", "Softcore", "Both", "RetroPoints"],
    "accent": list(ACCENTS),
    "start_tab": ["Home", "Games", "Friends", "Profile"],
    "auto_refresh": ["Off", "5 min", "15 min", "30 min"],
    "sfx_volume": ["Off", "Low", "Medium", "High"],
    "music": ["Off", "Ambient", "Lo-fi", "Arcade"],
    "music_volume": ["Low", "Medium", "High"],
}


class Settings:
    def __init__(self, path):
        self.path = path
        self.data = dict(DEFAULTS)
        try:
            with open(path) as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.data.get(k, DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    def colors(self, theme=None, accent=None):
        theme = theme or self["theme"]
        accent = accent or self["accent"]
        key = (theme, accent)
        cache = self.__dict__.setdefault("_colors", {})
        if key not in cache:
            c = dict(THEMES.get(theme, THEMES["RetroAchievements"]))
            a = ACCENTS.get(accent)
            if a:
                c["accent"] = a
                c["accent_text"] = readable_on(a)
            cache[key] = c
        return cache[key]
