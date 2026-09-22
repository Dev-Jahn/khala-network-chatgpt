# Validation

This repository contains the ChatGPT MCP bridge, plugin package, deployment
examples and automated tests for pull-only Khala mailboxes.

Upstream compatibility is a release contract in `compatibility.json`: Khala
0.9.5 or later with `send_request_id` and `inbox_ack_read` capability version
1. `khala-chatgpt check` enforces the minimum CLI version and the bridge checks
both runtime capabilities.

Run `scripts/sync_khala.py --prefix /opt/khala-network` to resolve the latest
GitHub release, verify its CLI version and the platform-specific `khala-link`
SHA-256 digest, then install both binaries. `--version X.Y.Z` selects a release
and `--dry-run` performs validation without writing. The caller must restart
services after an update.

Local validation completed:

- 20 bridge tests: actual MCP stdio round trip, authenticated HTTP discovery and
  tools, signed JWT validation, scope/owner isolation, message pagination,
  receipt binding, concurrent idempotent sends, persistent mappings, package
  contents and credential-bearing URL rejection.
- 11 native compatibility tests, including simulated process interruption
  boundaries, concurrent retries, legacy input migration, and a 31-day archive
  retention pass that preserves retry idempotency.
- 9 existing Khala local-roundtrip checks covering normal send, ACK, dedup,
  drain, expiry and presence.
- Plugin and bundled skill schema validation; Bash syntax and diff whitespace.

Runtime used here: Python 3.12, MCP SDK 1.29.1, PyJWT 2.13.0,
cryptography 46.0.0, Starlette 1.6.0, uvicorn 0.52.4. Two dependency deprecation
warnings occurred in Starlette's test client; no failing tests.

CI is configured for Python 3.11 and 3.12. On pushes, pull requests, and a daily
schedule it calls `GET https://api.github.com/repos/Dev-Jahn/khala-network/releases/latest`,
checks out the returned tag, restores `test/mailbox-compat.py` from upstream's
`dev` branch (release snapshot tags omit `test/`), and runs the bridge and
upstream compatibility tests against the release binaries. See the repository's
Actions tab for current remote results.

No production credentials were accessed, no production Khala messages were sent,
and no existing server configuration was modified. Deployment, real OAuth
authorization/refresh UX, Secure MCP Tunnel access and ChatGPT UI installation
still require the owner's actual server and connection configuration. The
included services, configs and packaging helper make those choices explicit.
