"""Assemble the PPTX from the rendered slide PNGs and speaker notes (run render.js first).
uv run --no-project --with python-pptx python build_pptx.py"""
import json
from pathlib import Path
from pptx import Presentation
from pptx.util import Emu

here = Path(__file__).parent
notes = json.loads((here / "build/notes.json").read_text())
prs = Presentation()
prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
for i, note in enumerate(notes, 1):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.shapes.add_picture(str(here / f"build/slide_{i:02d}.png"), 0, 0, prs.slide_width, prs.slide_height)
    s.notes_slide.notes_text_frame.text = note.strip()
prs.save(here.parent / "JCMIT2026_54_slides.pptx")
print("slides:", len(notes))
