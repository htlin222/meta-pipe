# DRAFT MODE

This project was initialized with `--mode draft`.

What that means:
- Single-reviewer screening is permitted
- PROSPERO registration is deferred (a TODO is acceptable)
- validate_pipeline.py reports unchecked items as NOTES, not FAILURES
- Rendered manuscripts are watermarked 'DRAFT — NOT FOR SUBMISSION'

**Do not submit this project to a journal without first re-running in `--mode strict` and clearing every gate.**

To convert: edit `.ma_meta.json` and set `quality_mode: strict`,
then run full dual-review screening, PROSPERO registration, and
the complete Stage 08-09 QA sequence.
