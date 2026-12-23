"""
Hand-checked lessons from facts.txt, one fact per line:

    topic | type | fact | name; tab; fingers | source

A topic with all five types becomes a complete script. The notes, formula and
finger positions are worked out from the chord name and tab, never by AI.

Check the file after editing it:  python scripts/facts.py
"""

import os
import re
import sys

from guitar_theme import OPEN_STRINGS, SHARPS, clean, parse_six, pitch

FACTS_FILE = "facts.txt"
TYPES = ["notes", "fingering", "mistake", "song", "variation"]
BADGES = ["01 / THE NOTES", "02 / FINGERING", "03 / COMMON MISTAKE", "04 / HEAR IT", "05 / TRY NEXT"]

# degree: (letters above the root, semitones, long name, short name)
DEGREES = {
    "1": (0, 0, "Root", "root"), "2": (1, 2, "2nd", "2nd"), "b3": (2, 3, "Flat 3rd", "b3"),
    "3": (2, 4, "3rd", "3rd"), "4": (3, 5, "4th", "4th"), "b5": (4, 6, "Flat 5th", "b5"),
    "5": (4, 7, "5th", "5th"), "#5": (4, 8, "Sharp 5th", "#5"), "6": (5, 9, "6th", "6th"),
    "bb7": (6, 9, "Dim 7th", "dim 7th"), "b7": (6, 10, "Flat 7th", "b7"), "7": (6, 11, "7th", "7th"),
    "9": (1, 2, "9th", "9th"),
}
CHORDS = {
    "": "1 3 5", "m": "1 b3 5", "5": "1 5", "6": "1 3 5 6", "m6": "1 b3 5 6", "7": "1 3 5 b7",
    "maj7": "1 3 5 7", "m7": "1 b3 5 b7", "9": "1 3 5 b7 9", "m9": "1 b3 5 b7 9", "maj9": "1 3 5 7 9",
    "add9": "1 3 5 9", "sus2": "1 2 5", "sus4": "1 4 5", "7sus4": "1 4 5 b7", "dim": "1 b3 b5",
    "dim7": "1 b3 b5 bb7", "m7b5": "1 b3 b5 b7", "aug": "1 3 #5",
}
FINGERS = {1: "Index", 2: "Middle", 3: "Ring", 4: "Pinky"}
STRINGS = ["low E", "A", "D", "G", "B", "high E"]


def join_items(items):
    """Bullet list that only wraps between items, never inside 'high E fret 1'."""
    return " • ".join(i.replace(" ", "\u00a0") for i in items)


def spell(root, letters, semitones):
    """Correctly spelled note, or the everyday name when that needs Cb, Bbb, E# and so on."""
    letter = "CDEFGAB"[("CDEFGAB".index(root[0]) + letters) % 7]
    target = (pitch(root) + semitones) % 12
    offset = (target - SHARPS.index(letter) + 6) % 12 - 6
    name = letter + ("#" * offset if offset > 0 else "b" * -offset)
    if abs(offset) > 1 or name in ("Cb", "Fb", "E#", "B#"):
        plain = SHARPS[target]
        return plain if len(plain) == 1 or "b" not in root else spell("C", *{
            1: (1, 1), 3: (2, 3), 6: (4, 6), 8: (5, 8), 10: (6, 10)}[target])
    return name


def chord_tones(name):
    """'Dm' -> [('D', '1'), ('F', 'b3'), ('A', '5')]"""
    m = re.fullmatch(r"([A-G][#b]?)(.*)", clean(name))
    if not m or m.group(2) not in CHORDS:
        raise ValueError(f"unknown chord name '{name}'")
    return [(spell(m.group(1), *DEGREES[d][:2]), d) for d in CHORDS[m.group(2)].split()]


def parse_shape(text):
    """Turn 'Dm; X X 0 2 3 1; X X 0 2 3 1' into diagram specs, or explain what is wrong."""
    parts = [p.strip() for p in text.split(";")]
    if len(parts) != 3:
        raise ValueError("shape must be 'name; tab; fingers'")
    name, tab, fingers = parts
    tones = chord_tones(name)
    frets, hand = parse_six(tab), parse_six(fingers)
    if not frets or not hand:
        raise ValueError("tab and fingers each need six values")

    wanted = {pitch(n): d for n, d in tones}
    played = [(o + f) % 12 for o, f in zip(OPEN_STRINGS, frets) if f is not None]
    wrong = sorted({SHARPS[p] for p in played if p not in wanted})
    missing = [n for n, d in tones if pitch(n) not in played and d != "5"]
    if wrong:
        raise ValueError(f"{name} tab contains {', '.join(wrong)}, which is not in the chord")
    if missing:
        raise ValueError(f"{name} tab is missing {', '.join(missing)}")
    if played[0] != pitch(tones[0][0]):
        raise ValueError(f"lowest note of the {name} tab is not the root")
    if any((f is None) != (h is None) or bool(f) != bool(h) or (h or 0) > 4 for f, h in zip(frets, hand)):
        raise ValueError(f"{name} fingers do not match the fretted strings")
    for finger in set(filter(None, hand)):
        if len({f for f, h in zip(frets, hand) if h == finger}) > 1:
            raise ValueError(f"{name} puts finger {finger} on two frets at once")
    return {
        "name": name, "tab": tab, "fingers": fingers,
        "notes": " • ".join(n for n, _ in tones),
        "formula": " • ".join(DEGREES[d][2] for _, d in tones),
        "intervals": join_items(f"{n} ({DEGREES[d][3]})" for n, d in tones),
    }


def finger_text(specs):
    """'Index: G fret 2 • Ring: B fret 3'"""
    frets, hand = parse_six(specs["tab"]), parse_six(specs["fingers"])
    out = []
    for finger, label in FINGERS.items():
        strings = [s for s in range(6) if hand[s] == finger]
        if strings:
            where = f"bar fret {frets[strings[0]]}" if len(strings) > 1 else f"{STRINGS[strings[0]]} fret {frets[strings[0]]}"
            out.append(f"{label}: {where}")
    return join_items(out)


def load_facts(topics=None):
    """Returns ({topic: {type: {text, shape, source}}}, [problems])."""
    lessons, problems, broken = {}, [], set()
    if not os.path.exists(FACTS_FILE):
        return {}, []
    with open(FACTS_FILE, encoding="utf-8-sig") as f:
        for number, line in enumerate(f, 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|")]
            topic = parts[0]
            try:
                if len(parts) != 5:
                    raise ValueError(f"needs 5 parts separated by |, found {len(parts)}")
                kind, text, shape, source = parts[1].lower(), parts[2], parts[3], parts[4]
                if topics is not None and topic not in topics:
                    raise ValueError(f"topic '{topic}' is not in list.txt")
                if kind not in TYPES:
                    raise ValueError(f"unknown type '{kind}'")
                if kind in lessons.get(topic, {}):
                    raise ValueError(f"second '{kind}' for {topic}")
                if not 5 <= len(text.split()) <= 25:
                    raise ValueError(f"fact is {len(text.split())} words, aim for 10 to 20")
                if kind == "song" and not source:
                    raise ValueError("song needs a source")
                specs = parse_shape(shape) if kind in ("fingering", "variation") else None
                lessons.setdefault(topic, {})[kind] = {"text": text, "shape": specs, "source": source}
            except ValueError as e:
                problems.append(f"line {number}: {e}")
                broken.add(topic)
    for topic, facts in lessons.items():
        missing = [t for t in TYPES if t not in facts]
        if missing:
            broken.add(topic)
            problems.append(f"{topic}: no usable {', '.join(missing)}")
    return {t: f for t, f in lessons.items() if t not in broken}, problems


def copy_prompt(topic, facts):
    """Ask Gemini only for wording around the facts, not for guitar knowledge."""
    listed = "\n".join(f"- {t}: {facts[t]['text']}" for t in TYPES)
    return f"""You write short on-screen text for a YouTube Shorts guitar lesson about: {topic}
The example chord is {facts['fingering']['shape']['name']}. These facts are checked and final:
{listed}

Use ONLY what these facts say. Do not add notes, frets, fingers, songs, artists, dates or claims.
Return ONLY raw valid JSON:
{{
  "title": "video title that makes a guitar player curious, max 60 characters, no hashtags",
  "hook": "spoken opening line, max 14 words, built on the mistake or the song, not 'here is everything you need'",
  "headlines": ["max 5 words for each of the 5 facts, in the order above"],
  "mistake_card": "the mistake and its fix, max 60 characters",
  "song_card": "song title and artist only"
}}"""


def build_lesson(topic, facts, copy=None):
    """Complete video_data for a topic. copy is Gemini's wording; anything unusable gets a plain default."""
    copy = copy if isinstance(copy, dict) else {}
    main, var = facts["fingering"]["shape"], facts["variation"]["shape"]
    name = main["name"]

    def worded(value, limit, default):
        return value.strip() if isinstance(value, str) and 0 < len(value.strip()) <= limit else default

    given = copy.get("headlines")
    given = given if isinstance(given, list) and len(given) == 5 else [None] * 5
    headlines = [worded(g, 40, d) for g, d in zip(given, [
        f"What is inside {name}", "Where your fingers go", "Avoid this mistake", "Hear it in a song", f"Now try {var['name']}"])]
    boxes = [
        main["intervals"], finger_text(main),
        worded(copy.get("mistake_card"), 80, facts["mistake"]["text"]),
        worded(copy.get("song_card"), 80, facts["song"]["text"]),
        finger_text(var),
    ]
    title = worded(copy.get("title"), 80, f"{topic}: 5 Facts in 60 Seconds").replace("#Shorts", "").strip()
    texts = [facts[t]["text"] for t in TYPES]
    return {
        "topic": topic,
        "title": f"{title} #Shorts",
        "description": f"{topic} in about a minute. Example shape: {name} ({main['tab']}).\n\n"
                       + "\n".join(f"{i}. {t}" for i, t in enumerate(texts, 1)),
        "tags": [topic, "guitar lesson", "guitar chords", "learn guitar", "guitar tips", "guitar with facts", "shorts"],
        "specs": {**main, "difficulty": ""},
        "variation": var,
        "facts": [{"badge": b, "headline": h, "box_title": "", "box_content": x}
                  for b, h, x in zip(BADGES, headlines, boxes)],
        "voiceover": {
            "hook": worded(copy.get("hook"), 120, f"Here is how to play {name}, and the mistake to avoid."),
            **{f"fact_{i}": t for i, t in enumerate(texts, 1)},
            "outro": "Save this Short for your guitar practice, and subscribe to Guitar with Facts for more tips!",
        },
    }


if __name__ == "__main__":
    with open("list.txt", encoding="utf-8") as f:
        ready, issues = load_facts({line.strip() for line in f if line.strip()})
    for topic, facts in ready.items():
        print(f"ok  {topic}: {facts['fingering']['shape']['name']} -> {facts['variation']['shape']['name']}")
    for issue in issues:
        print(f"FIX {issue}")
    print(f"\n{len(ready)} lessons ready, {len(issues)} problems")
    sys.exit(1 if issues else 0)
