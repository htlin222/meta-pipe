---
name: api-keys
description: Set up meta-pipe API keys (PubMed, Scopus/Embase, Zotero, LLM) without the value ever entering the chat. First choice where the agent platform has one, a secure entry form that stores the key as a platform secret (Claude Code's request_credential / network secrets; Codex, Cursor and Copilot secret stores), with import_keys_csv.py proxy writing a placeholder so scripts run. Otherwise hands the user a CSV template to download and fill, shows them the KEY UPLOAD message to send with the upload, then runs import_keys_csv.py so the agent never reads a key. Use when the user asks how to add API keys, when a script fails for a missing key, when setup or a search step needs PUBMED_API_KEY or SCOPUS_API_KEY, or when a file named metapipe_api_keys.csv or metapipe_api_keys.zip appears.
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
| **Your agent has a secure credential tool** (Claude Code cloud: `request_credential`) and the key travels in an **HTTP header** (Scopus, Embase, Zotero, LLM) | **[Route 0: secure entry form](#route-0-secure-entry-form-the-platform-holds-the-key)**, first choice: the value never enters the chat, the VM or `.env` |
| Local machine, user has 1Password | `op://` references in `.env` (see `ma-search-bibliography/references/api-setup.md`) |
| Local machine, no 1Password | `cp .env.example .env` and the user types the keys into it themselves |
| **Cloud session** (Claude Code on the web, Codex cloud, Codespaces...) | **The CSV route below** |
| Cloud, the key goes in an HTTP header and the platform has a secrets **settings page** but no agent tool | Point the user to that page ([per-platform table](#secret-entry-across-agent-platforms)), then Route 0 step 3. PubMed's key goes in the URL, so it still needs the CSV route |
| **Muse**, and the agent itself should query PubMed/Scopus (not the pipeline scripts) | The [Muse connector route](#muse-connector-route-agent-side-searches-only) below. It does **not** feed `.env`, so Stage 02 still needs one of the routes above |

If you are unsure whether you are in a cloud session, ask: "Is this repo on your own computer?"

Only ever **ask the user to put keys into the file themselves**, or into a platform's secure entry page.
Never ask them to paste a key into the chat.

## Route 0: secure entry form (the platform holds the key)

The best route where it exists: the user types the key into a form the platform shows (or a settings
page), the platform stores it outside the session, and its network proxy adds the header to requests
for that host. The agent never sees, prints or writes the value; nothing reaches the context window.

1. **See what can travel this way**:
   `uv run tooling/python/import_keys_csv.py proxy --list`
   prints each header key with the host and header to enter. `PUBMED_API_KEY` is listed as not
   injectable (it is a URL parameter).
2. **Ask for it through the platform**, never in chat. First say in one line which key, for which host
   and why (the form may not show your reason). Then:
   - **Claude Code (cloud)**: call `request_credential` with `host`, `header_name` and `prefix` from
     step 1 (e.g. `host=api.elsevier.com`, `header_name=X-ELS-APIKey`, no prefix; `LLM_API_KEY` uses
     the default `Authorization: Bearer`). The user fills a secure form. If the call is declined, do
     not ask again: tell them the key can be added under the environment's **Network secrets**.
   - **Other platforms**: send the user to the page in the [table below](#secret-entry-across-agent-platforms).
3. **Let the scripts run**: they read the key from `.env` and stop when it is empty, so write a
   placeholder the proxy overwrites:
   `uv run tooling/python/import_keys_csv.py proxy SCOPUS_API_KEY`
   Mark only keys that were actually saved: a placeholder for an unsaved key is sent as-is and fails
   with 401/403. Leave optional extras (e.g. `SCOPUS_INST_TOKEN`) empty unless the user saved that
   header too.
4. **Verify with one read-only call** (e.g. the Scopus check in [Verification](#verification-read-only))
   sending the placeholder; report the count, never the key. A 401/403 right after saving can be a
   pickup delay: retry once after about a minute.

Limits: one value per host and header, so Scopus and Embase keys (both `api.elsevier.com`,
`X-ELS-APIKey`) cannot both be held unless they are the same key. Secrets usually live on the
platform environment, so every session in that environment (others' too, if it is shared) can use them.

### Secret entry across agent platforms

How each agent lets the user enter a secret without typing it into the chat (checked 2026-12-12; the
platforms change these often, so recheck the linked docs when a step does not match):

| Agent | Where the user enters it | What the agent sees | Route in this skill |
|---|---|---|---|
| **Claude Code on the web** | Agent-initiated secure form (`request_credential`), or environment settings → **Network secrets** → Add secret (host, header, prefix) | Nothing: the proxy adds the header after the request leaves the VM; not in env vars | Route 0 |
| **OpenAI Codex cloud** | Codex settings → Environments → **Secrets** | Secrets exist only while the **setup script** runs and are removed before the agent phase | Have the setup script write them to `.env`, or use the CSV route |
| **Cursor Cloud Agents** | Cloud agent environment settings → Secrets (types: environment variable, **runtime secret**, build secret) | Runtime secrets are env vars whose values are redacted from the transcript and tool output | Save as a runtime secret with the `.env.example` name; `status` shows `set in the environment` |
| **GitHub Copilot cloud agent** | Repository settings → Copilot cloud agent **Agents secrets and variables** (MCP servers only see names starting `COPILOT_MCP_`) | Env vars, masked in session logs | Save with the `.env.example` name; Actions, Codespaces and Dependabot secrets are not passed |
| **Gemini CLI** (local) | The user's own `.gemini/.env` or `~/.gemini/.env`, or exported env vars | Whatever is in the environment | Local routes (`op://` or the user's own `.env`) |
| Any local agent | 1Password (`op run --env-file=.env -- <agent>`) or the user's own `.env` | Env vars | Local routes |

Sources: [Claude Code cloud environments](https://code.claude.com/docs/en/cloud-environments),
[network secrets changelog](https://claude.com/changelog/network-secrets-for-claude-code),
[Codex cloud environments](https://developers.openai.com/codex/cloud/environments),
[Cursor secrets & network](https://cursor.com/docs/cloud-agent/security-network),
[Copilot agent secrets](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/configure-secrets-and-variables),
[Gemini CLI authentication](https://geminicli.com/docs/get-started/authentication).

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
- Route 0: `status` shows the marked keys as `proxy-injected (platform secret)`, and one read-only call
  to the host returns data (not 401/403)
- `uv run tooling/python/import_keys_csv.py template --check` passes (template in step with `.env.example`)
- `git status` shows neither `.env` nor any `metapipe_api_keys.*` file
- Muse route, in a fresh session: no key value appears anywhere in the chat, both connectors pass the
  read-only verification above, and the pipeline track still shows names and statuses only in
  `import_keys_csv.py status`
