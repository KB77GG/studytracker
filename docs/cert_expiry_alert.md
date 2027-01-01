# Certificate Expiry Alert

`scripts/cert_expiry_alert.py` checks the public TLS certificate for one
hostname per run and sends email when the remaining lifetime is below a
configured threshold. The default hostname is `studytracker.xin`.

The script is intentionally independent of the Flask app and uses only the
Python standard library.

## Production check on 2027-01-01

The archive and service journal show a successful main site renewal on
**2026-12-17**. Certbot started at 17:09:20 and finished successfully at
17:13:02 Beijing time. The archive contains `cert7.pem` and `fullchain7.pem`
dated 17:13 that day.

Each public endpoint presented its own certificate. Both hostname and
trust checks passed.

| Hostname | Certificate expires (UTC) | HTTPS check |
| --- | --- | --- |
| `studytracker.xin` | 2027-03-17 08:14:25 | Login form returned 200 |
| `desk.studytracker.xin` | 2027-03-31 23:25:55 | Expected 503 with `desk is not open yet` |

Certbot issued the desktop certificate after a successful webroot dry run.
A separate `certbot renew --cert-name desk.studytracker.xin --dry-run`
also succeeded according to both Certbot's output and its log. The outer
timer returned 124 after a randomized delay of about 470 seconds. Allow
for this delay when scheduling checks. The desktop site serves only the
maintenance response over HTTPS.

A read-only check of the desktop renewal file confirmed
`authenticator = webroot` and
`renew_hook = /usr/sbin/nginx -t && /usr/bin/systemctl reload nginx`.
The hook checks the configuration before reloading nginx. This check
verified the saved command without running it.

The certificate listing still fails. On both 2026-05-26 and 2027-01-01,
`certbot certificates` reported an invalid renewal configuration and
skipped the entry. The January command exited with status 0 despite this error.

```text
'cryptography.hazmat.bindings._rust.openssl.rsa.RSA' object has no attribute 'verifier'
```

The January check found `certbot` and `python3-certbot` at
`1.21.0-1build1`, `python3-acme` at `1.21.0-1ubuntu0.1`, and system Python
loading `cryptography` 46.0.7 and `pyOpenSSL` 26.0.0. No packages were
changed. The May check recorded an earlier certificate expiring on
2026-07-19 at 05:20:30 UTC. The December renewal succeeded despite the listing
error.

For each renewal, compare the service journal, archived certificate and
public expiry date. An active timer alone cannot confirm successful
renewal. No renewal test was run against the main site during this check.

## Configuration

Keep mail credentials in the server's private `.env.alerts` file. Set
`SMTP_USER`, `SMTP_PASS` and `ALERT_TO` there. The default mail server is
`smtp.163.com` on port 465. Override `SMTP_HOST` and `SMTP_PORT` as needed.
Use `ALERT_DOMAIN` to select the host and `ALERT_THRESHOLD_DAYS` to set the
warning period. Allow at least 30 days to investigate a missed renewal.

## Manual Checks

Inspect the certificates on disk, the desktop renewal settings and recent runs.

```bash
openssl x509 -noout -subject -dates -in /etc/letsencrypt/live/studytracker.xin/fullchain.pem
openssl x509 -noout -subject -dates -in /etc/letsencrypt/live/desk.studytracker.xin/fullchain.pem
grep -E '^(authenticator|renew_hook)' /etc/letsencrypt/renewal/desk.studytracker.xin.conf
journalctl -u certbot.service --since "7 days ago" --no-pager
```

Check each hostname from a client without sending email. The existing
main site alert does not automatically monitor the desktop hostname.

```bash
cd /root/apps/studytracker
/usr/bin/python3 scripts/cert_expiry_alert.py --check --domain studytracker.xin
/usr/bin/python3 scripts/cert_expiry_alert.py --check --domain desk.studytracker.xin
```

The following test sends a real message to the configured recipient.

```bash
cd /root/apps/studytracker
/usr/bin/python3 scripts/cert_expiry_alert.py --test
```

## Optional Systemd Installation

Confirm `.env.alerts` is present and the status check works before installing
the alert service and timer. Expiry monitoring runs independently of Certbot.

```bash
sudo install -m 644 ops/systemd/cert-expiry-alert.service /etc/systemd/system/
sudo install -m 644 ops/systemd/cert-expiry-alert.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cert-expiry-alert.timer
```

Inspect the timer and alert logs.

```bash
systemctl list-timers --all | grep cert-expiry-alert
journalctl -u cert-expiry-alert.service --since "7 days ago"
```
