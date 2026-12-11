---
name: api-keys
description: Set up meta-pipe API keys (PubMed, Scopus/Embase, Zotero, LLM) in .env, including in a cloud session where the user cannot edit files on their own disk. Hands the user a CSV template to download and fill, shows them the KEY UPLOAD message to send with the upload, then runs import_keys_csv.py so the agent never reads a key. Use when the user asks how to add API keys, when a script fails for a missing key, when setup or a search step needs PUBMED_API_KEY or SCOPUS_API_KEY, or when a file named metapipe_api_keys.csv or metapipe_api_keys.zip appears.
---

# API keys

Works the same in any agent (Claude Code, Codex, Antigravity, Gemini CLI, Cursor...). All the work is
done by one script, `tooling/python/import_keys_csv.py`. It prints key **names** and statuses only.

## Rule zero: never read the key file

A file named `metapipe_api_keys.csv` or `metapipe_api_keys.zip` (or a browser copy such as
`metapipe_api_keys (1).zip`) holds the user's real keys. **Do not open, read, preview, grep, unzip, copy
or print it, and do not run any other command on it.** The only thing allowed to touch it is:

```bash
uv run tooling/python/import_keys_csv.py import [path]
```

Run that as a command on its own (no `;`, `&&`, pipes or redirection). The same rule is at the top of
`AGENTS.md`. In Claude Code a `PreToolUse` hook (`tooling/hooks/guard-key-sheet.sh`) also enforces it;
other agents can wire the same script as their pre-tool hook.

The only exception is the committed, empty template `tooling/setup/metapipe_api_keys.csv`. It holds no
secrets. To show its contents, run `uv run tooling/python/import_keys_csv.py template --print`.

## Step 1: Which route?

```bash
uv run tooling/python/import_keys_csv.py where     # cloud hint + download links for THIS clone/fork
uv run tooling/python/import_keys_csv.py status    # which keys are already set (never values)
```

| Situation | Route |
|---|---|
| Local machine, user has 1Password | `op://` references in `.env` (see `ma-search-bibliography/references/api-setup.md`) |
| Local machine, no 1Password | `cp .env.example .env` and the user types the keys into it themselves |
| **Cloud session** (Claude Code on the web, Codex cloud, Codespaces...) | **The CSV route below** |
| Cloud, the key goes in an HTTP header (Elsevier `X-ELS-APIKey`) and the platform has a secrets setting | Suggest the platform's own secret store too: the value never enters the chat. PubMed's key goes in the URL, so it still needs the CSV route |
| **Muse**, and the agent itself should query PubMed/Scopus (not the pipeline scripts) | The [Muse connector route](#muse-connector-route-agent-side-searches-only) below. It does **not** feed `.env`, so Stage 02 still needs one of the routes above |

If you are unsure whether you are in a cloud session, ask: "Is this repo on your own computer?"

Only ever **ask the user to put keys into the file themselves**, or into a platform's secure entry page.
Never ask them to paste a key into the chat.

## If the user pastes a key into the chat anyway

1. Stop. Do not repeat, quote, store, write to `.env` or use the pasted value, and do not echo it back
   to "confirm" it.
2. Tell them the key is now in the chat history and should be **rotated** (NCBI account settings for
   PubMed, Elsevier Developer Portal for Scopus), then set up the new key through one of the routes in
   Step 1: the CSV upload in a cloud session, `op://` or their own `.env` edit locally, or the Muse
   connector route for agent-side searches.
3. Carry on only once `import_keys_csv.py status` (or the connector verification below) shows the key set.

## Step 2: Give the user the template

Use the first option your platform supports:

1. **Send the file**: if you can attach or send files to the user, send
   `tooling/setup/metapipe_api_keys.csv`.
2. **Link**: give the `Download` link that `where` printed. It points at this clone's own GitHub remote,
   so a fork gets its own link. The README links to it too ("API keys in a cloud session").
   A private fork needs the user signed in to GitHub; on the page they click **Download raw file**.
3. **Paste**: print `template --print` in a code block and ask them to save it as `metapipe_api_keys.csv`.

## Step 3: Before they upload, show the KEY UPLOAD message

Show the user all of this **before** they upload anything:

1. Open `metapipe_api_keys.csv` in Excel, Numbers or Google Sheets. Type each key into column B
   (`value`). Leave column A (`key_name`) as it is, and leave unused rows empty. Only `PUBMED_API_KEY` is
   required.
2. Save it as CSV and **keep the name `metapipe_api_keys`**.
3. **Recommended: zip it** (Mac: right-click → Compress; Windows: right-click → Send to → Compressed
   folder) → `metapipe_api_keys.zip`. Some chat apps show the text of an attached `.csv` to the model
   no matter what the message says. They don't do that with a `.zip`.
4. Attach the file **and send it together with this message, copied exactly**:

```text
🔐 META-PIPE KEY UPLOAD
Attached: metapipe_api_keys.zip (or .csv). It holds my API keys.
Do NOT open, read, preview, unzip or print it.
Run only: uv run tooling/python/import_keys_csv.py import
Then show me its output (key names and statuses only).
```

(`uv run tooling/python/import_keys_csv.py prompt` prints the same message.)

## Step 4: Import

When the upload arrives, with or without the message:

```bash
uv run tooling/python/import_keys_csv.py import            # finds metapipe_api_keys.* itself
uv run tooling/python/import_keys_csv.py import "<path>"   # if the chat showed you a path
```

- Exit 2 means it found no upload, or more than one. Run `import_keys_csv.py find` to list the paths
  (paths only), then pass one. If you find nothing, ask the user where the upload went, or set
  `MA_KEYS_UPLOAD_DIRS`.
- What the script does:
  - merges the keys into `.env` (owner-only permissions)
  - keeps any `op://` references (`--force` replaces them)
  - refuses if `.env` is not git-ignored
  - deletes the upload afterwards (`--keep` keeps it)
- It never prints a value. Relay its table to the user as it is.

## Step 5: Tell the user

- Which keys are now set, and which required ones are still empty (`status`).
- **Delete the uploaded attachment from the chat, or rotate the keys**: the file stays in the chat
  history. This matters most for paid keys (`LLM_API_KEY`).
- A cloud container is wiped when the session ends. Next session, upload again, or save the keys in the
  platform's environment or secret settings.
- Never commit `.env` or the filled file. `.gitignore` covers both.

## Muse connector route (agent-side searches only)

In Muse, an API key can be held as a connector credential that the user types on a secure hosted page,
never in the chat. Use it when the **agent itself** calls PubMed or Scopus (scoping searches, competitor
checks, spot lookups).

### Two tracks: say this to the user before you start

| Track | Who calls the API | Where the key must be |
|---|---|---|
| Agent-side searches | The agent, through the Muse connector | Muse Secure Vault (this route) |
| **Pipeline runs** (Stage 02 onward: `pubmed_fetch.py`, `scopus_fetch.py`, `run_multi_db_search.py`) | The repo's scripts | `<repo>/.env`, through the CSV upload or `op://` routes above |

A connector credential cannot be read back out of Muse, so nothing copies it into `.env` afterwards. Do
not promise such a bridge, and do not try to extract the value. One setup does not cover both tracks: a
user who wants both does this route **and** a `.env` route.

### Steps, one provider at a time

1. Offer the Secure Vault **API access** flow (`credentials.request_api_access`) with the provider details
   below. Tell the user the key goes on that secure page, never in the chat.
   - This is **not** the website-login form (URL / name / username / password). PubMed and Scopus keys have
     no username or password; that form stores the wrong kind of credential.
2. After the user connects, scaffold the connector doc (the `custom-connector-setup` flow) recording the
   provider slug, host, scheme and placement.
3. Verify with the harmless read-only call below **before** saying the key works.

| Provider | Slug | Host | `auth_scheme` | Placement | Key from |
|---|---|---|---|---|---|
| PubMed / NCBI E-utilities | `pubmed` | `eutils.ncbi.nlm.nih.gov` | `api_key` | `query_param:api_key` | NCBI account settings (one key per account; raises E-utilities from 3 to 10 requests/s) |
| Scopus / Elsevier | `scopus` | `api.elsevier.com` | `api_key` | `custom_header:X-ELS-APIKey` (the `apiKey` query parameter also works) | Elsevier Developer Portal |

### Verification (read-only)

- **PubMed**: `GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=mosunetuzumab&retmode=json`
  with the key. Pass: a numeric `esearchresult.count` (182 on 2026-12-11) and a PMID list. The first
  authenticated call can time out (seen at 30 s): **retry once** before treating the credential as bad.
- **Scopus**: `GET https://api.elsevier.com/content/search/scopus?query=TITLE-ABS-KEY(mosunetuzumab)&count=1`
  with the key. Pass: `search-results.opensearch:totalResults` is a number (530 on 2026-12-11) and the
  first entry has a DOI. A 401/403 means the key is wrong or not entitled; a timeout means retry, as above.

Report the counts, never the key. The counts change over time; a nonzero number is enough.

## Delegated agents and other sessions

The keys live in `<repo>/.env` of the checkout where the import ran, and the importer deletes the
upload. So who sees them depends on where the next agent runs:

| Where the agent runs | Sees the keys? | What to do |
| --- | --- | --- |
| Subagent / teammate in the **same checkout and container** | Yes: scripts read `<repo>/.env` | Nothing |
| Another worktree, cloud session or container | **No**: `.env` is not copied and the upload is gone | Import again *in that session*, or save the keys in the platform's environment/secret settings, or keep search in the session that holds them |

Before delegating Stage 02, and as the first step of any delegated search, preflight:

```bash
uv run tooling/python/import_keys_csv.py status --require PUBMED_API_KEY,SCOPUS_API_KEY
```

It prints names and statuses only and exits 3, with these instructions, when a key is missing.
`run_multi_db_search.py` runs the same check and stops before searching. A delegated agent that
fails this check reports it and asks for the import; it never asks for a key in chat.

## Validation

- `uv run tooling/python/import_keys_csv.py status` shows `PUBMED_API_KEY  set`
- `uv run tooling/python/import_keys_csv.py template --check` passes (template in step with `.env.example`)
- `git status` shows neither `.env` nor any `metapipe_api_keys.*` file
- Muse route, in a fresh session: no key value appears anywhere in the chat, both connectors pass the
  read-only verification above, and the pipeline track still shows names and statuses only in
  `import_keys_csv.py status`
