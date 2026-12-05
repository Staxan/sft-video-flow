# Security and privacy

## 1. Threat model

The application runs on a reviewer's personal computer and handles:

- public video links;
- downloaded media;
- review notes;
- optional API keys;
- potentially sensitive project instructions.

Primary risks:

- accidental public exposure of the local web server;
- secrets committed to Git;
- malicious URL or path input;
- unsafe shell execution;
- external service abuse;
- leaking project instructions in logs or exports;
- treating untrusted video metadata as executable input.

## 2. Local-first defaults

- Bind to `127.0.0.1` by default.
- No telemetry.
- No cloud sync.
- No third-party analytics.
- No remote access without an explicit flag and warning.
- Downloads stay under the configured data directory.

## 3. Secrets

Allowed sources:

- environment variables;
- OS keyring when available;
- local settings file with mode `0600`.

Disallowed:

- secrets in Git;
- secrets in bundled `plugin.json`;
- secrets in MCP configuration headers;
- secrets in screenshots;
- secrets in logs;
- secrets in exported CSV or JSON by default.

Log redaction keys:

```text
token
key
secret
authorization
cookie
password
session
```

## 4. Shell and subprocess safety

- Use argument arrays, never string interpolation into a shell.
- Validate media paths against the data root.
- Use `subprocess.run(..., shell=False)`.
- Set timeouts.
- Limit output size.
- Never execute a URL as a command.

## 5. URL and download controls

Allowlist:

- `youtube.com`
- `www.youtube.com`
- `m.youtube.com`
- `youtu.be`
- `vkvideo.ru`
- `vk.com` only for known video paths

Reject:

- localhost URLs;
- private IP literals;
- `file://`;
- `data:`;
- credentials in URL;
- redirects to unapproved hosts;
- oversized responses.

## 6. Web security

- CSRF token for state-changing requests.
- Same-origin policy by default.
- Content Security Policy with no inline script except a generated nonce.
- `X-Content-Type-Options: nosniff`.
- `Referrer-Policy: no-referrer`.
- Strict MIME validation for uploads.
- No arbitrary file read endpoint.
- Rate limit analysis and export endpoints.

## 7. Data retention

Default retention:

- media: 7 days after report generation;
- evidence frames: 30 days;
- rejected candidate metadata: 180 days;
- audit log: 365 days.

Retention must be configurable and visible in settings.

## 8. Anti-duplicate boundary

The external anti-duplicate service is a separate system.

- The application does not add records without a human action.
- The external service URL is configurable.
- Request and response status are logged without secrets.
- Failure to reach the service never produces a `new` result.
- A timeout is shown as `unknown`, not as `not a duplicate`.

## 9. Plugin trust

Installing a plugin gives it the same filesystem and process permissions as the user.

Release requirements:

- review all bundled scripts;
- verify MCP launchers;
- no post-install network call without disclosure;
- no automatic model download;
- no automatic update of the anti-duplicate database;
- include a security note in the README.

## 10. Public release checklist

- [ ] Remove customer-specific names if required.
- [ ] Review project instruction files for disclosure.
- [ ] Confirm repository visibility.
- [ ] Confirm license.
- [ ] Check Git history for secrets.
- [ ] Check sample screenshots for personal data.
- [ ] Publish a security contact.
- [ ] Add a vulnerability disclosure policy.