# API Setup Guide

## Quick Start (Minimum)

```bash
cp .env.example .env
```

Only **PubMed** is required. Others are optional.

```env
PUBMED_API_KEY=your_key   # https://www.ncbi.nlm.nih.gov/account/
```

---

## All Databases

| Database            | URL                                   | Notes                            |
| ------------------- | ------------------------------------- | -------------------------------- |
| **PubMed**          | https://www.ncbi.nlm.nih.gov/account/ | Free, 10 req/sec with key        |
| **Scopus + Embase** | https://dev.elsevier.com/             | Same key for both                |
| **Cochrane**        | N/A                                   | No public API, use manual export |
| **Zotero**          | https://www.zotero.org/settings/keys  | Free                             |
| **Unpaywall**       | N/A                                   | Just needs email                 |

---

## Keys from 1Password (recommended: no plaintext secrets on disk)

`.env` can hold `op://` references instead of values. `op run` resolves them for one child process,
and `env_utils.load_dotenv` never overrides values that are already injected.

```env
PUBMED_API_KEY=op://<vault>/<item>/<field>
SCOPUS_API_KEY=op://<vault>/<item>/<field>
```

```bash
op run --env-file=.env -- uv run --project tooling/python ma-search-bibliography/scripts/scopus_fetch.py ...
```

- **Find the reference without revealing the value**: list field labels and IDs only, e.g.
  `op item get "<item>" --vault <vault> --format json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['id'], [(f['id'], f['label']) for f in d['fields']])"`
- **Use IDs when a label is not plain ASCII** (for example a localized 1Password client shows the
  credential field as `憑證`) or when it contains spaces or slashes: `op://<vault>/<item-id>/<field-id>`.
  IDs survive renames too.
- **Smoke-test inside `op run`**, never by printing the key:
  `op run --env-file=.env -- sh -c 'curl -s -o /dev/null -w "%{http_code}\n" -H "X-ELS-APIKey: $SCOPUS_API_KEY" "https://api.elsevier.com/content/search/scopus?query=heart&count=1"'` → `200`.
- `.env` is git-ignored. References are safe to keep in it; values are not.

---

## Details by Database

<details>
<summary><strong>PubMed (NCBI)</strong></summary>

1. Go to https://www.ncbi.nlm.nih.gov/account/
2. Settings → API Key Management → Create
3. Copy to `.env`:

```env
PUBMED_API_KEY=your_36_char_key
```

</details>

<details>
<summary><strong>Scopus & Embase (Elsevier)</strong></summary>

> Both use the same Elsevier API key.

1. Register at https://dev.elsevier.com/
2. Create API Key
3. Copy to `.env`:

```env
SCOPUS_API_KEY=your_elsevier_key
EMBASE_API_KEY=your_elsevier_key
```

**Off-campus?** Contact library for `INST_TOKEN`.

</details>

<details>
<summary><strong>Zotero</strong></summary>

1. Go to https://www.zotero.org/settings/keys
2. Create new private key (enable read/write)
3. Note your User ID on the same page
4. Get Collection Key from URL: `zotero.org/user/collections/XXXXXXXX`

```env
ZOTERO_API_KEY=your_24_char_key
ZOTERO_LIBRARY_TYPE=user
ZOTERO_LIBRARY_ID=1234567
ZOTERO_COLLECTION_KEY=ABCD1234
```

**Test:**

```bash
curl -H "Zotero-API-Key: YOUR_KEY" \
  "https://api.zotero.org/users/YOUR_ID/items?limit=1"
```

</details>

<details>
<summary><strong>Cochrane</strong></summary>

No public API. Use manual export (RIS/BibTeX) from Cochrane Library website.

</details>

<details>
<summary><strong>Unpaywall & LLM</strong></summary>

```env
UNPAYWALL_EMAIL=your_email@example.com

# Optional: LLM for assisted extraction
LLM_API_BASE=https://api.openai.com/v1
LLM_API_KEY=sk-your-key
LLM_MODEL=gpt-4o
```

</details>

---

## Troubleshooting

| Issue         | Fix                             |
| ------------- | ------------------------------- |
| 403 Forbidden | Check subscription / INST_TOKEN |
| Rate limit    | Use API key, add delays         |
| Empty results | Verify institutional access     |
