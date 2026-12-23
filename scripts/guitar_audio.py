"""
Plucked-string guitar sound, generated from the same data as the on-screen
diagram so that what you hear is exactly what you see. No samples needed.
"""

import os
import subprocess
import wave
import numpy as np

SR = 44100
OPEN_MIDI = [40, 45, 50, 55, 59, 64]        # E2 A2 D3 G3 B3 E4


def pluck(midi, seconds, rng):
    """Karplus-Strong string: a burst of noise circulating in a damped loop."""
    freq = 440.0 * 2 ** ((midi - 69) / 12)
    period = int(SR / freq - 0.5)
    n = int(seconds * SR * 1.02) + period

    burst = rng.uniform(-1, 1, period)
    for _ in range(3):                      # soften the pick
        burst = 0.5 * (burst + np.roll(burst, 1))
    burst -= np.roll(burst, max(1, int(period * 0.18)))     # pick position
    burst /= np.abs(burst).max()

    loss = 10 ** (-3 * period / SR / 4.0)   # fades by 60 dB in about 4 seconds
    out = np.zeros(n + period + 1)
    out[1:period + 1] = burst
    for i in range(period + 1, n, period):
        j = min(i + period, n)
        out[i:j] = loss * 0.5 * (out[i - period:j - period] + out[i - period - 1:j - period - 1])

    # The loop can only hold a whole number of samples; resample to exact pitch
    step = freq * (period + 0.5) / SR
    t = np.arange(int(seconds * SR)) * step + 1
    return np.interp(t, np.arange(len(out)), out)


def render(events, seconds):
    """events = [(start_seconds, midi, volume)] -> mono samples."""
    rng = np.random.default_rng(7)
    mix = np.zeros(int(seconds * SR))
    for start, midi, volume in events:
        i = int(start * SR)
        tone = pluck(midi, seconds - start, rng)[:len(mix) - i]
        mix[i:i + len(tone)] += volume * tone
    fade = int(0.35 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    return 0.8 * mix / np.abs(mix).max()


def pitches(diagram):
    return sorted((OPEN_MIDI[s] + fret, is_root) for s, fret, _, is_root in diagram["dots"])


def strum_events(diagram, at):
    """Down-strum, low string to high."""
    notes = [OPEN_MIDI[s] + fret for s, fret, _, _ in sorted(diagram["dots"])]
    return [(at + i * 0.035, m, 0.8) for i, m in enumerate(notes)]


def scale_run(diagram):
    """One octave up from the lowest root (or whatever the position holds)."""
    notes = pitches(diagram)
    low = next((m for m, is_root in notes if is_root), notes[0][0])
    return sorted({m for m, _ in notes if low <= m <= low + 12})


def write_mp3(samples, path, sr=SR, audio_filter="anull"):
    wav = path.replace(".mp3", ".wav")
    with wave.open(wav, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-i", wav, "-af", audio_filter, "-ar", str(SR), "-ac", "1",
                    "-codec:a", "libmp3lame", "-b:a", "192k", path], capture_output=True, check=True)
    os.remove(wav)


BODY = "highpass=f=70,equalizer=f=120:t=q:w=1:g=3,lowpass=f=6500,aecho=0.9:0.5:23|41:0.18|0.12"


def write_demo(diagram, path):
    """Each string in turn and then the strum; or one octave of the scale."""
    if diagram["kind"] == "scale":
        run = scale_run(diagram)
        events = [(i * 0.32, m, 0.8) for i, m in enumerate(run)]
        seconds = len(run) * 0.32 + 1.2
    else:
        notes = [OPEN_MIDI[s] + fret for s, fret, _, _ in sorted(diagram["dots"])]
        events = [(i * 0.36, m, 0.7) for i, m in enumerate(notes)]
        at = len(notes) * 0.36 + 0.25
        events += strum_events(diagram, at)
        seconds = at + 2.3
    write_mp3(render(events, seconds), path, audio_filter=BODY)


def write_strum(diagram, path, seconds=2.6):
    events = [(0.05, scale_run(diagram)[0], 0.8)] if diagram["kind"] == "scale" else strum_events(diagram, 0.05)
    write_mp3(render(events, seconds), path, audio_filter=BODY)
