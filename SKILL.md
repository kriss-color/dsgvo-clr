---
name: dsgvo-clr
category: ops
version: 2.0.0
description: "Fully automated GDPR data-broker removal agent (synonym dsgvo.clr) in two editions from one codebase — bare-metal daemon and Alpine container (Docker/Podman). Covers 768 US brokers and 23 EU/UK controllers incl. Austrian KSV1870, CRIF Austria, AZ Direct. Sends Art. 17/21 letters, polls and classifies broker replies, escalates refusals to the Austrian DSB, cleans up broker mail, 150 mails out / 150 replies in per day. No cloud, no CAPTCHA bypass. Use for GDPR/UK GDPR erasure, data-broker opt-out, people-search removal, DPA escalation, or a self-updating container deployment."
---

# dsgvo.clr — Data Broker Removal Agent

Autonomous, reboot-safe, no-cloud agent that removes a person's data from
data brokers under the GDPR. Runs 24/7 without user intervention.

## What it does

1. **Generate** — `fuck_data_brokers.py auto --limit 5` fetches the broker
   registry (California, Oregon, Texas + custom EU/UK lists) and writes the
   next deletion/objection letters (Art. 17 + Art. 21 GDPR).
2. **Send** — each `.eml` draft goes out via the Atomic Mail JMAP MCP server
   (`mcp.atomicmail.ai`) or, when Atomic Mail is unavailable/suspended, via
   Gmail SMTP (`smtp.gmail.com:587`, app password).
3. **Poll** — broker replies are read (JMAP or Gmail IMAP), classified
   (done / no_record / acknowledged / refused / answered / wants_id /
   wants_details) and answered or escalated automatically.
4. **Escalate** — after a second refusal a Final Notice (7 days) goes out;
   when the deadline passes, a German complaint is filed with the Austrian
   Data Protection Authority (`dsb@dsb.gv.at`), max 7 per person and only for
   brokers that plausibly hold data (`wants_details` / `wants_id`).
5. **Clean up** — processed broker mail is deleted weekly; refused-case mail
   is kept as DSB evidence; private mail is never touched.

## Architecture

| Component | Path / Port |
|---|---|
| API (FastAPI) | `app.py` → `127.0.0.1:8000` (key `DSGVO_API_KEY`) |
| Autopilot (per person) | `autopilot.py` → `run-autopilot.sh` |
| Session keeper (Atomic Mail only) | `session_keeper.py` (PoW, parallel) |
| MCP client | `mcp_client.py` → `https://mcp.atomicmail.ai/mcp` |
| DSB filer | `dsb_complaint.py` |
| Mail cleanup | `cleanup_mail.py` (weekly, broker mail only) |
| Broker data | `brokers.json`, `eu_brokers.json` |
| State | `$FDB_HOME/state.json` |
| Launcher | `launch-detached.sh` (setsid nohup, PPID 1) |
| Boot | OpenRC `data-broker-agent` (`/etc/init.d/data-broker-agent`) |

## Profiles

One profile = one person = one state dir. All run detached (PPID 1) and start
on boot via OpenRC.

| Person | From | State dir | Daily limit |
|---|---|---|---|
| `<name>` | `<email>` | `~/.dsgvo` | 100 |
| `<name>` | `<email>` | `~/.dsgvo-<name>` | 100 |

Keep the total under the mailbox provider's daily send limit (Gmail: 500/day).
Pacing: 1 mail / ~130 s, burst 5 → 120 s pause.

## Operations

```bash
# Status
curl -s http://127.0.0.1:8000/status -H "x-api-key: $DSGVO_API_KEY"
tail -f "$DSGVO_HOME/logs/autopilot.log"

# Restart all (detached)
/bin/sh "$DSGVO_HOME/launch-detached.sh"

# Add a person
export FDB_HOME=~/.dsgvo-newperson
printf 'Name\nemail\n-\nCity\nRegion\nCountry\n5\n' | python3 fuck_data_brokers.py setup
python3 fuck_data_brokers.py auto --limit 10
# copy run-autopilot.sh, adjust FDB_HOME/FDB_FROM/FDB_DAILY_LIMIT

# Add EU/UK brokers
python3 add_eu_brokers.py "$FDB_HOME"
python3 add_eu_forms.py "$FDB_HOME"

# DSB complaints (dry-run)
DSB_DRY_RUN=1 FDB_HOME=... python3 dsb_complaint.py

# Mail cleanup (dry-run)
CLEANUP_DRY_RUN=1 FDB_HOME=... FDB_SMTP_USER=... FDB_SMTP_PASS=... python3 cleanup_mail.py

# OpenRC
rc-service data-broker-agent status
rc-service data-broker-agent restart
```

## Rules

- **No costs** — only free models / free tiers; no paid APIs.
- **Local only** — all data stays on the device; nothing is uploaded.
- **No CAPTCHA bypass, no ID photos** — the agent never solves CAPTCHAs and
  never sends government IDs.
- **Max 7 DSB complaints per person**, only data-plausible refusals.
- **Pacing** — never burst; 1 mail / ~130 s, daily cap 100/person.
- **Keep evidence** — refused/final-notice mail is retained for the DSB.
- **Secrets stay in the environment** — `FDB_SMTP_PASS`, `DSGVO_API_KEY` and
  Atomic Mail credentials are never committed.

## Troubleshooting

- **Atomic Mail 401 / suspended** — `.ai` inboxes get suspended under load;
  switch the profile to Gmail SMTP (`FDB_SMTP_FALLBACK=1`).
- **Gmail 429** — daily limit reached; the autopilot pauses until 01:00 CET.
- **PoW timeout** — `session_keeper.py` retries; difficulty 10 on 2 cores is
  ~50–75% per 180 s window.
- **DSB not filing** — check `notice_due` (7 days after Final Notice) and
  `wants_details`/`wants_id` in the request answers.