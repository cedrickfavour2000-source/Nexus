# Security and operational policy

- CDP is loopback-only by default. Upstream requires `OBSCURA_CDP_TOKEN` (at least 32 bytes) for non-loopback `serve` binds; NEXUS wrapper adds an early guard.
- Use a unique profile per trust boundary. Profile data contains cookies and localStorage and is credential material.
- Profile directories are created with mode 0700.
- Never set `OBSCURA_ALLOW_PRIVATE_NETWORK=1` globally for general browsing; it disables SSRF protections for loopback/private/link-local destinations.
- MCP HTTP origin allowlisting is available through `OBSCURA_MCP_ALLOWED_ORIGINS`; keep MCP on stdio unless HTTP is explicitly needed.
- Keep TLS verification enabled.
- Store tokens in a secret manager/environment injection, never in source or profile metadata.
- Do not expose browser control endpoints directly to the public internet. Put them behind authenticated private networking.
