#!/usr/bin/env python3
"""LLM-assisted data extraction through any LLM backend (see llm_backend.py).

--cli picks the backend: claude, codex, gemini, openai (OpenAI-compatible HTTP),
cmd (MA_LLM_CMD), or auto (MA_LLM_BACKEND, else the first one available).
"""

import argparse
import json
from pathlib import Path

import llm_backend


def build_extraction_prompt(record_id, pdf_text, fields, data_dict_snippet):
    """Build the extraction prompt for the LLM."""
    prompt = f"""You are a systematic review data extraction assistant.

Extract structured data from this clinical trial PDF text.

**Study ID**: {record_id}

**Fields to extract** (return as JSON):
{', '.join(fields[:20])}  {"... (and more)" if len(fields) > 20 else ""}

**Data Dictionary Reference**:
{data_dict_snippet[:1000]}...

**Instructions**:
1. Extract ONLY the requested fields from the PDF text
2. Return valid JSON with exact field names
3. Use `null` for missing/not reported values
4. For numeric fields: extract numbers only (e.g., "12.5" not "12.5 months")
5. For categorical fields: use exact categories from data dictionary
6. Include confidence intervals as separate lower/upper fields

**PDF Text**:
{pdf_text[:8000]}

Return JSON only (no markdown, no explanation):
"""
    return prompt


def call_llm(prompt, backend, timeout=120):
    """One extraction call; returns (text, error)."""
    try:
        return llm_backend.complete(prompt, timeout=timeout, backend=backend), None
    except llm_backend.LLMError as e:
        return None, str(e)
    except Exception as e:  # noqa: BLE001 - report per record, keep going
        return None, str(e)


def extract_json_from_response(text):
    """Extract JSON from LLM response (may have markdown wrapper)."""
    # Try to parse as-is
    try:
        return json.loads(text), None
    except:
        pass
    
    # Try to extract from markdown code block
    import re
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(1)), None
        except Exception as e:
            return None, f"JSON parse error: {e}"
    
    # Try to find any JSON object
    json_match = re.search(r'\{.*\}', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(0)), None
        except Exception as e:
            return None, f"JSON parse error: {e}"
    
    return None, "No JSON found in response"


def schema_error(extracted_data, fields):
    """Why a parsed response is not a usable extraction, or None if it is.

    The prompt asks for one JSON object keyed by the data-dictionary field names.
    Anything else (null, an array, a scalar, an object with none of those fields)
    is a schema error, not an extraction of zero fields.
    """
    if not isinstance(extracted_data, dict):
        kind = "null" if extracted_data is None else type(extracted_data).__name__
        return f"Schema error: response is JSON {kind}, expected an object of field values"
    if not extracted_data:
        return "Schema error: response object is empty, no requested field returned"
    if fields and not set(extracted_data) & set(fields):
        got = ", ".join(sorted(map(str, extracted_data))[:5])
        return f"Schema error: response has none of the requested fields (got: {got})"
    return None


def main():
    parser = argparse.ArgumentParser(description="LLM extraction through any LLM backend")
    parser.add_argument("--pdf-jsonl", required=True, help="PDF texts from extract_pdf_text.py")
    parser.add_argument("--data-dict", required=True, help="Data dictionary markdown")
    parser.add_argument("--out-jsonl", required=True, help="Output JSONL with extracted data")
    parser.add_argument("--limit", type=int, help="Limit number of PDFs to process")
    parser.add_argument("--workers", type=int, default=None,
                        help="parallel LLM calls (default MA_LLM_CONCURRENCY, else 6; 1 = serial)")
    parser.add_argument("--cli", choices=["auto", *llm_backend.BACKENDS], default="auto",
                        help="LLM backend (default: MA_LLM_BACKEND, else auto-detect)")
    parser.add_argument("--timeout", type=int, default=120, help="Timeout per PDF in seconds")
    args = parser.parse_args()

    backend = llm_backend.check_available(None if args.cli == "auto" else args.cli)
    print(f"✅ Using LLM backend: {llm_backend.describe(backend)}")

    # Load data dictionary
    data_dict_path = Path(args.data_dict)
    if not data_dict_path.exists():
        raise SystemExit(f"❌ Data dictionary not found: {data_dict_path}")
    
    data_dict_text = data_dict_path.read_text(encoding="utf-8")
    
    # Parse field names from data dictionary
    import re
    fields = re.findall(r'`([a-z_][a-z0-9_]*)`', data_dict_text)
    # Remove duplicates while preserving order
    seen = set()
    unique_fields = []
    for f in fields:
        if f not in seen:
            seen.add(f)
            unique_fields.append(f)
    
    print(f"📋 Extracted {len(unique_fields)} field names from data dictionary")

    # Load PDF texts
    pdf_jsonl = Path(args.pdf_jsonl)
    if not pdf_jsonl.exists():
        raise SystemExit(f"❌ PDF JSONL not found: {pdf_jsonl}")
    
    pdf_records = []
    with pdf_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                pdf_records.append(json.loads(line))
    
    # Filter successful extractions
    pdf_records = [r for r in pdf_records if r.get("error") is None]
    
    if args.limit:
        pdf_records = pdf_records[:args.limit]
    
    print(f"📄 Processing {len(pdf_records)} PDFs")

    # Process each PDF
    out_jsonl = Path(args.out_jsonl)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    
    results = []
    success_count = 0
    error_count = 0
    
    # LLM calls run concurrently in windows; each window's results are written in
    # input order before the next starts, so the JSONL matches a serial run and a
    # crash loses at most one window.
    workers = llm_backend.concurrency(args.workers)
    window = max(1, workers * 4)
    with out_jsonl.open("w", encoding="utf-8") as f:
      for w0 in range(0, len(pdf_records), window):
        chunk = pdf_records[w0 : w0 + window]
        prompts = [
            build_extraction_prompt(
                record_id=r["record_id"],
                pdf_text=r["text"],
                fields=unique_fields,
                data_dict_snippet=data_dict_text,
            )
            for r in chunk
        ]
        answers = llm_backend.map_ordered(
            lambda pr: call_llm(pr, backend, timeout=args.timeout), prompts, workers
        )
        for i, pdf_rec, (answer, exc) in zip(range(w0 + 1, w0 + len(chunk) + 1), chunk, answers):
            record_id = pdf_rec["record_id"]
            print(f"\n[{i}/{len(pdf_records)}] Processing {record_id}...", end=" ")
            response, error = answer if exc is None else (None, str(exc))
            
            if error:
                print(f"❌ {error}")
                result = {
                    "record_id": record_id,
                    "status": "error",
                    "error": error,
                    "extracted_data": None,
                }
                error_count += 1
            else:
                # Parse JSON from response
                extracted_data, parse_error = extract_json_from_response(response)
                
                invalid = None if parse_error else schema_error(extracted_data, unique_fields)
                if parse_error or invalid:
                    print(f"⚠️  {parse_error or invalid}")
                    result = {
                        "record_id": record_id,
                        "status": "parse_error" if parse_error else "schema_error",
                        "error": parse_error or invalid,
                        "raw_response": response[:500],
                        "extracted_data": None,
                    }
                    error_count += 1
                else:
                    print(f"✅ Extracted {len(extracted_data)} fields")
                    result = {
                        "record_id": record_id,
                        "status": "success",
                        "error": None,
                        "extracted_data": extracted_data,
                    }
                    success_count += 1
            
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            results.append(result)

    # Summary
    print(f"\n{'='*60}")
    print(f"📊 Extraction Summary:")
    print(f"   ✅ Success: {success_count}/{len(pdf_records)}")
    print(f"   ❌ Errors: {error_count}/{len(pdf_records)}")
    print(f"   📁 Output: {out_jsonl}")
    print(f"{'='*60}")
    if error_count:
        # Every record has a disposition in the JSONL; the run is still not a success.
        raise SystemExit(1)


if __name__ == "__main__":
    main()
