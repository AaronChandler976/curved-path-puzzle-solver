#!/usr/bin/env python3
"""Build the narrated slide video (3-minute makeup talk) from the deck and one voice clip per slide.

    python3 scripts/make_video.py                 # talk/video/clips/clip01.* ... -> talk/video/Aaron_Chandler_T02_makeup.mp4
    python3 scripts/make_video.py --clips DIR --out FILE --max-seconds 179
    python3 scripts/make_video.py --single talk/video/narration.m4a   # one take, ~2 s pause between slides
    python3 scripts/make_video.py --single FILE --cuts 14.2,29.8,...  # override the slide cut times (s)

Steps:
 1. Build talk/main_3min.pdf (tectonic, else pdflatex) unless it is newer than its sources (skip with --pdf).
 2. Render each page to a 1920x1080 PNG (pdftoppm).
 2b. With --single, split one continuous recording into per-slide clips at its N-1 longest pauses
    (ffmpeg silencedetect), unless --cuts gives the cut times; the chosen pauses are printed.
 3. Clean each clip: trim leading/trailing silence, high-pass at 80 Hz, loudness-normalise to -16 LUFS, 48 kHz.
    Clips may be any format ffmpeg reads (wav, m4a, mp3, ogg, webm, ...), named clip1.* or clip01.*.
 4. Each slide lasts as long as its clip plus a short lead-in and tail. If the total runs over --max-seconds,
    the speech is sped up evenly (at most 8%); beyond that the script stops and says which clips to shorten.
 5. Encode 1080p30 H.264 + AAC with short white fades between slides, then join without re-encoding.
Needs ffmpeg/ffprobe and pdftoppm (poppler-utils) on PATH.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TALK = ROOT / "talk"
LEAD, TAIL, FADE = 0.35, 0.55, 0.20  # seconds of quiet before/after speech on each slide; fade length
MAX_TEMPO = 1.08


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"command failed: {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r.stdout


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def build_pdf(pdf):
    srcs = [TALK / "main_3min.tex", *(TALK / "figures" / "cad").glob("*.png")]
    if pdf.exists() and pdf.stat().st_mtime > max(s.stat().st_mtime for s in srcs):
        return
    if shutil.which("tectonic"):
        run(["tectonic", "-X", "compile", "main_3min.tex"], cwd=TALK)
    elif shutil.which("pdflatex"):
        for _ in range(2):
            run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main_3min.tex"], cwd=TALK)
        for ext in ("aux", "log", "nav", "out", "snm", "toc"):
            (TALK / f"main_3min.{ext}").unlink(missing_ok=True)
    else:
        sys.exit("Neither tectonic nor pdflatex found; pass --pdf with a built PDF")


def find_clips(clip_dir, n):
    clips = {}
    for p in clip_dir.iterdir():
        m = re.fullmatch(r"clip0*(\d+)\.[A-Za-z0-9]+", p.name)
        if m and p.is_file():
            clips.setdefault(int(m.group(1)), p)
    missing = [i for i in range(1, n + 1) if i not in clips]
    if missing:
        sys.exit(f"missing clips for slides {missing} in {clip_dir} (expected clip01.* ... clip{n:02d}.*)")
    extra = sorted(set(clips) - set(range(1, n + 1)))
    if extra:
        print(f"note: ignoring clips {extra}; the deck has {n} slides")
    return [clips[i] for i in range(1, n + 1)]


def split_single(src, n, out_dir, cuts=None):
    """Cut one recording into n clips at its n-1 longest internal pauses (or at the given cut times)."""
    total = duration(src)
    if cuts is None:
        r = subprocess.run(["ffmpeg", "-v", "info", "-nostats", "-i", str(src), "-af",
                            "highpass=f=80,dynaudnorm,silencedetect=noise=-38dB:d=0.6", "-f", "null", "-"],
                           capture_output=True, text=True)
        starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
        gaps = [(a, b) for a, b in zip(starts, ends) if a > 0.5 and b < total - 0.5]
        if len(gaps) < n - 1:
            sys.exit(f"found only {len(gaps)} pauses in {src.name}, need {n - 1}; pass --cuts t1,t2,... (seconds)")
        ranked = sorted(gaps, key=lambda g: -(g[1] - g[0]))
        chosen = sorted(ranked[:n - 1])
        print("pauses used as slide cuts (start-end s): " + ", ".join(f"{a:.1f}-{b:.1f}" for a, b in chosen))
        if len(ranked) >= n:
            nxt = ranked[n - 1]
            print(f"shortest pause used {min(b - a for a, b in chosen):.2f} s; longest pause NOT used "
                  f"{nxt[1] - nxt[0]:.2f} s at {nxt[0]:.1f} s")
        cuts = [(a + b) / 2 for a, b in chosen]
    if len(cuts) != n - 1:
        sys.exit(f"need {n - 1} cut times, got {len(cuts)}")
    out_dir.mkdir(parents=True, exist_ok=True)
    edges = [0.0, *cuts, total]
    for i in range(n):
        run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ss", f"{edges[i]:.3f}", "-to", f"{edges[i + 1]:.3f}",
             "-ac", "1", "-ar", "48000", str(out_dir / f"clip{i + 1:02d}.wav")])
    return out_dir


def clean_clip(src, dst, max_pause=None):
    trim = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08"
    af = f"{trim},areverse,{trim},areverse"
    if max_pause:  # shorten long pauses inside a clip to max_pause seconds (speech itself is untouched)
        af += (f",silenceremove=stop_periods=-1:stop_duration={max_pause}:stop_threshold=-45dB:"
               f"stop_silence={max_pause}:detection=rms")
    af += ",highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af, "-ac", "1", "-ar", "48000", str(dst)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", type=Path, default=TALK / "video" / "clips")
    ap.add_argument("--pdf", type=Path, default=None)
    ap.add_argument("--single", type=Path, default=None, help="one continuous recording to split at pauses")
    ap.add_argument("--cuts", type=str, default=None, help="comma-separated cut times (s) for --single")
    ap.add_argument("--out", type=Path, default=TALK / "video" / "Aaron_Chandler_T02_makeup.mp4")
    ap.add_argument("--max-seconds", type=float, default=179.0)
    ap.add_argument("--max-pause", type=float, default=None,
                    help="shorten pauses inside each clip to at most this many seconds (e.g. 0.6)")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe", "pdftoppm"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found on PATH")
    build = TALK / "video" / "build"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir(parents=True)

    pdf = args.pdf or TALK / "main_3min.pdf"
    if args.pdf is None:
        build_pdf(pdf)
    run(["pdftoppm", "-png", "-r", "300", "-scale-to-x", "1920", "-scale-to-y", "1080", str(pdf), str(build / "slide")])
    slides = sorted(build.glob("slide-*.png"))
    if args.single:
        cuts = [float(x) for x in args.cuts.split(",")] if args.cuts else None
        args.clips = split_single(args.single, len(slides), build / "split", cuts)
    clips = find_clips(args.clips, len(slides))

    speech = []
    for i, c in enumerate(clips, 1):
        dst = build / f"voice{i:02d}.wav"
        clean_clip(c, dst, args.max_pause)
        speech.append(duration(dst))
    pad = len(slides) * (LEAD + TAIL)
    total = sum(speech) + pad
    tempo = 1.0
    if total > args.max_seconds:
        tempo = sum(speech) / (args.max_seconds - pad)
        if tempo > MAX_TEMPO:
            over = total - args.max_seconds
            longest = sorted(range(len(speech)), key=lambda k: -speech[k])[:3]
            sys.exit(f"video would be {total:.1f} s, {over:.1f} s over the {args.max_seconds:.0f} s limit even after "
                     f"speeding up {int((MAX_TEMPO - 1) * 100)}%. Shorten or re-record the longest clips: "
                     + ", ".join(f"clip{k + 1:02d} ({speech[k]:.1f} s)" for k in longest))
        print(f"note: speech sped up by {100 * (tempo - 1):.1f}% to fit under {args.max_seconds:.0f} s")

    segs, rows = [], []
    for i, (img, sp) in enumerate(zip(slides, speech), 1):
        d = sp / tempo + LEAD + TAIL
        seg = build / f"seg{i:02d}.mp4"
        fade_in = f"fade=t=in:st=0:d={FADE}:color=white," if i > 1 else f"fade=t=in:st=0:d={FADE},"
        fade_out = f"fade=t=out:st={d - FADE:.3f}:d={FADE}:color=white" if i < len(slides) else \
            f"fade=t=out:st={d - 0.5:.3f}:d=0.5"
        af = (f"atempo={tempo:.4f}," if tempo != 1.0 else "") + \
            f"adelay={int(LEAD * 1000)},apad,atrim=0:{d:.3f},afade=t=in:d=0.02"
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(img),
             "-i", str(build / f"voice{i:02d}.wav"),
             "-vf", f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:white,"
                    f"{fade_in}{fade_out},format=yuv420p",
             "-af", af, "-t", f"{d:.3f}",
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-tune", "stillimage", "-r", "30",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(seg)])
        segs.append(seg)
        rows.append((i, clips[i - 1].name, sp, d))

    lst = build / "concat.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
         "-movflags", "+faststart", str(args.out)])
    final = duration(args.out)
    print(f"{'slide':>5}  {'clip':<14} {'speech s':>8} {'slide s':>8}")
    for i, name, sp, d in rows:
        print(f"{i:>5}  {name:<14} {sp:8.1f} {d:8.1f}")
    print(f"total {final:.1f} s ({int(final // 60)}:{final % 60:04.1f}) -> {args.out}")
    if final > args.max_seconds + 0.5:
        sys.exit("final video is over the limit")


if __name__ == "__main__":
    main()
