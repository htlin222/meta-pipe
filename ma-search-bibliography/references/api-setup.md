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

## Cloud session: the key sheet (CSV upload)

For agents running in a cloud sandbox, where you can't edit `.env` yourself. The full agent workflow
is in the [api-keys skill](../../.claude/skills/api-keys/SKILL.md).

1. Download [`tooling/setup/metapipe_api_keys.csv`](../../tooling/setup/metapipe_api_keys.csv) (no
   secrets; generated from `.env.example`).
2. Type each key into column B (`value`), keep the name, and zip it (recommended) →
   `metapipe_api_keys.zip`.
3. Attach it and send it with this message:

```text
🔐 META-PIPE KEY UPLOAD
Attached: metapipe_api_keys.zip (or .csv). It holds my API keys.
Do NOT open, read, preview, unzip or print it.
Run only: uv run tooling/python/import_keys_csv.py import
Then show me its output (key names and statuses only).
```

What protects the keys, in order:

- **The file name.** `AGENTS.md` (which every agent loads at the start of a session) has a top rule:
  never open `metapipe_api_keys.*`, run only the importer.
- **A hook.** In Claude Code, `tooling/hooks/guard-key-sheet.sh` blocks any Read, Grep or shell command
  that names the file, except the importer run on its own. Wire the same script into another agent's
  pre-tool hook.
- **The importer** (`tooling/python/import_keys_csv.py`):
  - prints key names and statuses, never values
  - hides column 1 if it isn't a variable name (in case the columns were swapped)
  - writes `.env` with `chmod 600` and keeps `op://` references unless `--force`
  - refuses if `.env` isn't git-ignored
  - deletes the upload afterwards
- **The zip.** It stops chat apps from showing the file's text to the model.

What none of these can do: remove the attachment from the chat history. Delete it there, or rotate the
keys. Also, a cloud container is wiped at the end of the session, so upload again next session, or use
the platform's secret settings.

Other commands: `status` (which keys are set), `where` (download links for your fork), `find`,
`prompt`, `template --check`.

## Muse: connector credentials (agent-side searches only)

In Muse, PubMed and Scopus keys can be held as Secure Vault connector credentials, typed on a secure
page instead of the chat. They let the **agent** query those APIs. They do **not** reach the pipeline
scripts, which read `.env`, and they cannot be copied out into it, so Stage 02 still needs the key sheet
or `op://` route. Provider slugs, hosts, key placement and the read-only verification calls are in the
[api-keys skill](../../.claude/skills/api-keys/SKILL.md#muse-connector-route-agent-side-searches-only).

Never paste a key into the chat. If one was pasted, rotate it and set up the new key by one of these routes.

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

**In a cloud sandbox (Codex Cloud, Claude Code on the web, ...) two settings must both allow Scopus.**
The key (`SCOPUS_API_KEY`, or a platform secret for the host `api.elsevier.com`, header `X-ELS-APIKey`)
and, separately, the environment's outbound network list, which must contain `api.elsevier.com`. A domain
set on a secret only says where the secret may be sent; it does not open the network. In Codex Cloud a
secret exists only while the setup script runs ([docs](https://developers.openai.com/codex/cloud/environments),
read 2026-12-30), so have the setup script write it to `.env` or use the key sheet above. PubMed differs:
`eutils.ncbi.nlm.nih.gov` answers without a key, at 3 requests per second.

Check the network without sending a key:

```bash
curl -sS --max-time 15 -o /dev/null -w 'CONNECT %{http_connect}, HTTP %{http_code}\n' \
  https://api.elsevier.com/content/search/scopus
```

| Result | Meaning | Fix |
| --- | --- | --- |
| `CONNECT 403, HTTP 000`; `scopus_fetch.py` says "the network proxy refused the connection" | The sandbox blocked the host before Elsevier saw the request | Allow `api.elsevier.com` in the environment's network settings |
| `HTTP 401` | Elsevier reached; no key was sent, or the key is not valid | Set or replace the key |
| `HTTP 403` from Elsevier | The key is not entitled to Scopus Search from this network | Institutional token (`SCOPUS_INST_TOKEN`) or campus network |
| `HTTP 429` | Rate limit or weekly quota | Wait and rerun |

In every case `scopus.log` keeps `complete: False` and Stage 02 does not pass. There is no import route
for a Scopus web export (`import_export.py` takes CINAHL and CENTRAL only): run the search where the API
is reachable, and do not edit `scopus.log` by hand.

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

No public API for CENTRAL. Export by hand from the Cochrane Library website and load the file with `import_export.py`; read the AI-use terms first ([Manually Searched Databases](../SKILL.md#manually-searched-databases-cinahl-central)).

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
