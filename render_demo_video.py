#!/usr/bin/env python3
"""Render bountygate-demo.mp4: captioned replay of the captured
26 Dec 2026 Sentry-ingested --compare run. No model calls are made;
every number shown is from demo-run-sentry-20261226.json."""
import subprocess
import tempfile
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
BG = (13, 17, 23)
PANEL = (22, 27, 34)
FG = (230, 237, 243)
GREEN = (63, 185, 80)
RED = (248, 81, 73)
AMBER = (210, 153, 34)
BLUE = (88, 166, 255)
MUTED = (139, 148, 158)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

TERM = [
    ("$ python -m bountygate.demo --compare", BLUE),
    ("Sentry tracing: ON (DSN set)", GREEN),
    ("sentry-challenge             verdict=GO     risk=15  attempts=1  tokens=367    wall=1.5s", FG),
    ("ai-training-blocked          verdict=NO-GO  risk=80  attempts=1  tokens=350    wall=1.38s", FG),
    ("exchange-story-long-rules    verdict=GO     risk=10  attempts=1  tokens=1431   wall=1.13s", FG),
    ("BUGgy v1 same input          verdict=GO     risk=10  attempts=8  tokens=52894  wall=14.6s", RED),
    ("Token reduction: 52894 -> 1431 (97.3% fewer)", AMBER),
]

TREE = [
    ("invoke_agent BountyGate                 gen_ai.invoke_agent", BLUE),
    ("  execute_tool check_eligibility        gen_ai.execute_tool", FG),
    ("  execute_tool parse_prize              gen_ai.execute_tool", FG),
    ("  execute_tool parse_deadline           gen_ai.execute_tool", FG),
    ("  execute_tool risk_score               gen_ai.execute_tool", FG),
    ("  chat models/gemini-3.5-flash-lite     gen_ai.chat", GREEN),
    ("    gen_ai.usage.input_tokens / output_tokens (API metadata)", MUTED),
]


def frame(lines, caption, title=None, big=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([80, 60, W - 80, H - 190], radius=18, fill=PANEL,
                        outline=(48, 54, 61), width=2)
    for i, c in enumerate([(248, 81, 73), (210, 153, 34), (63, 185, 80)]):
        d.ellipse([120 + i * 44, 92, 148 + i * 44, 120], fill=c)
    d.text((300, 88), "bountygate — terminal", font=ImageFont.truetype(MONO, 30),
           fill=MUTED)
    y = 170
    if title:
        d.text((140, y), title, font=ImageFont.truetype(SANS_B, 84), fill=FG)
        y += 130
    if big:
        d.text((140, y), big, font=ImageFont.truetype(SANS_B, 64), fill=AMBER)
        y += 110
    mono = ImageFont.truetype(MONO, 27)
    for text, color in lines:
        d.text((140, y), text, font=mono, fill=color)
        y += 54
    # caption bar
    d.rectangle([0, H - 150, W, H], fill=(1, 4, 9))
    cap_font = ImageFont.truetype(SANS, 40)
    words, rows, cur = caption.split(), [], ""
    for w_ in words:
        if d.textlength(cur + " " + w_, font=cap_font) > W - 240:
            rows.append(cur); cur = w_
        else:
            cur = (cur + " " + w_).strip()
    rows.append(cur)
    cy = H - 138
    for row in rows[:2]:
        tw = d.textlength(row, font=cap_font)
        d.text(((W - tw) / 2, cy), row, font=cap_font, fill=FG)
        cy += 52
    return img


SEGMENTS = [
    (7, [], "BountyGate: a competition-triage agent for a phone-only Indonesian bounty hunter, traced with Sentry.",
     "BountyGate", "Sentry Agent Tracing demo"),
    (8, TERM[:2], "One command runs three sample competitions. Sentry tracing is on; the DSN comes only from the environment.", None, None),
    (9, TERM[:3], "Sample one, a dev challenge: GO, risk 15, one model attempt, 367 tokens.", None, None),
    (9, TERM[:4], "Sample two, an AI-training role needing desktop screen-share: NO-GO, risk 80. The tools block it before the model speaks.", None, None),
    (9, TERM[:5], "Sample three, an exchange story contest with long rules: GO, risk 10, 1,431 tokens.", None, None),
    (11, TERM[:6], "Same long-rules input in buggy v1 mode: 8 attempts, 52,894 tokens. The parser rejected every free-text answer and resent the whole page.", None, None),
    (9, TERM, "The fix: salient-section excerpt, structured JSON ask, two-attempt cap. 97.3 percent fewer tokens.", None, None),
    (10, TREE, "Every run is one Sentry trace: four tool spans and one chat span carrying real token usage from the API metadata.", None, None),
    (8, [], "Traces for this exact run are in Sentry. BountyGate: gates first, model explains, traces prove it.",
     "97.3% fewer tokens", "52,894 -> 1,431 on the same input"),
]


def main():
    tmp = tempfile.mkdtemp(prefix="bountygate-frames-")
    listing = []
    for i, (dur, lines, caption, title, big) in enumerate(SEGMENTS):
        path = os.path.join(tmp, f"frame{i:02d}.png")
        frame(lines, caption, title, big).save(path)
        listing.append(f"file '{path}'\nduration {dur}")
    listing.append(f"file '{os.path.join(tmp, 'frame%02d.png' % (len(SEGMENTS)-1))}'")
    listfile = os.path.join(tmp, "list.txt")
    open(listfile, "w").write("\n".join(listing) + "\n")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "bountygate-demo.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
         "-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-preset",
         "medium", "-crf", "20", "-movflags", "+faststart", out],
        check=True, capture_output=True, text=True)
    print("wrote", out, "segments", len(SEGMENTS),
          "duration", sum(s[0] for s in SEGMENTS), "s")


if __name__ == "__main__":
    main()
