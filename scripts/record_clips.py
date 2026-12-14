#!/usr/bin/env python3
"""Record the narration for the 2-minute video, one clip per slide.

Shows each slide's lines from talk/video_script.md, records your voice, and saves
talk/video/clips/clip01.wav ... clip09.wav. Then run scripts/make_video.py.

    python3 scripts/record_clips.py            # all clips
    python3 scripts/record_clips.py --only 4   # redo clip 4

Needs only the standard library plus one recorder that ships with Ubuntu
(parecord, from pulseaudio-utils / pipewire-pulse; or arecord, from alsa-utils; or ffmpeg).
"""
import argparse
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "talk" / "video_script.md"
CLIPS = ROOT / "talk" / "video" / "clips"


def read_blocks():
    blocks, title = [], None
    for line in SCRIPT.read_text().splitlines():
        m = re.match(r"^## (\d+)\.\s*(.*)", line)
        if m:
            title = m.group(2)
            blocks.append([title, []])
        elif line.startswith(">") and blocks:
            blocks[-1][1].append(line.lstrip("> ").strip())
    return [(t, " ".join(lines)) for t, lines in blocks]


def recorder_cmd(path):
    if shutil.which("parecord"):
        return ["parecord", "--channels=1", "--rate=48000", "--file-format=wav", str(path)]
    if shutil.which("arecord"):
        return ["arecord", "-q", "-f", "S16_LE", "-c", "1", "-r", "48000", str(path)]
    if shutil.which("ffmpeg"):
        return ["ffmpeg", "-loglevel", "error", "-y", "-f", "pulse", "-i", "default", "-ac", "1", str(path)]
    sys.exit("No recorder found (parecord, arecord or ffmpeg). Record on your phone instead; see talk/video_script.md.")


def player_cmd(path):
    for p in (["paplay"], ["aplay", "-q"], ["ffplay", "-autoexit", "-nodisp", "-loglevel", "error"]):
        if shutil.which(p[0]):
            return p + [str(path)]
    return None


def wrap(text, width=78):
    out, line = [], ""
    for w in text.split():
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return "\n".join(out + [line])


def record(i, title, text):
    path = CLIPS / f"clip{i:02d}.wav"
    while True:
        print("\n" + "=" * 78)
        print(f"Clip {i}: slide {i}, {title}\n")
        print(wrap(text))
        print("=" * 78)
        input("Press Enter to START recording...")
        proc = subprocess.Popen(recorder_cmd(path), stdin=subprocess.DEVNULL)
        try:
            input("  Recording. Press Enter to STOP.")
        finally:
            proc.send_signal(signal.SIGINT)
            proc.wait()
        ans = input(f"Saved {path.name}. Enter = next, r = redo, p = play it back: ").strip().lower()
        while ans == "p":
            cmd = player_cmd(path)
            if cmd:
                subprocess.run(cmd)
            else:
                print("  (no audio player found)")
            ans = input("Enter = next, r = redo, p = play again: ").strip().lower()
        if ans != "r":
            return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", type=int, nargs="*", help="clip numbers to (re)record")
    args = ap.parse_args()
    blocks = read_blocks()
    CLIPS.mkdir(parents=True, exist_ok=True)
    print(f"{len(blocks)} clips. Speak at a relaxed pace; a short pause before and after is fine (it gets trimmed).")
    for i, (title, text) in enumerate(blocks, 1):
        if args.only and i not in args.only:
            continue
        record(i, title, text)
    print(f"\nDone. Clips are in {CLIPS.relative_to(ROOT)}. Tell Claude, and it builds the video.")


if __name__ == "__main__":
    main()
