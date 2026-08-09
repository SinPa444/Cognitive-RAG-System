# Security policy

## Supported version

Security fixes are applied to the current `main` branch and the latest tagged release.

## Reporting a vulnerability

Please **do not** open a public GitHub issue for a suspected vulnerability. Report it privately to the repository maintainer with:

- a clear description and affected component;
- reproduction steps or a minimal proof of concept;
- potential impact; and
- a suggested remediation if available.

The maintainer should acknowledge the report within seven days and coordinate a fix/disclosure timeline with the reporter.

## Deployment notes

Cognitive RAG is a reference implementation, not a turnkey multi-tenant SaaS security boundary. Before an internet-facing deployment:

1. Set `COGNITIVE_RAG_REQUIRE_USER_ID=true` and derive the user id from trusted JWT/OIDC middleware rather than accepting arbitrary client headers.
2. Set a high-entropy `COGNITIVE_RAG_API_KEY` or place the API behind a real identity-aware gateway.
3. Restrict `COGNITIVE_RAG_CORS_ORIGINS` to known frontends.
4. Keep `.env`, `data/`, Chroma persistence, SQLite databases, uploads, and provider keys out of source control and encrypted/backed up appropriately.
5. Run the container as a non-root user, patch dependencies regularly, and set network egress controls for RSS ingestion.
6. Keep `COGNITIVE_RAG_RSS_ALLOW_PRIVATE_HOSTS=false` outside isolated tests.
7. Scan uploaded files and apply reverse-proxy request-size/rate limits in addition to the application limits.

The service validates upload paths/extensions/sizes, uses ownership-scoped collections, protects optional API keys with constant-time comparison, and blocks common SSRF targets for RSS. These controls complement—not replace—authentication, authorization, malware scanning, network policy, and human review of model output.
