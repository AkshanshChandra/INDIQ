# Security Policy

## Reporting a vulnerability
Please **do not** open a public issue. Use GitHub's private vulnerability reporting ("Report a vulnerability" under the Security tab) for this repository. Include steps to reproduce, the affected version or commit, and its impact. We aim to acknowledge reports within 3 working days and to fix critical issues within 14 days.

## Scope
In scope: the API, ingestion workers (SSRF, XML/CSV parsing, uploads), authentication of management endpoints, the web frontend (XSS, CSP), and container configuration.
Out of scope: the accuracy of upstream government data (report that to the publisher, or open an ordinary issue if CivicPulse misrepresents it), and denial of service by sheer request volume.

## Supported versions
Only the latest `main` is supported while CivicPulse is pre-1.0.

## Hardening summary
See [docs/operations.md](docs/operations.md#security-notes).
