# Project Notes

## OpenEMR API Access

OAuth2 tokens are stored in `.env.local` (git-ignored). Access tokens expire after **1 hour**.

### Refreshing tokens

Before making API calls, refresh the access token:

```bash
python3 refresh_token.py
```

This checks if the current token is still valid (with a 5-min buffer) and only refreshes when needed. Use `--force` to refresh regardless.

After refreshing, load the token into your shell:

```bash
set -a && eval "$(< .env.local)" && set +a
```

**Important:** Use `set -a` so variables are exported to child processes (e.g., Python). Use `eval` instead of `source` — JWT tokens contain characters that `source` cannot parse in zsh.

### Making API calls

```bash
python3 refresh_token.py && set -a && eval "$(< .env.local)" && set +a
curl -sk "https://localhost:9300/apis/default/fhir/Patient?_count=5" \
  -H "Authorization: Bearer $OPENEMR_ACCESS_TOKEN"
```

### If the refresh token is expired

Refresh tokens last 3 months but are single-use (rotated on each refresh). If the refresh token is also invalid, re-run the Playwright auth flow:

```bash
cd openemr/docker/development-easy
node /tmp/oemr-get-tokens.mjs
```

Then update `.env.local` with the new values.

### API reference

- `openemr_api.md` — Full auth flow, endpoints, and scopes
- `api_data/` — Sample FHIR resource data per endpoint

## Git

- No Claude attribution in commits
- `.env.local` and `misc/` are git-ignored

## Docker

The OpenEMR dev environment runs from `openemr/docker/development-easy/`:

```bash
cd openemr/docker/development-easy && docker compose up -d
```

- App: https://localhost:9300/
- Login: `admin` / `pass`
- DB: `docker compose exec mysql mariadb -u openemr -popenemr openemr`
