"""
Step 2: Generate the audio
- Voice: Kokoro-82M running on this machine. Free, no API key. The model
  (about 350 MB) is downloaded once and cached. Falls back to gTTS, then espeak.
- Guitar: the chord or scale from the on-screen diagram, played.
"""

import hashlib
import json
import os
import re
import subprocess
import requests

from guitar_audio import write_demo, write_mp3, write_strum
from guitar_theme import SEGMENTS, build_diagram, build_variation, clean

# ── VOICE CONFIGURATION ──────────────────────────────────────────────────────
# Female: af_heart, af_bella, af_nicole, af_sarah, bf_emma, bf_isabella
# Male:   am_michael, am_adam, am_puck, bm_george, bm_lewis
VOICE_NAME = "am_michael"
VOICE_SPEED = 1.05

MODEL_DIR = os.path.expanduser(os.environ.get("KOKORO_DIR", "~/.cache/kokoro"))
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


# ── Pronunciation ────────────────────────────────────────────────────────────
QUALITY = {
    "": "", "m": " minor", "min": " minor", "maj": " major", "5": " five", "6": " six", "7": " seven",
    "9": " nine", "m6": " minor six", "m7": " minor seven", "min7": " minor seven", "m9": " minor nine",
    "maj7": " major seven", "maj9": " major nine", "add9": " add nine", "sus2": " suss two",
    "sus4": " suss four", "7sus4": " seven suss four", "dim": " diminished", "dim7": " diminished seven",
    "aug": " augmented", "m7b5": " minor seven flat five", "7#9": " seven sharp nine",
}
CHORD = re.compile(
    r"(?<![\w'/])([A-G])([#b]?)(" + "|".join(sorted(map(re.escape, QUALITY), key=len, reverse=True))
    + r")(?:/([A-G])([#b]?))?(?![\w#'/])")
ACCIDENTAL = {"": "", "#": " sharp", "b": " flat"}


def speakable(text):
    """
    Spell out guitar shorthand for the voice only; captions keep the original.
    'Em7' -> 'E minor seven', 'F#' -> 'F sharp', and the note A -> 'eigh',
    because the voice otherwise reads it as the word 'a'.
    """
    text = clean(text)

    def chord(m):
        note, acc, quality, bass, bass_acc = m.groups()
        spoken = note + ACCIDENTAL[acc] + QUALITY[quality]
        if bass:
            spoken += f" over {bass}{ACCIDENTAL[bass_acc]}"
        return spoken

    text = CHORD.sub(chord, text)
    text = re.sub(r"\bb([2-79])(?:rd|th|nd)?\b", r"flat \1", text)
    text = re.sub(r"#([1-9])", r"sharp \1", text)
    # "A" is a note before a musical word or punctuation, or anywhere mid-sentence
    text = re.sub(r"\bA(?= (?:minor|major|flat|sharp|string|suss|add|diminished|augmented|seven|nine|and|to)\b|[,.;:!?-]|$)",
                  "eigh", text)
    return re.sub(r"(?<=[\w,] )A(?= )", "eigh", text)


# ── Voices ───────────────────────────────────────────────────────────────────
def fetch_model():
    os.makedirs(MODEL_DIR, exist_ok=True)
    for name, sha256 in MODEL_FILES.items():
        path = os.path.join(MODEL_DIR, name)
        if os.path.exists(path):
            continue
        print(f"Downloading {name}...")
        digest = hashlib.sha256()
        with requests.get(MODEL_URL + name, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(path + ".part", "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
                    digest.update(chunk)
        if digest.hexdigest() != sha256:
            raise ValueError(f"{name}: checksum mismatch")
        os.replace(path + ".part", path)


def kokoro_voice(texts, paths):
    from kokoro_onnx import Kokoro
    fetch_model()
    kokoro = Kokoro(*[os.path.join(MODEL_DIR, n) for n in MODEL_FILES])
    lang = "en-gb" if VOICE_NAME.startswith("b") else "en-us"
    for text, path in zip(texts, paths):
        samples, sr = kokoro.create(text, voice=VOICE_NAME, speed=VOICE_SPEED, lang=lang)
        write_mp3(samples, path, sr)


def gtts_voice(texts, paths):
    from gtts import gTTS
    for text, path in zip(texts, paths):
        gTTS(text=text, lang="en").save(path)


def espeak_voice(texts, paths):
    for text, path in zip(texts, paths):
        wav = path.replace(".mp3", ".wav")
        subprocess.run(["espeak-ng", "-v", "en-us+m3", "-s", "155", "-w", wav, text],
                       capture_output=True, check=True)
        subprocess.run(["ffmpeg", "-y", "-i", wav, "-codec:a", "libmp3lame", "-qscale:a", "2", path],
                       capture_output=True, check=True)
        os.remove(wav)


def generate_voice(texts, paths):
    """One engine reads the whole script, so the voice never changes mid-video."""
    for name, engine in [("Kokoro", kokoro_voice), ("gTTS", gtts_voice), ("espeak", espeak_voice)]:
        try:
            engine(texts, paths)
            return name
        except Exception as e:
            print(f"::warning::{name} voice failed, trying the next one: {e}")
    raise RuntimeError("Every voice engine failed")


def combine_audio(segment_files, output_path):
    """Join the segments with 0.25s of silence between each."""
    inputs, chains = [], []
    for i, path in enumerate(segment_files):
        inputs += ["-i", path]
        pad = ",apad=pad_dur=0.25" if i < len(segment_files) - 1 else ""
        chains.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=mono{pad}[a{i}]")
    joined = "".join(f"[a{i}]" for i in range(len(segment_files)))
    graph = ";".join(chains) + f";{joined}concat=n={len(segment_files)}:v=0:a=1[out]"
    subprocess.run(["ffmpeg", "-y", *inputs, "-filter_complex", graph, "-map", "[out]",
                    "-codec:a", "libmp3lame", "-qscale:a", "2", output_path],
                   capture_output=True, check=True)


if __name__ == "__main__":
    with open("output/video_data.json", "r") as f:
        data = json.load(f)
    vo = data["voiceover"]
    folder = "output/audio/segments"
    os.makedirs(folder, exist_ok=True)

    # Step 4 treats these as optional, so do not leave old ones behind
    cover = "output/audio/cover_strum.mp3"
    for stale in [f"{folder}/demo.mp3", f"{folder}/variation.mp3", cover]:
        if os.path.exists(stale):
            os.remove(stale)

    print(f"=== Generating audio for: {data['topic']} ===")
    spoken = [n for n in SEGMENTS if n in vo]
    texts = [speakable(vo[n]) for n in spoken]
    for name, text in zip(spoken, texts):
        print(f"[{name}] {text}")
    engine = generate_voice(texts, [f"{folder}/{n}.mp3" for n in spoken])
    print(f"Voice: {engine}")

    diagram, variation = build_diagram(data), build_variation(data)
    if diagram:
        write_strum(diagram, cover)
        write_demo(diagram, f"{folder}/demo.mp3")
    if variation:
        write_strum(variation, f"{folder}/variation.mp3")
    print(f"Guitar: chord/scale {'yes' if diagram else 'no'}, variation {'yes' if variation else 'no'}")

    files = [f"{folder}/{n}.mp3" for n in SEGMENTS if n in spoken or os.path.exists(f"{folder}/{n}.mp3")]
    combine_audio(files, "output/audio/final_voiceover.mp3")
    print("Combined audio: output/audio/final_voiceover.mp3")
