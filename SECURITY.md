# Security

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's
[private vulnerability reporting](../../security/advisories/new) or by email to support@scrapeunblocker.com.
Do not open a public issue. We aim to reply within three working days.

## API keys

Provider keys live only in each person's local `.env`, which git ignores. `.env.example` holds placeholders only,
and a test fails if it ever holds anything else. Secrets are scanned with gitleaks before every commit
(pre-commit) and across the full history in CI.

If you committed a key by mistake, revoke it with the provider first, then remove it from the history.
