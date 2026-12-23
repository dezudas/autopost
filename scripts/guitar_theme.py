"""
Shared look for thumbnails (step 3) and video cards (step 4):
colours, fonts, text fitting and the fretboard diagram.
"""

import os
import re
from PIL import ImageFont

# ── Palette (yellow is the brand colour from design.md) ─────────────────────
BG     = (23, 19, 16)       # Warm ebony, like a fretboard
CARD   = (43, 36, 30)       # Raised surface
LINE   = (92, 78, 64)       # Inactive progress / dividers
YELLOW = (255, 193, 7)      # #FFC107: titles and key facts
CREAM  = (255, 246, 224)    # Body text, diagram paper
SAND   = (205, 189, 165)    # Secondary text on dark
INK    = (33, 27, 22)       # Text and strings on cream
INK_2  = (105, 90, 74)      # Secondary text on cream
ROOT   = (200, 48, 28)      # Root note only

FONTS_DIR = "assets/fonts"

HANDLE = "@chordpedia"      # Shown on covers and throughout the video

# Closing call to action, the same in every video
OUTRO_VOICE = "Follow Chordpedia for more, and download the Chordpedia app."
OUTRO_CARD = ("Keep learning", "Follow Chordpedia for more", "Download the Chordpedia app")
OUTRO_DESCRIPTION = "Follow Chordpedia for more guitar lessons, and download the Chordpedia app."

# Running order of the audio and the cards. demo and variation are the played
# guitar, and exist only when there is a diagram to play from.
SEGMENTS = ["hook", "fact_1", "fact_2", "demo", "fact_3", "fact_4", "fact_5", "variation", "outro"]


def _font(name, size):
    p = os.path.join(FONTS_DIR, name)
    if os.path.exists(p):
        return ImageFont.truetype(p, size)
    fb = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    return ImageFont.truetype(fb, size) if os.path.exists(fb) else ImageFont.load_default()


def display_font(size):
    return _font("Montserrat-Black.ttf", size)


def body_font(size):
    return _font("Inter_18pt-Medium.ttf", size)


def label_font(size):
    return _font("Inter_18pt-Black.ttf", size)


# ── Text ─────────────────────────────────────────────────────────────────────
def clean(text):
    """The bundled fonts have no flat/sharp glyphs, so use the plain-text forms."""
    return str(text or "").replace("♭", "b").replace("♯", "#").strip()


def wrap_text(draw, text, font, max_w):
    lines, cur = [], ""
    for word in re.split(r"[ \t\n]+", text.strip()):      # keeps no-break spaces together
        t = (cur + " " + word).strip()
        if cur and draw.textlength(t, font=font) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def fit_text(draw, text, font_fn, max_w, max_h, max_lines, start, minimum=24, leading=1.15):
    """Largest size at which text fits the box. Returns (font, lines, line_height)."""
    text = clean(text).replace(" • ", "\u00a0• ")          # never start a line with a bullet
    for size in range(start, minimum - 1, -2):
        font = font_fn(size)
        lines = wrap_text(draw, text, font, max_w)
        lh = int(size * leading)
        if (len(lines) <= max_lines and lh * len(lines) <= max_h
                and all(draw.textlength(ln, font=font) <= max_w for ln in lines)):
            break
    return font, lines[:max_lines], lh


def draw_title(draw, topic, x, y, max_w, max_h, max_lines, start, center=False, upper=True):
    """Topic title: yellow, with the last line in cream when it wraps."""
    topic = re.sub(r"^(\w{1,2}) ", "\\1\u00a0", clean(topic).upper() if upper else clean(topic))     # keep "G MAJOR" together
    font, lines, lh = fit_text(draw, topic, display_font, max_w, max_h, max_lines, start, leading=1.05)
    top = y + (max_h - lh * len(lines)) // 2
    for i, ln in enumerate(lines):
        fill = CREAM if len(lines) > 1 and i == len(lines) - 1 else YELLOW
        draw.text((x + max_w // 2 if center else x, top + i * lh + lh // 2), ln,
                  font=font, fill=fill, anchor="mm" if center else "lm")


# ── Music data ───────────────────────────────────────────────────────────────
SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
OPEN_STRINGS = [4, 9, 2, 7, 11, 4]      # E A D G B E as pitch classes


def pitch(note):
    acc = note[1:]
    return (SHARPS.index(note[0]) + acc.count("#") - acc.count("b")) % 12


def parse_notes(specs):
    text = clean(specs.get("notes"))
    notes = re.findall(r"(?<![A-Za-z])[A-G](?:#{1,2}|b{1,2})?(?![A-Za-z#])", text)
    return list(dict.fromkeys(notes))


def parse_six(value):
    """'X 3 2 0 1 0' -> [None, 3, 2, 0, 1, 0]; None unless it covers six strings."""
    text = clean(value).upper()
    tokens = re.findall(r"X|\d+", text)
    if len(tokens) == 1 and len(text) == 6:
        tokens = list(text)
    if len(tokens) != 6:
        tokens = list(text) if re.fullmatch(r"[X\d]{6}", text) else tokens
    return [None if t == "X" else int(t) for t in tokens] if len(tokens) == 6 else None


def build_diagram(data):
    """
    Work out which dots to draw, or return None when a diagram would be
    meaningless (techniques, gear) or wrong (tab contradicts the notes).
    """
    topic, specs = data.get("topic", ""), data.get("specs") or {}
    notes = parse_notes(specs)
    if not notes or re.search(r"tuning|capo", topic, re.I):
        return None
    names = {pitch(n): n for n in notes}
    root = pitch(notes[0])

    if re.search(r"scale|mode|pentatonic", topic, re.I):
        if len(notes) < 5:
            return None
        dots = [(s, f, names[(o + f) % 12], (o + f) % 12 == root)
                for s, o in enumerate(OPEN_STRINGS) for f in range(0, 5) if (o + f) % 12 in names]
        return {"kind": "scale", "dots": dots, "muted": [], "first": 1, "rows": 4, "fingers": None}

    tab = parse_six(specs.get("tab"))
    if not tab or all(f is None for f in tab):
        return None
    if any(f is not None and (OPEN_STRINGS[s] + f) % 12 not in names for s, f in enumerate(tab)):
        print(f"Diagram skipped: tab {specs.get('tab')} does not match notes {specs.get('notes')}")
        return None
    fretted = [f for f in tab if f]
    first = 1 if not fretted or max(fretted) <= 4 else min(fretted)
    rows = max(4, max(fretted, default=1) - first + 1)
    if rows > 5:
        return None
    dots = [(s, f, names[(OPEN_STRINGS[s] + f) % 12], (OPEN_STRINGS[s] + f) % 12 == root)
            for s, f in enumerate(tab) if f is not None]

    # Fingers are only usable if they mark exactly the fretted strings
    fingers = parse_six(specs.get("fingers"))
    if fingers and not all((f or 0) <= 4 and bool(f) == bool(t) for f, t in zip(fingers, tab)):
        fingers = None
    return {"kind": "chord", "dots": dots, "muted": [s for s, f in enumerate(tab) if f is None],
            "first": first, "rows": rows, "fingers": fingers}


def build_variation(data):
    """Diagram for the chord taught in fact 5, or None if it is missing or the same shape."""
    var = data.get("variation")
    main = build_diagram(data)
    if not isinstance(var, dict) or not var.get("name") or not main or main["kind"] != "chord":
        return None
    diagram = build_diagram({"topic": var["name"], "specs": var})
    return None if not diagram or diagram["dots"] == main["dots"] else diagram


def draw_fretboard(draw, diagram, box, show_fingers=False):
    """Chord-chart view: low E on the left, nut at the top. box = (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    rows, first = diagram["rows"], diagram["first"]
    gap = min((x1 - x0) / 6.4, (y1 - y0) / (rows + 1.7))
    r = gap * 0.40
    fret_h = (y1 - y0 - gap * 1.7) / rows
    gx = (x0 + x1) / 2 - gap * 2.5 + (gap * 0.3 if first > 1 else 0)
    gy, bottom = y0 + gap, y0 + gap + fret_h * rows
    u = max(1, gap / 90)

    for i in range(rows + 1):
        y = gy + i * fret_h
        draw.line([(gx, y), (gx + gap * 5, y)], fill=INK_2, width=int(4 * u))
    for s in range(6):                                  # thicker bass strings
        draw.line([(gx + s * gap, gy), (gx + s * gap, bottom)], fill=INK, width=int((8 - s) * u))
        draw.text((gx + s * gap, bottom + gap * 0.40), "EADGBE"[s],
                  font=label_font(int(gap * 0.32)), fill=INK_2, anchor="mm")
    if first == 1:
        draw.rectangle([gx - 4 * u, gy - 14 * u, gx + gap * 5 + 4 * u, gy + 2 * u], fill=INK)
    else:
        draw.text((gx - gap * 0.55, gy + fret_h / 2), f"{first}fr",
                  font=label_font(int(gap * 0.32)), fill=INK, anchor="rm")

    for s in diagram["muted"]:
        cx, cy, d = gx + s * gap, gy - gap * 0.52, gap * 0.17
        draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=INK_2, width=int(7 * u))
        draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill=INK_2, width=int(7 * u))

    fingers = diagram["fingers"] if show_fingers else None
    for s, fret, name, is_root in diagram["dots"]:
        cx, colour = gx + s * gap, ROOT if is_root else INK
        if fret == 0:
            cy, rr = gy - gap * 0.52, r * 0.88
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=CREAM, outline=colour, width=int(5 * u))
            text, fill = name, colour
        else:
            cy, rr = gy + (fret - first + 0.5) * fret_h, r
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=colour)
            text, fill = (str(fingers[s]) if fingers else name), CREAM
        size = int(rr * (1.15 if len(text) == 1 else 0.9))
        draw.text((cx, cy), text, font=label_font(size), fill=fill, anchor="mm")
