# Security Boundaries

This platform is for authorized internal phishing simulation and security awareness only.

## Credential-Collection Prohibition

Target-facing code and APIs must not collect, store, process, proxy, or transmit:

- Real passwords or passphrases
- MFA, OTP, TOTP, passcodes, recovery codes, or verification codes
- OAuth access tokens, refresh tokens, ID tokens, authorization codes, or bearer tokens
- Session cookies, session IDs, CSRF tokens, or browser cookies
- Banking, payment, seed phrase, private key, or personal secret data

The React target experience clears `input[type="password"]` and `[data-decoy-secret]` fields before sending an event. The backend accepts only safe event types and rejects sensitive metadata keys.

## Safe Target Events

Allowed target events are limited to:

- `email_opened`
- `email_clicked`
- `page_visited`
- `button_clicked`
- `simulated_form_submitted`
- `reported`
- `training_completed`

## Operational Controls

- Campaigns must be submitted and approved before sending.
- Targets must be imported with an explicit authorized-scope confirmation.
- Admin access uses local password plus TOTP MFA, or Microsoft Entra ID / Google Workspace OIDC.
- Admin sessions are JWT-backed and can be issued after successful OIDC authentication.
- Audit logs record admin login, logout, create/update, approval, send, import, export, webhook test, and retention purge actions.
- SIEM webhooks use HMAC-SHA256 signatures in `x-simulation-signature`.
- Retention controls purge expired campaign target/event data and archive campaigns.

## Production Hardening Checklist

- Replace `APP_SECRET_KEY` with a high-entropy secret.
- Change the bootstrap admin password immediately and enroll MFA.
- Set `SECURE_COOKIES=true` behind HTTPS.
- Restrict `ALLOWED_ADMIN_EMAILS` or `ALLOWED_ADMIN_DOMAINS`.
- Use a dedicated SMTP tenant/mailbox or Microsoft Graph application with least privilege.
- Put the frontend and backend behind TLS and an enterprise reverse proxy/WAF.
- Enable database backups, encryption at rest, and centralized audit log retention.
