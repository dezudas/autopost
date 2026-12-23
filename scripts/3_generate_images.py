"""
Step 3: Generate the cover images locally (no external image APIs)
- output/thumbnail_vertical.png  9:16 cover for Shorts / Reels / TikTok
- output/thumbnail.jpg           16:9 YouTube thumbnail / social banner
Both show the topic in large yellow type next to a real chord or scale diagram.
"""

import json
import os
from PIL import Image, ImageDraw

from guitar_theme import (
    BG, CREAM, INK, SAND, YELLOW, body_font, build_diagram, clean,
    draw_fretboard, draw_title, fit_text, label_font,
)


def load_video_data():
    with open("output/video_data.json", "r") as f:
        return json.load(f)


def notes_line(data):
    """'Dm: D • F • A', or only the notes when the chord has no separate name."""
    specs = data.get("specs") or {}
    notes = clean(specs.get("notes"))
    return f"{clean(specs['name'])}: {notes}" if notes and specs.get("name") else notes


def draw_tag(draw, x, y, text, size, center=False):
    """Yellow label with dark text. y is the vertical middle."""
    font = label_font(size)
    w, h = draw.textlength(text, font=font) + size * 1.4, size * 1.9
    x0 = x - w / 2 if center else x
    draw.rounded_rectangle([x0, y - h / 2, x0 + w, y + h / 2], radius=size * 0.4, fill=YELLOW)
    draw.text((x0 + w / 2, y), text, font=font, fill=INK, anchor="mm")


def draw_facts(draw, data, x, y, w, row_h, size, count):
    """Fallback for topics without a diagram: list what the lesson covers."""
    for i, fact in enumerate((data.get("facts") or [])[:count]):
        cy = y + i * row_h + row_h // 2
        draw.text((x, cy), str(i + 1), font=label_font(int(size * 1.3)), fill=YELLOW, anchor="lm")
        font, lines, lh = fit_text(draw, fact.get("headline", ""), body_font, w - size * 2, row_h, 2, size)
        for j, ln in enumerate(lines):
            draw.text((x + size * 2, cy + (j - (len(lines) - 1) / 2) * lh), ln,
                      font=font, fill=CREAM, anchor="lm")


def create_vertical_thumbnail(data, output_path):
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(img)
    diagram = build_diagram(data)
    notes = notes_line(data)

    draw_tag(draw, w // 2, 235, "60-SECOND GUITAR LESSON", 36, center=True)
    draw_title(draw, data.get("topic", "Guitar Lesson"), 70, 300, w - 140, 340, 2, 170, center=True)

    if diagram:
        draw.rounded_rectangle([90, 670, w - 90, 1480], radius=40, fill=CREAM)
        draw_fretboard(draw, diagram, (130, 700, w - 130, 1460))
        if notes:
            font, lines, _ = fit_text(draw, notes, label_font, w - 180, 80, 1, 64)
            draw.text((w // 2, 1555), lines[0], font=font, fill=CREAM, anchor="mm")
    else:
        draw_facts(draw, data, 110, 720, w - 220, 150, 52, 5)

    draw.text((w // 2, 1640), "@guitarwithfacts", font=body_font(36), fill=SAND, anchor="mm")
    img.save(output_path, "PNG")
    print(f"Saved vertical cover: {output_path}")


def create_horizontal_thumbnail(data, output_path):
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(img)
    diagram = build_diagram(data)
    notes = notes_line(data)

    draw_tag(draw, 60, 95, "60-SECOND LESSON", 30)
    draw_title(draw, data.get("topic", "Guitar Lesson"), 60, 150, 600, 390, 3, 150)
    if diagram and notes:
        font, lines, _ = fit_text(draw, notes, label_font, 600, 60, 1, 48)
        draw.text((60, 585), lines[0], font=font, fill=CREAM, anchor="lm")
    draw.text((60, 650), "@guitarwithfacts", font=body_font(28), fill=SAND, anchor="lm")

    if diagram:
        draw.rounded_rectangle([700, 40, w - 40, h - 40], radius=32, fill=CREAM)
        draw_fretboard(draw, diagram, (720, 55, w - 60, h - 50))
    else:
        draw_facts(draw, data, 720, 90, 500, 108, 38, 5)

    img.save(output_path, "JPEG", quality=95)
    print(f"Saved horizontal cover: {output_path}")


if __name__ == "__main__":
    os.makedirs("output", exist_ok=True)
    data = load_video_data()
    create_vertical_thumbnail(data, "output/thumbnail_vertical.png")
    create_horizontal_thumbnail(data, "output/thumbnail.jpg")
