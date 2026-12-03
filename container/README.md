# dsgvo.clr — container edition

GDPR data-broker removal as a container: Docker or Podman, Alpine Linux base,
non-root, one volume. Same engine as [`dsgvo-clr`](..), same limits.

## Quick start

```bash
cp .env.example .env          # DSGVO_API_KEY + mailbox credentials
chmod 600 .env

podman-compose -f compose.yaml up -d --build     # or: docker compose up -d --build

curl -s localhost:8000/status -H "x-api-key: $DSGVO_API_KEY"
podman logs -f dsgvo-clr
```

## Image

```dockerfile
FROM alpine:3.21
# python3 + pip, no compiler, no node
# runs as uid 10001 (dsgvo), /data is the state volume
```

Build alone:

```bash
podman build -t dsgvo-clr -f dsgvo-clr/Containerfile .
docker  build -t dsgvo-clr -f dsgvo-clr/Containerfile .
```

Run alone:

```bash
podman run -d --name dsgvo-clr --restart unless-stopped \
  -p 127.0.0.1:8000:8000 \
  --env-file .env \
  -v dsgvo-data:/data \
  dsgvo-clr
```

## Configuration

`.env` (see `.env.example`):

```ini
DSGVO_API_KEY=change-me
FDB_SMTP_USER=you@example.com
FDB_SMTP_PASS=your-app-password
FDB_SMTP_FALLBACK=1
FDB_DAILY_LIMIT=150
AUTO_LIMIT=25
TZ=Europe/Vienna
ATOMIC_MAIL_CREDENTIALS_DIR=/state/atomicmail
```

## Volumes

| Mount | Content |
|---|---|
| `dsgvo-data:/data` | `state.json`, `outbox/`, `logs/`, DSB evidence |
| `./atomicmail:/state/atomicmail` | JMAP credentials, optional |

## Operations

```bash
podman restart dsgvo-clr            # restart both children cleanly
podman exec dsgvo-clr ls /data/outbox
podman exec dsgvo-clr python3 /app/fuck_data_brokers.py auto --limit 5   # dry run
podman logs --tail 100 dsgvo-clr
```

## Limits

150 mails out, 150 replies in per day and profile. Weekly cleanup of broker
mail older than 7 days, refusal mail kept, private mail untouched. Max 7 DSB
complaints per person. No CAPTCHA bypass, no ID uploads.

## Update

```bash
git pull
podman-compose -f compose.yaml up -d --build
```