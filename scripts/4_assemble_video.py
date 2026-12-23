"""
Step 4: Shorts Video Assembler
- Chord/scale diagram stays on screen while the facts change beneath it
- Fact cards slide up and fade in
- Large captions placed above the Shorts UI
- Gentle low-volume background sound beneath the voiceover
"""

import json
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

from guitar_theme import (
    BG, CARD, CREAM, FONTS_DIR, INK, INK_2, LINE, ROOT, SAND, YELLOW, body_font,
    build_diagram, clean, display_font, draw_fretboard, draw_title, fit_text, label_font,
)


W, H = 1080, 1920
FPS = 24

THUMB_DURATION = 1.5    # Cover shown before the voiceover starts
CARD_W = 960

def load_video_data():
    with open("output/video_data.json", "r") as f:
        return json.load(f)


def get_duration(path):
    r = subprocess.run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except Exception:
        return 4.0


def to_ass_time(s):
    cs = int(round(max(0.0, s) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


# ── Gentle Low-Volume Background Sound ───────────────────────────────────────
def get_background_music(duration):
    """
    Generate warm, gentle acoustic ambient background music using FFmpeg synthesis.
    Soft harmonic intervals, bandpass-filtered to leave speech clear.
    """
    out = "output/audio/background_trimmed.mp3"
    os.makedirs("output/audio", exist_ok=True)

    fade_start = max(0, duration - 3)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "sine=frequency=220.00:sample_rate=44100",  # A3 (root)
        "-f", "lavfi", "-i", "sine=frequency=261.63:sample_rate=44100",  # C4 (minor 3rd)
        "-f", "lavfi", "-i", "sine=frequency=329.63:sample_rate=44100",  # E4 (5th)
        "-f", "lavfi", "-i", "sine=frequency=110.00:sample_rate=44100",  # A2 (sub bass)
        "-filter_complex",
        "[0][1][2][3]amix=inputs=4:duration=longest[mix];"
        "[mix]tremolo=f=0.4:d=0.25,"              # slow warm tremolo
        "volume=0.05,"                            # gentle low volume
        "highpass=f=180,"                         # avoid low boom
        "lowpass=f=2500,"                         # warm soft tone (leaves voice clear)
        f"afade=t=in:d=2,afade=t=out:st={fade_start}:d=3[out]",
        "-map", "[out]",
        "-t", str(duration + 1),
        "-codec:a", "libmp3lame",
        out
    ]
    subprocess.run(cmd, capture_output=True, timeout=60)
    print(f"Background ambient audio ready: {out}")
    return out


# ── Visual Canvas & Card Drawing ─────────────────────────────────────────────
def create_base_background(data, diagram, output_path, show_fingers=False):
    """Topic title plus the diagram panel. Both stay up for the whole lesson."""
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    specs = data.get("specs") or {}

    draw.text((W // 2, 150), "@guitarwithfacts", font=body_font(32), fill=SAND, anchor="mm")
    draw_title(draw, data.get("topic", "Guitar Lesson"), 60, 185, W - 120, 160, 2, 104, center=True)

    if diagram:
        draw.rounded_rectangle([60, 370, W - 60, 990], radius=36, fill=CREAM)
        draw_fretboard(draw, diagram, (75, 385, 655, 980), show_fingers)

        fingers_on = show_fingers and diagram["fingers"]
        rows = [("NOTES", specs.get("notes")), ("FORMULA", specs.get("formula")), ("TAB", specs.get("tab"))]
        if fingers_on:
            rows = [("FINGERS", "1 index  2 middle  3 ring  4 pinky"), ("TAB", specs.get("tab"))]
        y = 425
        for label, value in rows:
            if not clean(value):
                continue
            draw.text((690, y), label, font=label_font(26), fill=INK_2, anchor="lm")
            # Break only between items, so "Flat 3rd" stays on one line
            value = " • ".join(v.strip().replace(" ", "\u00a0") for v in clean(value).split("•")) if "•" in clean(value) else value
            font, lines, lh = fit_text(draw, value, label_font, 300, 132, 4 if fingers_on else 3, 42)
            for i, ln in enumerate(lines):
                draw.text((690, y + 45 + i * lh), ln, font=font, fill=INK, anchor="lm")
            y += 180
        draw.ellipse([690, 937, 714, 961], fill=ROOT)
        draw.text((728, 949), "Root note", font=body_font(28), fill=INK, anchor="lm")

    img.save(output_path, "PNG")


def new_card(height):
    img = Image.new("RGBA", (CARD_W, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, CARD_W - 1, height - 1], radius=36, fill=CARD)
    return img, draw


def draw_card_text(draw, height, label, headline, body):
    """Label on top; headline and body scaled to the card and centred below it."""
    k = min(height / 360, 1.6)
    draw.text((48, 55), clean(label).upper(), font=label_font(30), fill=YELLOW, anchor="lm")
    top, room, gap = 85, height - 85 - 30, int(16 * k)
    head_room = room * 0.5 if body else room
    blocks = [(CREAM, fit_text(draw, headline, display_font, CARD_W - 96, head_room, 2 if body else 4, int(62 * k)))]
    if body:
        used = blocks[0][1][2] * len(blocks[0][1][1])
        blocks.append((YELLOW, fit_text(draw, body, body_font, CARD_W - 96, room - used - gap, 5, int(52 * k))))
    total = sum(lh * len(lines) for _, (_, lines, lh) in blocks) + gap * (len(blocks) - 1)
    y = top + (room - total) / 2
    for fill, (font, lines, lh) in blocks:
        for ln in lines:
            draw.text((48, y + lh / 2), ln, font=font, fill=fill, anchor="lm")
            y += lh
        y += gap


def create_fact_overlay(fact_idx, fact_data, total_facts, height, output_path):
    img, draw = new_card(height)
    draw_card_text(draw, height, fact_data.get("badge") or f"FACT {fact_idx}",
                   fact_data.get("headline", ""), fact_data.get("box_content", ""))
    for i in range(total_facts):                # progress, top right
        x = CARD_W - 48 - (total_facts - i) * 44
        draw.rounded_rectangle([x, 51, x + 34, 59], radius=4, fill=YELLOW if i < fact_idx else LINE)
    img.save(output_path, "PNG")


def create_text_overlay(label, headline, body, height, output_path):
    """Hook and outro cards."""
    img, draw = new_card(height)
    draw_card_text(draw, height, label, headline, body)
    img.save(output_path, "PNG")


# ── Simple Text Animation: Smooth Entry Slide-Up & Fade-In ───────────────────
def create_animated_fact_clip(bg_path, overlay_path, duration, output_path, target_y=1025):
    """Card slides up 80px and fades in, then holds still for reading."""
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-t", str(duration), "-i", bg_path,
        "-loop", "1", "-t", str(duration), "-i", overlay_path,
        "-filter_complex",
        "[1:v]format=rgba,fade=t=in:st=0:d=0.3:alpha=1[card];"
        f"[0:v][card]overlay=x='(W-w)/2':y='if(lt(t,0.45),{target_y}+80*(1-sin(t/0.45*PI/2)),{target_y})'[v]",
        "-map", "[v]",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-an",
        output_path
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        print(f"Animation failed, falling back to static overlay: {res.stderr[-200:]}")
        # Fallback static overlay
        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-t", str(duration), "-i", bg_path,
            "-loop", "1", "-t", str(duration), "-i", overlay_path,
            "-filter_complex", f"[0:v][1:v]overlay=x='(W-w)/2':y={target_y}[v]",
            "-map", "[v]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-an",
            output_path
        ], capture_output=True, timeout=60)


def create_static_intro_clip(image_path, duration, output_path):
    """Static 1.5s clip for thumbnail so YouTube captures a sharp cover."""
    subprocess.run([
        "ffmpeg", "-y",
        "-loop", "1", "-t", str(duration),
        "-i", image_path,
        "-vf", f"scale={W}:{H},setsar=1,fps={FPS}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-an",
        output_path
    ], capture_output=True, timeout=60)


# ── Subtitles ─────────────────────────────────────────────────────────────────
def create_subtitles(data, thumbnail_offset=THUMB_DURATION):
    vo = data["voiceover"]
    seg_names = ["hook", "fact_1", "fact_2", "fact_3", "fact_4", "fact_5", "outro"]
    seg_texts = [
        vo["hook"],
        vo["fact_1"],
        vo["fact_2"],
        vo["fact_3"],
        vo["fact_4"],
        vo["fact_5"],
        "",  # No subtitles on outro card — outro has its own big stylish CTA
    ]

    SILENCE = 0.25
    WPL = 4
    events = []
    cursor = thumbnail_offset

    for i, name in enumerate(seg_names):
        p = f"output/audio/segments/{name}.mp3"
        dur = get_duration(p) if os.path.exists(p) else 4.0
        text = seg_texts[i]

        if text.strip():
            words = text.split()
            chunk_cnt = math.ceil(len(words) / WPL)
            chunk_dur = (dur - 0.1) / max(1, chunk_cnt)
            for c in range(chunk_cnt):
                cwords = words[c * WPL: (c + 1) * WPL]
                cstart = cursor + c * chunk_dur
                cend = cursor + (c + 1) * chunk_dur
                text_out = clean(" ".join(cwords)).replace("{", "(").replace("}", ")")
                events.append(f"Dialogue: 0,{to_ass_time(cstart)},{to_ass_time(cend)},Cap,,0,0,0,,{text_out}")
        cursor += dur + SILENCE

    os.makedirs("output", exist_ok=True)
    out_path = "output/subtitles.ass"
    # ASS rather than SRT: PlayRes makes sizes and margins real pixels. With SRT,
    # FFmpeg assumes a 288px-high canvas and pushes captions off the frame.
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, "
        "Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
        # Colours are &HAABBGGRR: white text, dark outline. MarginV clears the Shorts UI.
        "Style: Cap,Montserrat Black,88,&H00FFFFFF,&H00101317,&H00000000,0,1,5,0,2,110,110,330\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")
    print(f"Subtitles generated: {len(events)} chunks")
    return out_path, cursor


# ── Assembly Pipeline ────────────────────────────────────────────────────────
def assemble_video(data, subs_path, music_path):
    out = "output/final_video.mp4"
    facts_list = data.get("facts", [])
    vo = data["voiceover"]

    # Segment durations
    seg_names = ["hook", "fact_1", "fact_2", "fact_3", "fact_4", "fact_5", "outro"]
    seg_durs = [get_duration(f"output/audio/segments/{n}.mp3") for n in seg_names]

    os.makedirs("output/cards", exist_ok=True)
    os.makedirs("output/clips", exist_ok=True)

    # 1. Backgrounds: note names, plus a finger-number version for the fingering fact
    diagram = build_diagram(data)
    print("Diagram: " + ("yes" if diagram else "none for this topic"))
    base_bg_path = "output/cards/base_bg.png"
    create_base_background(data, diagram, base_bg_path)
    fingers_bg_path = "output/cards/fingers_bg.png"
    create_base_background(data, diagram, fingers_bg_path, show_fingers=True)

    # 2. Cards. Without a diagram the card takes over the space it leaves.
    card_h, card_y = (360, 1025) if diagram else (820, 440)
    hook_overlay = "output/cards/hook_overlay.png"
    create_text_overlay("Today's lesson", vo["hook"], "", card_h, hook_overlay)

    fact_overlays = []
    for i in range(5):
        fact_data = facts_list[i] if i < len(facts_list) else {"headline": vo[f"fact_{i+1}"]}
        ov_path = f"output/cards/fact_{i+1}_overlay.png"
        create_fact_overlay(i + 1, fact_data, 5, card_h, ov_path)
        fact_overlays.append(ov_path)

    outro_overlay = "output/cards/outro_overlay.png"
    create_text_overlay("Practice this daily", "Save this for your next practice",
                        "Subscribe for a new guitar lesson", card_h, outro_overlay)

    # 3. Build Clip Queue
    SILENCE_GAP = 0.25
    OUTRO_PAD = 2.0

    clips_plan = []  # (type, bg, overlay, duration, output_clip_path)

    # Thumbnail intro
    if os.path.exists("output/thumbnail_vertical.png"):
        clips_plan.append(("static", "output/thumbnail_vertical.png", None, THUMB_DURATION, "output/clips/clip_0.mp4"))

    # Hook
    clips_plan.append(("anim", base_bg_path, hook_overlay, seg_durs[0] + SILENCE_GAP, "output/clips/clip_1.mp4"))

    # Facts 1 to 5
    for i in range(5):
        clips_plan.append(("anim", fingers_bg_path if i == 1 else base_bg_path, fact_overlays[i], seg_durs[i+1] + SILENCE_GAP, f"output/clips/clip_{i+2}.mp4"))

    # Outro
    clips_plan.append(("anim", base_bg_path, outro_overlay, seg_durs[6] + OUTRO_PAD, "output/clips/clip_7.mp4"))

    print(f"\n=== Pass 1: Rendering Animated Clips ({len(clips_plan)} segments) ===")

    def render_clip(item):
        ctype, bg, overlay, dur, clip_out = item
        if ctype == "static":
            create_static_intro_clip(bg, dur, clip_out)
        else:
            create_animated_fact_clip(bg, overlay, dur, clip_out, card_y)
        return clip_out if os.path.exists(clip_out) else None

    with ThreadPoolExecutor(max_workers=min(4, len(clips_plan))) as executor:
        results = list(executor.map(render_clip, clips_plan))

    clip_paths = [c for c in results if c]
    if not clip_paths:
        raise RuntimeError("Failed to create video clips")

    # 4. Concatenate All Clips
    print("\n=== Pass 2: Concat + Low-Volume Background Music + Subtitles ===")
    concat_file = "output/clips/concat.txt"
    with open(concat_file, "w") as f:
        for c in clip_paths:
            f.write(f"file '{os.path.abspath(c)}'\n")

    concat_video = "output/clips/concat_video.mp4"
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", concat_file,
        "-c", "copy",
        concat_video
    ], capture_output=True, timeout=120)

    # 5. Final Pass: Merge Subtitles + Audio Mix with Low-Volume Sound
    subs_esc = subs_path.replace("\\", "/").replace(":", "\\:")
    fonts_dir = os.path.abspath(FONTS_DIR).replace("\\", "/").replace(":", "\\:")

    # Hold the voice until the cover has been shown, so it lines up with the cards
    delay = int(THUMB_DURATION * 1000) if os.path.exists("output/thumbnail_vertical.png") else 0
    audio_filter = (
        f"adelay={delay}:all=1,"        # must come before loudnorm, or timestamps break
        "highpass=f=80,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", concat_video,
        "-i", "output/audio/final_voiceover.mp3",
        "-i", music_path,
        "-filter_complex",
        f"[0:v]subtitles='{subs_esc}':fontsdir='{fonts_dir}'[vout];"
        f"[1:a]{audio_filter}[clean_voice];"
        # Mix voice with subtle background sound at 6% volume (weights: 1.0 vs 0.06)
        f"[clean_voice][2:a]amix=inputs=2:weights='1.0 0.06':duration=longest:dropout_transition=2[aout]",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "44100",
        "-r", str(FPS),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-shortest",
        out
    ]

    print("Running final encode...")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if res.returncode == 0:
        size = os.path.getsize(out) / 1024 / 1024
        dur = get_duration(out)
        print(f"\nSUCCESS! Modern Shorts Video ready: {out} ({size:.1f}MB, {dur:.1f}s)")
    else:
        print("FFmpeg assembly error:")
        print(res.stderr[-2000:])
        raise RuntimeError("Final assembly failed")


if __name__ == "__main__":
    data = load_video_data()
    print(f"=== Assembling Modern Short: {data['topic']} ===")
    subs_path, _ = create_subtitles(data)
    vo_dur = get_duration("output/audio/final_voiceover.mp3")
    total_dur = vo_dur + THUMB_DURATION + 4.0
    music_path = get_background_music(total_dur)
    assemble_video(data, subs_path, music_path)
    print("\nAssembly complete!")
