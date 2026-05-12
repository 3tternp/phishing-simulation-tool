# Safe Phishing Simulation Platform

Authorized internal phishing simulation and security awareness platform for defensive red-team training.

This project is designed around one strict safety rule: campaign targets must never submit real secrets to the platform. Simulated login pages record only safe interaction events such as page visited, button clicked, link clicked, report submitted, and training completed. Password-like fields are cleared in the browser before any event is sent, and the backend rejects sensitive metadata keys such as passwords, MFA codes, OAuth tokens, cookies, session IDs, and credentials.

## Features

- Campaign management with draft, approval, approved, running, and archived states
- Manual target entry and bulk CSV/XLSX target import
- Gmail-style, Facebook-style, and Outlook-style default awareness templates
- Safe landing page management with prank/awareness reveal defaults
- SMTP or Microsoft Graph email delivery through a Redis worker
- Dry-run delivery mode when email providers are not configured
- Link/open/report/training event tracking
- Per-target status dashboard for sent, clicked, reported, and awareness-completed status
- Status refresh every 1 hour while the dashboard is open, plus manual refresh
- PDF and CSV campaign reports
- SIEM/SOAR webhooks with HMAC-SHA256 signatures
- Admin RBAC, audit logging, rate limiting, input validation, and data retention controls
- Admin login using local password + TOTP MFA, Microsoft Entra ID OIDC, or Google Workspace OIDC
- First-login MFA QR setup and forced bootstrap password change

## Stack

- Frontend: React + Vite + Nginx
- Backend: FastAPI + SQLAlchemy
- Database: PostgreSQL
- Queue: Redis
- Worker: Python email sender for SMTP or Microsoft Graph
- Deployment: Docker Compose

## Run Locally

Start Docker Desktop first, then run:

```powershell
cd C:\Users\ASUS\Documents\Github\phishing-simulation-tool
copy .env.example .env
docker compose up --build
```

Open:

```text
http://127.0.0.1:8080
```

Backend health:

```text
http://127.0.0.1:18000/healthz
```

API docs:

```text
http://127.0.0.1:18000/docs
```

## Default Development Login

```text
Email: admin@example.test
Password: ChangeMe!123456
```

On first login:

1. Scan the MFA QR code with an authenticator app.
2. Enter the current 6-digit TOTP code.
3. Change the bootstrap password before accessing the dashboard.

## Campaign Workflow

1. Create or select an email template.
2. Create or select a safe landing page.
3. Create a campaign and attach the template and landing page.
4. Add targets manually or import CSV/XLSX targets.
5. Submit the campaign for approval.
6. Approve the campaign.
7. Click `Send campaign emails`.
8. Review target status, safe events, and reports.

Email sending is gated by approval. If SMTP and Graph are disabled, the worker runs in dry-run mode and records send events without external delivery.

## Target Import Format

CSV/XLSX files should use:

```csv
name,email,department
Alex Morgan,alex.morgan@example.com,Finance
Sam Lee,sam.lee@example.com,IT
```

Each manual or bulk target import requires confirmation that recipients are in an authorized internal training scope.

## Email Delivery Configuration

Use SMTP:

```env
SMTP_ENABLED=true
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=security-awareness@example.com
SMTP_PASSWORD=replace-me
SMTP_FROM_EMAIL=security-awareness@example.com
```

Use Microsoft Graph:

```env
GRAPH_ENABLED=true
GRAPH_TENANT_ID=<tenant-id>
GRAPH_CLIENT_ID=<client-id>
GRAPH_CLIENT_SECRET=<client-secret>
GRAPH_SENDER=security-awareness@example.com
```

Restart after editing `.env`:

```powershell
docker compose up -d backend worker frontend
```

## OIDC Admin Login

Microsoft Entra ID:

```env
ENTRA_ENABLED=true
ENTRA_TENANT_ID=<tenant-id>
ENTRA_CLIENT_ID=<client-id>
ENTRA_CLIENT_SECRET=<client-secret>
ALLOWED_ADMIN_DOMAINS=example.com
```

Google Workspace:

```env
GOOGLE_ENABLED=true
GOOGLE_CLIENT_ID=<client-id>
GOOGLE_CLIENT_SECRET=<client-secret>
ALLOWED_ADMIN_DOMAINS=example.com
```

Redirect URIs:

```text
http://localhost:18000/api/v1/auth/oidc/entra/callback
http://localhost:18000/api/v1/auth/oidc/google/callback
```

## Safety Contract

- Do not use this platform outside written authorization and an approved scope.
- Do not configure templates or landing pages to request real secrets.
- Target-facing APIs accept only safe events.
- Sensitive metadata fields are rejected recursively.
- Simulated password fields are cleared client-side before event submission.
- IP addresses are hashed before storage.
- Audit logs record admin authentication, content changes, approvals, imports, sends, exports, webhook tests, and retention purge actions.

See [SECURITY.md](SECURITY.md) for the hardening checklist.

## Useful Commands

```powershell
docker compose ps
docker compose logs -f backend
docker compose logs -f worker
docker compose logs -f frontend
docker compose down
```

## Repository Layout

```text
backend/     FastAPI backend, worker, models, routers, services
frontend/    React admin and target-facing UI
public/      Legacy zero-dependency prototype UI
data/        Legacy prototype local JSON data
server.js    Legacy zero-dependency Node prototype
```

The Dockerized React/FastAPI platform is the primary implementation.
