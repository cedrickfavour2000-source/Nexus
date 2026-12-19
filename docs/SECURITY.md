# Security notes

- API binds only to 127.0.0.1; config validation rejects other bind addresses.
- Bearer token is generated with a cryptographically secure random generator.
- Token file is created with O_CREAT|O_EXCL and mode 0600 (no readable window); profile roots/files use 0700/0600.
- Each profile's engine CDP port binds 127.0.0.1 and requires its own random OBSCURA_CDP_TOKEN (≥32 bytes). Tokens are redacted from /api/state and dropped from exports.
- Profile JSON writes are atomic.
- Archive import rejects absolute and parent-traversal paths and applies size caps.
- Proxy credentials are referenced through environment variable names and passed to the engine via OBSCURA_PROXY, never argv.
- Logs avoid request bodies and query strings; engine output may still contain
  sensitive site data, so profile logs are private and exports omit them.
- Profile data is sensitive. Do not share profile archives casually.
- No CAPTCHA bypass or access-control evasion functionality is included.
