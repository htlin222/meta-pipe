# Database Authentication Summary

Scopus:
- API key in `X-ELS-APIKey` header.
- Optional `X-ELS-Insttoken` if required by institution.

Embase:
- API key in `X-ELS-APIKey` header.
- Optional `X-ELS-Insttoken` and/or auth token if required.
- Access is provisioned case-by-case via Elsevier developer portal.

PubMed:
- `api_key` query parameter.

Cochrane ReviewDB (public API):
- OAuth2 Bearer token or Basic auth.

Cochrane Library (institutional proxy / ERM gateway):
- No API key — access is IP-authenticated through your institution's proxy.
- Set `COCHRANE_LIBRARY_URL` in `.env` to your proxy base URL, e.g.:
  `COCHRANE_LIBRARY_URL=https://www-cochranelibrary-com.your-inst.org:8443`
- Use `cochrane_erm_fetch.py` (ego-browser automation) instead of `cochrane_fetch.py`.
- If you have direct access (no proxy):
  `COCHRANE_LIBRARY_URL=https://www.cochranelibrary.com`
- The endpoint is **never** hardcoded in the open-source repo — each user
  configures their own institutional URL.

CINAHL (EBSCOhost) and CENTRAL (Cochrane Library):
- Institutional login in the browser; searched and exported by a person, then loaded with `import_export.py`.
- Licence terms restrict AI use: see "Manually Searched Databases" in `../SKILL.md`.
