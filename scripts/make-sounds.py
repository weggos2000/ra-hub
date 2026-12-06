#!/usr/bin/env python3
"""Synthesizes RA Hub's sounds from scratch: UI blips (WAV) and three music loops (OGG).

    python3 scripts/make-sounds.py      # writes app/rahub/sounds/

Needs numpy, and ffmpeg with libvorbis for the music. Everything here is original."""
import os
import subprocess
import tempfile
import wave

import numpy as np

SR = 32000
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "rahub", "sounds")
rng = np.random.default_rng(7)


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def t_axis(sec):
    return np.arange(int(SR * sec)) / SR


def soft_square(f, t, harmonics=3):
    """A mellow band-limited square: only the first few odd harmonics."""
    out = np.zeros_like(t)
    for k in range(harmonics):
        n = 2 * k + 1
        out += np.sin(2 * np.pi * f * n * t) / n
    return out * 0.8


def triangle(f, t):
    return 2 / np.pi * np.arcsin(np.sin(2 * np.pi * f * t))


def env(n, attack=0.004, decay=None, release=0.01):
    """Attack, then an exponential decay (or a hold), then a short release, all in samples."""
    e = np.ones(n)
    a = max(1, int(SR * attack))
    e[:a] = np.linspace(0, 1, a)
    if decay:
        e[a:] = np.exp(-np.arange(n - a) / (SR * decay))
    r = min(n, max(1, int(SR * release)))
    e[-r:] *= np.linspace(1, 0, r)
    return e


def save_wav(name, x, peak=0.6):
    x = x / (np.max(np.abs(x)) or 1) * peak
    data = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def note(f, sec, voice=soft_square, **kw):
    t = t_axis(sec)
    return voice(f, t) * env(len(t), **kw)


def seq(*parts, gap=0.0):
    out = []
    for p in parts:
        out.append(p)
        if gap:
            out.append(np.zeros(int(SR * gap)))
    return np.concatenate(out)


# ---------------------------------------------------------------- UI sounds

def make_ui():
    t = t_axis(0.026)
    tick = (np.sin(2 * np.pi * 1500 * t) + 0.3 * np.sin(2 * np.pi * 3000 * t)) * env(len(t), 0.001, 0.006)
    save_wav("move.wav", tick, 0.5)
    save_wav("select.wav", seq(note(hz(88), 0.045, decay=0.03), note(hz(93), 0.09, decay=0.04)), 0.55)
    save_wav("back.wav", seq(note(hz(81), 0.045, decay=0.03), note(hz(76), 0.09, decay=0.04)), 0.5)
    t = t_axis(0.07)
    sweep = np.sin(2 * np.pi * np.cumsum(np.linspace(700, 1300, len(t))) / SR) * env(len(t), 0.003, 0.025)
    save_wav("tab.wav", sweep, 0.45)
    t = t_axis(0.09)
    save_wav("nope.wav", soft_square(150, t, 4) * env(len(t), 0.002, 0.03), 0.5)
    # chime: a little bell arpeggio for good news
    total = np.zeros(int(SR * 0.95))
    for i, m in enumerate((84, 88, 91, 96)):
        t = t_axis(0.7)
        f = hz(m)
        bell = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 9)) \
            * env(len(t), 0.002, 0.22)
        s = int(SR * 0.075 * i)
        total[s:s + len(bell)] += bell
    save_wav("chime.wav", total, 0.55)


# ---------------------------------------------------------------- music
# Three loops to choose from in Settings > Music. Each renders into a buffer whose tail wraps
# around to the start, so the loop has no seam.

class Track:
    def __init__(self, seconds):
        self.length = int(SR * seconds)
        self.buf = np.zeros(self.length + SR * 6)

    def add(self, x, at_sec, gain):
        s = int(at_sec * SR) % self.length
        self.buf[s:s + len(x)] += x * gain

    def echo(self, delay, taps=3, feedback=0.35, src=None):
        """Adds a few delayed copies (of src, or of everything so far)."""
        x = self.buf.copy() if src is None else src
        d = int(SR * delay)
        out = np.zeros_like(self.buf)
        for k in range(1, taps + 1):
            out[d * k:] += x[:len(x) - d * k] * feedback ** k
        self.buf += out

    def save(self, name, drive=1.4):
        n = self.length
        tail = self.buf[n:]
        for i in range(0, len(tail), n):
            seg = tail[i:i + n]
            self.buf[:len(seg)] += seg
        x = np.tanh(self.buf[:n] * drive) / drive
        x = x / np.max(np.abs(x)) * 0.85
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "m.wav")
            with wave.open(wav, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(SR)
                w.writeframes((x * 32767).astype("<i2").tobytes())
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-c:a", "libvorbis", "-q:a", "3",
                            os.path.join(OUT, name)], check=True)


def chorus_sine(f, t):
    return 0.5 * (np.sin(2 * np.pi * (f - 0.18) * t) + np.sin(2 * np.pi * (f + 0.18) * t))


def bell(f, t, decay=1.2):
    return (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 3.01 * t) * np.exp(-t * 6)) \
        * np.exp(-t / decay)


def epiano(f, t):
    """FM electric piano: bright at the start, mellow as it decays."""
    mod = 1.1 * np.exp(-t * 5) * np.sin(2 * np.pi * f * t)
    return np.sin(2 * np.pi * f * t + mod) * np.exp(-t * 1.6)


def kick(sec=0.18, top=110, low=45):
    t = t_axis(sec)
    f = low + (top - low) * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.001, 0.06)


def snare(sec=0.14, smooth=6, decay=0.04):
    t = t_axis(sec)
    n = np.convolve(rng.standard_normal(len(t)), np.ones(smooth) / smooth, "same")
    return n * env(len(t), 0.001, decay)


def hat(sec=0.03, decay=0.008):
    t = t_axis(sec)
    return np.diff(rng.standard_normal(len(t) + 1)) * env(len(t), 0.0005, decay)


def ambient():
    """Slow pads and scattered bells, with echoes. No drums."""
    chords = [(48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 52, 57), (43, 50, 55, 59),
              (45, 52, 57, 60), (41, 48, 55, 57)]
    span = 8.0
    tr = Track(span * len(chords))
    for i, ch in enumerate(chords):
        for m in ch:
            t = t_axis(span + 3)
            tr.add(chorus_sine(hz(m), t) * env(len(t), 2.2, None, 2.8), i * span, 0.05)
        t = t_axis(span + 2)
        tr.add(np.sin(2 * np.pi * hz(ch[0] - 12) * t) * env(len(t), 1.5, None, 2), i * span, 0.08)
    bells = Track(tr.length / SR)
    scale = [72, 74, 76, 79, 81, 84, 86, 88]
    times = np.cumsum(rng.choice([1.0, 1.5, 2.0, 3.0], 40))
    for at in times:
        if at >= tr.length / SR:
            break
        m = int(rng.choice(scale))
        t = t_axis(3.0)
        bells.add(bell(hz(m), t, 0.9) * env(len(t), 0.003, None, 0.3), at, 0.09)
    bells.echo(0.5, taps=4, feedback=0.4)
    tr.buf += bells.buf
    tr.save("music-ambient.ogg", 1.2)


def lofi():
    """Jazzy electric piano, a lazy swung beat and a little vinyl crackle."""
    bpm = 74
    beat = 60 / bpm
    bar = 4 * beat
    chords = [((50, 57, 60, 64, 65), 38), ((53, 59, 64, 67), 43), ((52, 55, 59, 62), 48), ((55, 61, 64, 67), 45)]
    bars = 12
    tr = Track(bar * bars)
    swing = lambda e: (e // 2) * beat + (0 if e % 2 == 0 else beat * 0.66)
    for b in range(bars):
        notes, root = chords[b % 4]
        start = b * bar
        for hit, length in ((0, 1.4), (1.5 + 0.16, 2.2)):  # on 1, and pushed onto the 'and' of 2
            for j, m in enumerate(notes):
                t = t_axis(beat * length + 0.4)
                tr.add(epiano(hz(m), t) * env(len(t), 0.004, None, 0.3), start + hit * beat + j * 0.012, 0.075)
        for at, length in ((0, 1.5), (2.5, 1.0), (3.5, 0.5)):
            t = t_axis(beat * length)
            tr.add(np.sin(2 * np.pi * hz(root) * t) * env(len(t), 0.01, 0.9, 0.05), start + at * beat, 0.32)
        tr.add(kick(0.2, 90, 42), start, 0.32)
        tr.add(kick(0.2, 90, 42), start + swing(5), 0.22)
        for e in (2, 6):
            tr.add(snare(0.18, 10, 0.05), start + swing(e), 0.09)
        for e in range(8):
            tr.add(hat(0.035, 0.01), start + swing(e), 0.016 if e % 2 else 0.022)
    # sparse melody on top, in the last third
    for at, m, length in ((8, 76, 1.5), (9.5, 74, 0.5), (10, 72, 2), (12.5, 69, 1.5), (14, 72, 1), (15, 74, 1),
                          (16, 76, 3), (20, 79, 1), (21, 77, 1), (22, 76, 2)):
        t = t_axis(beat * length)
        tr.add(bell(hz(m), t, 0.6) * env(len(t), 0.004, None, 0.08), 8 * bar + at * beat, 0.05)
    crackle = np.zeros(tr.length)
    pops = rng.integers(0, tr.length, int(tr.length / SR * 9))
    crackle[pops] = rng.uniform(-1, 1, len(pops))
    tr.buf[:tr.length] += np.convolve(crackle, np.ones(3) / 3, "same") * 0.05
    tr.save("music-lofi.ogg", 1.3)


def arcade():
    """Upbeat chiptune: driving bass, fast arpeggios and a catchy lead."""
    bpm = 128
    beat = 60 / bpm
    bar = 4 * beat
    prog = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]  # Am F C G
    bars = 16
    tr = Track(bar * bars)
    lead_a = [(0, 1, 76), (1, .5, 81), (1.5, .5, 79), (2, 1, 76), (3, .5, 74), (3.5, .5, 72),
              (4, 1.5, 72), (5.5, .5, 74), (6, 1, 76), (7, 1, 69),
              (8, .5, 67), (8.5, .5, 69), (9, 1, 72), (10, 1, 76), (11, 1, 79),
              (12, 2, 74), (14, 1, 71), (15, 1, 67)]
    lead_b = lead_a[:-3] + [(12, 1, 74), (13, 1, 76), (14, 1, 79), (15, 1, 81)]
    for b in range(bars):
        ch = prog[b % 4]
        start = b * bar
        for e in range(8):  # octave-jumping bass on eighths
            m = ch[0] - 24 + (12 if e % 2 else 0)
            tr.add(note(hz(m), beat / 2 * 0.9, triangle, attack=0.002, decay=0.25, release=0.01), start + e * beat / 2,
                   0.22)
        for i in range(16):
            m = ch[i % 3] + 12 + (12 if (i // 3) % 2 else 0)
            tr.add(note(hz(m), beat / 4 * 0.9, lambda f, t: soft_square(f, t, 2), attack=0.001, decay=0.05,
                        release=0.01), start + i * beat / 4, 0.035)
        for q in range(4):
            if q in (0, 2):
                tr.add(kick(0.15, 130, 50), start + q * beat, 0.3)
            else:
                tr.add(snare(0.12, 3, 0.04), start + q * beat, 0.1)
        for e in range(8):
            tr.add(hat(0.025, 0.006), start + e * beat / 2, 0.02)
    lead = Track(tr.length / SR)
    for first, phrase in ((4, lead_a), (8, lead_a), (12, lead_b)):
        for at, length, m in phrase:
            t = t_axis(beat * length * 0.92)
            f = hz(m) * (1 + 0.005 * np.sin(2 * np.pi * 6 * t) * np.clip(t * 4, 0, 1))
            lead.add(soft_square(f, t, 5) * env(len(t), 0.004, None, 0.03), first * bar + at * beat, 0.075)
    lead.echo(beat * 0.75, taps=2, feedback=0.25)
    tr.buf += lead.buf
    tr.save("music-arcade.ogg", 1.3)


def make_music():
    for f in os.listdir(OUT):
        if f.startswith("music"):
            os.remove(os.path.join(OUT, f))
    ambient()
    lofi()
    arcade()


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    make_ui()
    make_music()
    for f in sorted(os.listdir(OUT)):
        print("%-12s %7d bytes" % (f, os.path.getsize(os.path.join(OUT, f))))
