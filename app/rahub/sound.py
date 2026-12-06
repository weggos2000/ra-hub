"""Sound effects and background music through SDL_mixer.

Everything here fails quietly: with no mixer library (e.g. a PC without SDL2_mixer) or no audio
device, the app simply stays silent."""
import os
import time

LEVELS = {"Off": 0, "Low": 40, "Medium": 72, "High": 110}           # of SDL's 128
MUSIC_LEVELS = {"Low": 22, "Medium": 44, "High": 72}
TRACKS = {"Ambient": "music-ambient.ogg", "Lo-fi": "music-lofi.ogg", "Arcade": "music-arcade.ogg"}
EFFECTS = ("move", "select", "back", "tab", "nope", "chime")


class Sound:
    def __init__(self, settings):
        self.settings = settings
        self.mix = None
        self.chunks = {}
        self.music = None
        self.track = None  # the name of the loaded track
        self.last = {}
        self.dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")

    def start(self):
        try:
            import sdl2
            import sdl2.sdlmixer as mix
            if sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_AUDIO) != 0:
                return
            mix.Mix_Init(mix.MIX_INIT_OGG)
            if mix.Mix_OpenAudio(44100, sdl2.AUDIO_S16SYS, 2, 1024) != 0:
                return
            mix.Mix_AllocateChannels(8)
            for name in EFFECTS:
                c = mix.Mix_LoadWAV(os.path.join(self.dir, name + ".wav").encode())
                if c:
                    self.chunks[name] = c
            self.mix = mix
        except Exception as e:  # no mixer: silent app
            print("sound off:", e, flush=True)
            return
        self.apply()

    def apply(self):
        """Volumes from the settings; starts or stops the music to match."""
        mix = self.mix
        if not mix:
            return
        level = LEVELS.get(self.settings["sfx_volume"], 0)
        for name, c in self.chunks.items():
            mix.Mix_VolumeChunk(c, int(level * (0.6 if name == "move" else 1)))
        mix.Mix_VolumeMusic(MUSIC_LEVELS.get(self.settings["music_volume"], MUSIC_LEVELS["Low"]))
        track = self.settings["music"] if self.settings["music"] in TRACKS else None
        if track != self.track:  # switched track (or turned music on/off): swap it with a short fade
            mix.Mix_HaltMusic()
            if self.music:
                mix.Mix_FreeMusic(self.music)
            self.music, self.track = None, track
            if track:
                self.music = mix.Mix_LoadMUS(os.path.join(self.dir, TRACKS[track]).encode()) or None
                if self.music:
                    mix.Mix_FadeInMusic(self.music, -1, 1500)

    def play(self, name):
        if not self.mix or name not in self.chunks or not LEVELS.get(self.settings["sfx_volume"]):
            return
        now = time.time()
        if name != "chime" and now - self.last.get("chime", 0) < 0.3:  # the chime already said it
            return
        if now - self.last.get(name, 0) < 0.05:  # held d-pad repeats: don't machine-gun
            return
        self.last[name] = now
        self.mix.Mix_PlayChannel(-1, self.chunks[name], 0)

    def quit(self):
        if not self.mix:
            return
        try:
            self.mix.Mix_HaltMusic()
            if self.music:
                self.mix.Mix_FreeMusic(self.music)
            for c in self.chunks.values():
                self.mix.Mix_FreeChunk(c)
            self.mix.Mix_CloseAudio()
            self.mix.Mix_Quit()
        except Exception:
            pass
        self.mix = None


def sound_for(btn, handled):
    """Which effect a button press makes, given whether the screen used it."""
    if btn in ("up", "down", "left", "right"):
        return "move" if handled else None
    if btn in ("l1", "r1", "l2", "r2"):
        return "tab" if handled else ("nope" if btn == "r2" else None)
    if btn == "b":
        return "back"
    if btn in ("a", "x", "y"):
        return "select" if handled else None
    return None
