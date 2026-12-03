# dsgvo.clr — 24/7 autonomous GDPR data-broker removal

**Your data out of the registers. Automatically, every night.**

An agent skill plus the daemon it drives: it writes GDPR Art. 17/21 letters,
sends them from the person's own mailbox, reads and classifies broker replies,
escalates refusals to the Austrian DSB, and cleans up broker mail. Runs
detached (PPID 1), survives reboot, needs no cloud.

| | |
|---|---|
| **768** | US brokers in the registry |
| **23** | EU/UK controllers, 3 of them Austrian |
| **150 / 150** | mails out + replies in per day and profile |
| **0 €** | no API, no subscription, no vendor |

Skill name: `dsgvo-clr` (synonym `dsgvo.clr`).

→ **[Full setup guide (ANLEITUNG.md)](ANLEITUNG.md)** · [Landing page](docs/index.html) ·
[Skill on skills-hub](https://skills-hub.ai/skills/dsgvo-clr)

## Editions

| Edition | Runtime | State | Start |
|---|---|---|---|
| **bare metal** (repo root) | host, OpenRC/setsid | `~/.dsgvo` | `./launch-detached.sh` |
| **container** ([`container/`](container)) | Alpine latest, non-root uid 10001 | volume `/data` | `podman-compose -f compose.yaml up -d --build` |

Both share one engine and the same limits (150 out / 150 in per day, weekly
cleanup, max 7 DSB complaints). The image is built from the repo root, so
there is exactly one codebase.

Update (pull + rebuild/restart, either edition):

```bash
./update.sh
```

## Why

Paid removal services mostly file the same free opt-out forms and charge rent
because brokers re-scrape. This exercises the person's own statutory rights,
keeps an evidence trail a regulator can use, and repeats on a clock.

## Coverage

| Region | Registry | Entries |
|---|---|---|
| US (CA/OR/TX + custom) | `brokers.json` | 768 unique |
| DACH | `eu_brokers.json` → `dach` | 9 — incl. AT: KSV1870, CRIF Austria, AZ Direct Austria |
| EU | `eu_brokers.json` → `eu` | 11 |
| UK | `eu_brokers.json` → `uk` | 3 |

Austrian controllers are first-class: letters go out in German and refusals
escalate to the Austrian DSB (`dsb@dsb.gv.at`).

## Install

```bash
git clone https://github.com/<owner>/dsgvo-clr
cd dsgvo-clr
cp .env.example .env      # fill in FDB_SMTP_USER / FDB_SMTP_PASS / DSGVO_API_KEY
python3 -m pip install -r requirements.txt
python3 fuck_data_brokers.py setup          # one-time, per person
python3 fuck_data_brokers.py auto --limit 5 # writes the next letters
/bin/sh ./launch-detached.sh                # 24/7, detached
```

For an agent host, point the skill loader at this directory (the `SKILL.md`
frontmatter is the trigger description), then ask the agent to "run dsgvo.clr".

## Services

| Service | Script | Log |
|---|---|---|
| API | `start.sh` → uvicorn | `logs/api.log` |
| Session keeper | `run-keeper.sh` → `session_keeper.py` | `logs/keeper.log` |
| Autopilot | `run-autopilot.sh` → `autopilot.py` | `logs/autopilot.log` |

## Configuration

Everything personal lives in the environment or in `$FDB_HOME` (default
`~/.dsgvo`), never in the repo.

| Variable | Meaning |
|---|---|
| `FDB_HOME` | state dir (`state.json`, `outbox/`, `logs/`) |
| `FDB_FROM` | sender address for this profile |
| `FDB_SMTP_USER` / `FDB_SMTP_PASS` | Gmail SMTP + app password (fallback path) |
| `FDB_SMTP_FALLBACK` | `1` → use SMTP when Atomic Mail is down |
| `FDB_DAILY_LIMIT` | per-profile daily send cap (default 100) |
| `ATOMIC_MAIL_CREDENTIALS_DIR` | JMAP credential dir |
| `DSGVO_API_KEY` | localhost API key |
| `DSGVO_HOME` | repo checkout path |
| `DSB_DRY_RUN` / `CLEANUP_DRY_RUN` | `1` → never send/delete |

## Hard rules

- No CAPTCHA solving, no CAPTCHA bypass, no ID uploads, ever.
- No paid APIs; local data only.
- Max 7 DSB complaints per person, only for data-plausible refusals.
- Pace: 1 mail / ~130 s, daily cap per profile.
- Refused-case mail is retained as DSB evidence; private mail is untouched.

## Layout

```
app.py                 FastAPI status/control API (127.0.0.1:8000)
autopilot.py           per-person loop: generate → send → poll → escalate
fuck_data_brokers.py   CLI: setup / auto / send / inbox / letters
mcp_client.py          Atomic Mail JMAP client
session_keeper.py      proof-of-work session keeper
dsb_complaint.py       DSB complaint filer (German)
cleanup_mail.py        weekly broker-mail cleanup
form_auto.py           best-effort form filler (no CAPTCHA)
brokers.json           US registry (CA/OR/TX + custom), 768 unique
eu_brokers.json        EU/UK controllers: dach 9 (AT/DE), eu 11, uk 3
add_eu_brokers.py      extend the EU list
add_eu_forms.py        add EU web-form flows
launch-detached.sh     setsid nohup launcher (PPID 1, dsgvo-clr edition)
dsgvo-clr/             container edition: Containerfile, entrypoint, SKILL.md
compose.yaml           Docker Compose / podman-compose service
```

## License

MIT — see `LICENSE`. Broker registry data is factual; personal data is never
part of this repo.