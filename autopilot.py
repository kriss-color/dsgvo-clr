import os
import re
import time
import json
import random
import email
import smtplib
from email import policy
from email.message import EmailMessage
from pathlib import Path
import subprocess

import mcp_client

BASE = Path(__file__).resolve().parent
AGENT = BASE / "fuck_data_brokers.py"
FDB_HOME = Path(os.getenv("FDB_HOME", str(Path.home() / ".fuck_data_brokers")))
OUTBOX = FDB_HOME / "outbox"
COUNTER = FDB_HOME / "send_counter.json"

SEND_INTERVAL = 120
JITTER = 25
DAILY_LIMIT = int(os.getenv("FDB_DAILY_LIMIT", "150"))
DEFAULT_RETRY = 70

SMTP_USER = os.getenv("FDB_SMTP_USER", "")
SMTP_FROM = os.getenv("FDB_FROM", "") or SMTP_USER
SMTP_PASS = os.getenv("FDB_SMTP_PASS", "").replace(" ", "")
SMTP_HOST = os.getenv("FDB_SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("FDB_SMTP_PORT", "587"))
SMTP_FALLBACK = os.getenv("FDB_SMTP_FALLBACK", "") == "1"

def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

def cred_dirs():
    raw = os.getenv("FDB_CRED_DIRS") or os.getenv("ATOMIC_MAIL_CREDENTIALS_DIR", "")
    return [d for d in raw.split(":") if d]

def load_counter():
    try:
        d = json.loads(COUNTER.read_text())
        if d.get("date") == time.strftime("%Y-%m-%d"):
            return int(d.get("count", 0))
    except Exception:
        pass
    return 0

def save_counter(count):
    COUNTER.parent.mkdir(parents=True, exist_ok=True)
    COUNTER.write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "count": count}))

CLEANUP_FILE = FDB_HOME / "cleanup_state.json"
CLEANUP_INTERVAL = 7 * 86400

def maybe_cleanup():
    last = 0
    try:
        last = json.load(open(CLEANUP_FILE)).get("last", 0)
    except Exception:
        pass
    if time.time() - last < CLEANUP_INTERVAL:
        return
    log("Running weekly mailbox cleanup...")
    try:
        r = subprocess.run(
            ["python3", str(BASE / "cleanup_mail.py")],
            capture_output=True, text=True, timeout=300
        )
        for line in r.stdout.strip().splitlines():
            log(f"  cleanup: {line}")
    except Exception as e:
        log(f"  cleanup failed: {e}")
    json.dump({"last": time.time()}, open(CLEANUP_FILE, "w"))

def run_agent(args, timeout=600):
    return subprocess.run(
        ["python3", str(AGENT)] + args,
        capture_output=True, text=True, timeout=timeout
    )

def active_keys(dirs):
    keys = []
    for d in dirs:
        try:
            k = mcp_client.load_api_key(d)
        except Exception:
            continue
        if mcp_client.is_active(k):
            keys.append(k)
            log(f"  Inbox active: {d}")
        else:
            log(f"  Inbox inactive: {d}")
    return keys

def smtp_send(to, subject, body):
    msg = EmailMessage()
    msg["From"] = SMTP_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as s:
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)

def send_pending(keys):
    use_smtp = SMTP_FALLBACK and SMTP_USER and SMTP_PASS
    if not keys and not use_smtp:
        log("  No active inboxes and no SMTP fallback; skipping sends.")
        return 0

    mode = "SMTP" if use_smtp else "MCP"
    log(f"  Transport: {mode}")

    sent_count = 0
    sent_today = load_counter()
    if sent_today >= DAILY_LIMIT:
        log(f"  Daily limit {DAILY_LIMIT} already reached; not sending.")
        return 0

    idx = 0
    for eml in sorted(OUTBOX.glob("*.eml")):
        if sent_today >= DAILY_LIMIT:
            log(f"  Daily limit {DAILY_LIMIT} reached; stopping sends.")
            break
        if not keys and not use_smtp:
            log("  All transports gone; stopping sends.")
            break

        match = re.search(r"req-[0-9a-f]{8}", eml.name)
        if not match:
            continue
        ref = match.group(0)

        try:
            msg = email.message_from_bytes(eml.read_bytes(), policy=policy.default)
            to = msg.get("To", "")
            subject = msg.get("Subject", "")
            part = msg.get_body(("plain",))
            body = part.get_content() if part else ""
        except Exception as e:
            log(f"  Skipping {eml.name}: {e}")
            continue

        if not to or not body:
            log(f"  Skipping {eml.name}: missing To or body")
            continue

        success = False
        if use_smtp:
            try:
                smtp_send(to, subject, body)
                success = True
            except Exception as e:
                log(f"  SMTP failed {ref}: {str(e)[:200]}")
                time.sleep(30)
        else:
            attempts = 0
            while keys and attempts < len(keys) * 2:
                attempts += 1
                key = keys[idx % len(keys)]
                try:
                    mcp_client.send_email(key, to, subject, body)
                    success = True
                    idx += 1
                    break
                except Exception as e:
                    text = str(e)
                    if "401" in text or "invalid_token" in text or "not active" in text:
                        log(f"  Inbox {key[:8]}… inactive; removing.")
                        keys.remove(key)
                        continue
                    if "429" in text or "rate_limited" in text or "Retry after" in text:
                        m = re.search(r"Retry after (\d+)s", text)
                        delay = int(m.group(1)) + 5 if m else DEFAULT_RETRY
                        if delay > 300:
                            log(f"  Long rate limit ({delay}s) on {ref}; ending cycle.")
                            return sent_count
                        log(f"  Rate limited on {ref}; sleeping {delay}s.")
                        time.sleep(delay)
                        idx += 1
                        continue
                    log(f"  Failed {ref}: {text[:200]}")
                    break

        if success:
            run_agent(["sent", ref])
            eml.unlink(missing_ok=True)
            sent_count += 1
            sent_today += 1
            save_counter(sent_today)
            log(f"  Sent {ref} -> {to} ({sent_today}/{DAILY_LIMIT} today)")
            if sent_today < DAILY_LIMIT:
                delay = SEND_INTERVAL + random.randint(0, JITTER)
                log(f"  Pacing: sleeping {delay}s before next send.")
                time.sleep(delay)
        else:
            break

    return sent_count

def process_replies(keys):
    outputs = []
    if SMTP_FALLBACK and SMTP_USER and SMTP_PASS:
        env = {**os.environ, "FDB_IMAP_HOST": os.getenv("FDB_IMAP_HOST", "imap.gmail.com"),
               "FDB_SMTP_USER": SMTP_USER, "FDB_SMTP_PASS": SMTP_PASS}
        result = subprocess.run(
            ["python3", str(AGENT), "inbox"],
            capture_output=True, text=True, timeout=180, env=env
        )
        outputs.append(result.stdout.strip())
    for key in keys:
        result = subprocess.run(
            ["python3", str(BASE / "poller.py")],
            capture_output=True, text=True, timeout=180,
            env={**os.environ, "FDB_MCP_KEY": key},
        )
        outputs.append(result.stdout.strip())
    return "\n".join(outputs)

def main():
    dirs = cred_dirs()
    log(f"Autopilot started ({len(dirs)} inbox dir(s), SMTP fallback={SMTP_FALLBACK}).")
    while True:
        log("=== Cycle start ===")
        maybe_cleanup()
        sent_today = load_counter()

        if sent_today >= DAILY_LIMIT:
            log(f"Daily limit reached ({sent_today}/{DAILY_LIMIT}); skipping generation and sends.")
            keys = []
        else:
            log("Checking inboxes...")
            keys = active_keys(dirs)

            log("Running agent auto...")
            try:
                auto_result = run_agent(["auto", "--limit", "5"])
                for line in auto_result.stdout.strip().splitlines():
                    log(f"  auto: {line}")
            except Exception as e:
                log(f"  auto failed: {e}")

            log("Sending pending drafts...")
            try:
                count = send_pending(keys)
                log(f"  Sent {count} draft(s) this cycle.")
            except Exception as e:
                log(f"  Send failed: {e}")

        log("Filing DSB complaints if due...")
        try:
            dres = subprocess.run(
                ["python3", str(BASE / "dsb_complaint.py")],
                capture_output=True, text=True, timeout=300
            )
            for line in dres.stdout.strip().splitlines():
                log(f"  dsb: {line}")
        except Exception as e:
            log(f"  dsb failed: {e}")

        log("Polling for replies...")
        try:
            reply_output = process_replies(keys)
            for line in reply_output.splitlines():
                log(f"  poller: {line}")
        except Exception as e:
            log(f"  Poller failed: {e}")

        log("=== Cycle end. Sleeping 10 minutes. ===")
        time.sleep(600)

if __name__ == "__main__":
    main()
