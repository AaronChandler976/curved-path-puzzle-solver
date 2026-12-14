"""Rebuild the compiled Beamer deck (talk/main_3min.pdf) as an editable PowerPoint deck.

How it works, per slide:
  * Prose text (slide titles, sentences, the verdict line, bullets, page numbers, the title card) is removed from the
    PDF page with a text-only redaction and put back as an editable PowerPoint text box at the same place, in Fira Sans
    at the same size, weight and colour.
  * Everything else (CAD renders, TikZ diagrams, pgfplots charts and their small labels) stays as one high-resolution
    background picture rendered from the PDF, so the slide looks the same as the PDF.
  * The cue notes from talk/speaker_notes_3min.md go into each slide's speaker notes.

Usage:  python scripts/talk_pptx.py [--pdf talk/main_3min.pdf] [--out talk/Aaron_Chandler_T02_slides_3min.pptx]
Needs:  pip install pymupdf python-pptx
Fira Sans is free (Google Fonts); Google Slides has it built in. PowerPoint substitutes a similar font if it is not
installed.
"""
import argparse
import io
import re
from pathlib import Path

import pymupdf
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Pt

ROOT = Path(__file__).resolve().parents[1]
SLIDE_W_IN, SLIDE_H_IN = 13.333, 7.5
RENDER_W = 2560  # background picture width in pixels
ASCENT = 0.935   # Fira Sans ascender as a fraction of the font size (hhea)

# Math glyphs that LaTeX draws from Computer Modern / AMS fonts, mapped to Unicode so Fira Sans can draw them.
GLYPHS = {"⇒": "⇒", "×": "×", "→": "→", "−": "−", "/": "/", "✓": "✓"}


def is_prose(slide_no, line):
    """Decide whether a text line is prose (editable) or a diagram label (kept in the picture)."""
    spans = [s for s in line["spans"] if s["text"].strip()]
    if not spans:
        return False
    if any("FontAwesome" in s["font"] for s in spans):
        return False
    if all(abs(s["size"] - 7.0) < 0.2 for s in spans):  # page number
        return True
    if any(s["color"] == 0xFFFFFF for s in spans):       # white text sits on a chip or bar
        return False
    if line["dir"] != (1.0, 0.0):                        # rotated axis labels
        return False
    big = all(s["size"] >= 11.9 for s in spans)
    y0 = line["bbox"][1]
    if slide_no == 1:
        return True
    if slide_no == 5 and y0 < 160:   # "bad order / good order / 60 s / 0.03 s" belong to the diagram
        return False
    if slide_no == 6 and y0 > 160:   # the three method cards (random / heuristic / learned)
        return True
    if slide_no == 9 and y0 > 185:   # the big -83% number
        return True
    return big


def font_style(font):
    bold = "Bold" in font
    italic = "Italic" in font or font.startswith("CMMI")
    return bold, italic


def load_cues():
    path = ROOT / "talk" / "speaker_notes_3min.md"
    cues = {}
    if not path.exists():
        return cues
    for row in path.read_text().splitlines():
        m = re.match(r"\|\s*(\d+)\s*\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|", row)
        if m:
            cues[int(m.group(1))] = f"{m.group(2).strip()} ({m.group(3).strip()}): {m.group(4).strip()}"
    return cues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=str(ROOT / "talk" / "main_3min.pdf"))
    ap.add_argument("--out", default=str(ROOT / "talk" / "Aaron_Chandler_T02_slides_3min.pptx"))
    args = ap.parse_args()

    doc = pymupdf.open(args.pdf)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(int(SLIDE_W_IN * 914400)), Emu(int(SLIDE_H_IN * 914400))
    blank = prs.slide_layouts[6]
    cues = load_cues()

    for idx, page in enumerate(doc):
        n = idx + 1
        k = prs.slide_width / page.rect.width     # EMU per PDF point
        fscale = SLIDE_W_IN * 72 / page.rect.width  # font points per PDF point
        lines = [ln for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])]
        prose = [ln for ln in lines if is_prose(n, ln)]

        for ln in prose:
            page.add_redact_annot(pymupdf.Rect(ln["bbox"]))
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        zoom = RENDER_W / page.rect.width
        png = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")

        slide = prs.slides.add_slide(blank)
        slide.shapes.add_picture(io.BytesIO(png), 0, 0, prs.slide_width, prs.slide_height)

        for ln in prose:
            spans = [s for s in ln["spans"] if s["text"]]
            x0, _, x1, _ = ln["bbox"]
            size = max(s["size"] for s in spans)
            baseline = max(s["origin"][1] for s in spans)
            top = baseline - ASCENT * size
            centre = (x0 + x1) / 2
            centred = n != 1 and abs(centre - page.rect.width / 2) < 6
            # Boxes get some slack so a renderer with slightly wider metrics does not wrap the line.
            # Titles, bullets and the title card stay left-aligned; other lines are centred on where they were.
            pad = 30
            keep_left = n == 1 or n == 11 or ln["bbox"][1] < 45
            if centred:
                left, width = 0, page.rect.width
            elif keep_left:
                left, width = x0, x1 - x0 + pad
            else:
                left, width = x0 - pad, x1 - x0 + 2 * pad
                centred = True
            box = slide.shapes.add_textbox(Emu(int(left * k)), Emu(int(top * k)), Emu(int(width * k)),
                                           Emu(int(size * 1.3 * k)))
            tf = box.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.word_wrap = True
            tf.auto_size = MSO_AUTO_SIZE.NONE
            tf.vertical_anchor = MSO_ANCHOR.TOP
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if centred else PP_ALIGN.LEFT
            p.line_spacing = 1.0
            if all(abs(s["size"] - 7.0) < 0.2 for s in spans):  # page number: right-aligned to its right edge
                box.left, box.width = Emu(int((x1 - 60) * k)), Emu(int(60 * k))
                p.alignment = PP_ALIGN.RIGHT
            prev_x1 = None
            for s in spans:
                text = "".join(GLYPHS.get(ch, ch) for ch in s["text"])
                # pdf spans after a gap had the space dropped; put it back
                if prev_x1 is not None and s["bbox"][0] - prev_x1 > 0.18 * s["size"] and not text.startswith(" "):
                    text = " " + text
                prev_x1 = s["bbox"][2]
                r = p.add_run()
                r.text = text
                bold, italic = font_style(s["font"])
                r.font.name = "Fira Sans"
                r.font.size = Pt(round(s["size"] * fscale * 2) / 2)
                r.font.bold, r.font.italic = bold, italic
                c = s["color"]
                r.font.color.rgb = RGBColor((c >> 16) & 255, (c >> 8) & 255, c & 255)

        if n in cues:
            slide.notes_slide.notes_text_frame.text = cues[n]

    prs.save(args.out)
    print("wrote", args.out, len(prs.slides._sldIdLst), "slides")


if __name__ == "__main__":
    main()
