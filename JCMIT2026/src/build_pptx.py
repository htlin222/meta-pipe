"""Assemble the PPTX from the rendered slide PNGs and speaker notes (run render.js first).
uv run --no-project --with python-pptx --with pillow python build_pptx.py"""
import json
from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Emu

here = Path(__file__).parent
notes = json.loads((here / "build/notes.json").read_text())
prs = Presentation()
prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
for i, note in enumerate(notes, 1):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    png = here / f"build/slide_{i:02d}.png"
    jpg = png.with_suffix(".jpg")
    Image.open(png).convert("RGB").resize((2560, 1440), Image.LANCZOS).save(jpg, quality=88)  # small enough to email
    s.shapes.add_picture(str(jpg), 0, 0, prs.slide_width, prs.slide_height)
    s.notes_slide.notes_text_frame.text = note.strip()
prs.save(here.parent / "JCMIT2026_54_slides.pptx")
print("slides:", len(notes))
