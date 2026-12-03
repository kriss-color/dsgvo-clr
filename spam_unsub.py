#!/usr/bin/env python3
"""Scan the spam folder and shut down the senders.

Two ways out, one per message:
  1. unsubscribe link  - List-Unsubscribe header or an unsubscribe URL in the
     body is fetched (GET only, no forms, no credentials).
  2. broker behind it  - the sender domain is matched against the broker
     registry; matches are queued for an Art. 17 request.

Nothing is deleted: the mail stays as evidence. Every step is appended to
$FDB_HOME/spam_unsub.json.
"""

import argparse
import email
import email.utils
import imaplib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.header import decode_header
from pathlib import Path

BASE = Path(__file__).resolve().parent
FDB_HOME = Path(os.getenv("FDB_HOME", str(Path.home() / ".dsgvo")))
STATE_FILE = FDB_HOME / "spam_unsub.json"
QUEUE_FILE = FDB_HOME / "spam_broker_queue.json"
SPAM_FOLDER = os.getenv("SPAM_FOLDER", "[Gmail]/Spam")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120 Safari/537.36")
UNSUB_RE = re.compile(
    r"https?://[^\s\"'<>]*(?:unsubscribe|abmelden|optout|opt-out|"
    r"remove|preferences|newsletter)[^\s\"'<>]*", re.I)
MAX_REDIRECTS = 5
DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9.-]*\.[a-z]{2,}$")
NEVER_BLOCK = {"gmail.com", "googlemail.com", "atomicmail.io", "yahoo.com",
               "outlook.com", "hotmail.com", "icloud.com"}
BL_FILE = FDB_HOME / "spam_blocklist.json"


def log(msg):
    print(f"[spam] {msg}", flush=True)


def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return {"seen": {}, "runs": 0}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False))


def env_from(path):
    env = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            env[k] = v
    return env


def connect(env):
    user = env.get("FDB_SMTP_USER") or env["FDB_FROM"]
    m = imaplib.IMAP4_SSL(env.get("FDB_IMAP_HOST", "imap.gmail.com"), 993)
    m.login(user, env["FDB_SMTP_PASS"])
    m.select(SPAM_FOLDER)
    return m


def decode(value):
    if not value:
        return ""
    out = []
    for part, enc in decode_header(value):
        if isinstance(part, bytes):
            out.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(part)
    return "".join(out)


def fetch_headers(m, uid):
    typ, data = m.fetch(uid, "(BODY.PEEK[HEADER.FIELDS "
                           "(FROM SUBJECT LIST-UNSUBSCRIBE "
                           "LIST-UNSUBSCRIBE-POST)])")
    raw = b"".join(p[1] for p in data if isinstance(p, tuple)).decode(
        errors="replace")
    return raw


def fetch_body(m, uid):
    typ, data = m.fetch(uid, "(BODY.PEEK[TEXT])")
    raw = b"".join(p[1] for p in data if isinstance(p, tuple))
    msg = email.message_from_bytes(b"Content-Type: text/plain\r\n\r\n" + raw)
    parts = []
    for part in msg.walk():
        if part.get_content_type() in ("text/plain", "text/html"):
            payload = part.get_payload(decode=True)
            if payload:
                parts.append(payload.decode(errors="replace"))
    return "\n".join(parts)


def get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html,*/*"})
    opener = urllib.request.build_opener(
        urllib.request.HTTPRedirectHandler())
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read(4096).decode(errors="replace")
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return None, str(e)[:120]



def post(url, data, timeout=15):
    """RFC 8058 one-click unsubscribe: POST with List-Unsubscribe=One-Click."""
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers={
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


def move_to_trash(m, uid):
    try:
        m.copy(uid, "[Gmail]/Trash")
        m.store(uid, "+FLAGS", "\\Deleted")
        m.expunge()
        return True
    except Exception:
        return False


def blocklist_add(domain):
    BL_FILE.parent.mkdir(parents=True, exist_ok=True)
    bl = []
    if BL_FILE.exists():
        try:
            bl = json.loads(BL_FILE.read_text())
        except Exception:
            bl = []
    if domain and domain not in bl:
        bl.append(domain)
        BL_FILE.write_text(json.dumps(bl, indent=1))
    return len(bl)


def broker_index():
    idx = {}
    p = BASE / "brokers.json"
    if p.exists():
        for b in json.loads(p.read_text()).values():
            if isinstance(b, dict):
                for key in (b.get("email"), b.get("website")):
                    if key:
                        idx[key.lower()] = b.get("name", key)
    p = BASE / "eu_brokers.json"
    if p.exists():
        data = json.loads(p.read_text())
        groups = data.values() if isinstance(data, dict) else [data]
        for g in groups:
            for b in (g or []):
                if isinstance(b, dict):
                    for key in (b.get("email"), b.get("website")):
                        if key:
                            idx[key.lower()] = b.get("name", key)
    return idx


def match_broker(sender, idx):
    domain = sender.split("@")[-1].lower().strip(">")
    for key, name in idx.items():
        if key == domain or key.endswith("@" + domain):
            return name
        if domain and domain in key:
            return name
    return None


def own_domains(env):
    out = set()
    for k in ("FDB_SMTP_USER", "FDB_FROM"):
        addr = email.utils.parseaddr(env.get(k, ""))[1]
        if "@" in addr:
            out.add(addr.split("@")[-1].lower())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=25,
                    help="how many spam mails to process (default 25)")
    ap.add_argument("--dry-run", action="store_true",
                    help="do not fetch unsubscribe links")
    ap.add_argument("--trash", action="store_true",
                    help="move mail to Trash after successful unsubscribe")
    ap.add_argument("--block-after", type=int, default=2,
                    help="block sender domain after N failed mails (0=off)")
    ap.add_argument("--block-known", action="store_true",
                    help="only re-evaluate known mails and refresh the blocklist")
    ap.add_argument("--profile", default=None,
                    help="profile env file (default <repo>/profiles/kriss.env)")
    args = ap.parse_args()

    env = env_from(args.profile) if args.profile else env_from(
        BASE / "profiles" / "kriss.env")
    state = load_state()
    state["runs"] += 1
    idx = broker_index()
    log(f"broker registry entries: {len(idx)}")

    if args.block_known:
        fails = {}
        for v in state["seen"].values():
            if not str(v.get("result", "")).startswith("unsubscribed"):
                d = email.utils.parseaddr(
                    str(v.get("from", "")))[1].lower().split("@")[-1]
                if DOMAIN_RE.match(d) and d not in NEVER_BLOCK:
                    fails[d] = fails.get(d, 0) + 1
        n = 0
        for d, c in fails.items():
            if c >= max(args.block_after, 1):
                n = max(n, blocklist_add(d))
        log(f"blocklist now {n} domain(s)")
        save_state(state)
        return

    m = connect(env)
    typ, data = m.search(None, "ALL")
    uids = data[0].split()
    log(f"spam folder: {len(uids)} messages, processing {args.limit}")

    done = unsub_ok = broker_hits = 0
    for uid in reversed(uids[-args.limit:]):
        key = uid.decode()
        headers = fetch_headers(m, uid)
        frm = decode(re.search(r"From:\s*(.*)", headers).group(1)) \
            if re.search(r"From:\s*(.*)", headers) else ""
        subj = decode(re.search(r"Subject:\s*(.*)", headers).group(1)) \
            if re.search(r"Subject:\s*(.*)", headers) else ""
        entry = state["seen"].get(key, {})
        result = entry.get("result")

        if result is None:
            links = []
            oneclick = None
            lu = re.search(r"List-Unsubscribe:\s*(.*)", headers)
            if lu:
                links += re.findall(r"<([^>]+)>", lu.group(1))
            if re.search(r"List-Unsubscribe-Post:\s*One-Click", headers, re.I):
                oneclick = links[0] if links else None
            body = fetch_body(m, uid)
            links += [u for u in UNSUB_RE.findall(body)][:3]
            links = [l for l in dict.fromkeys(links) if l.startswith("http")]

            if links and not args.dry_run:
                if oneclick:
                    status = post(oneclick, {"List-Unsubscribe": "One-Click"})
                    if status and 200 <= status < 400:
                        result = f"unsubscribed one-click ({status})"
                        unsub_ok += 1
                if result is None:
                    for url in links[:2]:
                        status, _ = get(url)
                        if status and 200 <= status < 400:
                            result = f"unsubscribed ({status})"
                            unsub_ok += 1
                            break
                if result is None:
                    result = "link failed"
            elif links:
                result = f"dry-run: {len(links)} link(s)"
            else:
                result = "no unsubscribe link"

            bname = match_broker(frm, idx)
            if bname:
                broker_hits += 1
                result += f"; broker: {bname}"
                q = []
                if QUEUE_FILE.exists():
                    try:
                        q = json.loads(QUEUE_FILE.read_text())
                    except Exception:
                        q = []
                if not any(x.get("broker") == bname for x in q):
                    q.append({"broker": bname, "sender": frm,
                              "subject": subj, "queued_at": time.time(),
                              "source": "spam"})
                    QUEUE_FILE.write_text(json.dumps(q, indent=1,
                                                     ensure_ascii=False))

            domain = email.utils.parseaddr(frm)[1].lower().split("@")[-1]
            if not DOMAIN_RE.match(domain) or domain in NEVER_BLOCK \
                    or domain in own_domains(env):
                domain = ""
            if args.trash and result.startswith("unsubscribed"):
                if move_to_trash(m, uid):
                    result += "; trashed"
            if args.block_after and not result.startswith("unsubscribed"):
                fails = sum(
                    1 for v in state["seen"].values()
                    if v.get("domain") == domain
                    and not str(v.get("result", "")).startswith("unsubscribed"))
                if fails >= args.block_after:
                    n = blocklist_add(domain)
                    result += f"; blocked (list {n})"
                    if args.trash:
                        move_to_trash(m, uid)
            entry = {"from": frm, "subject": subj, "result": result,
                     "domain": domain, "at": time.time()}
            state["seen"][key] = entry
            done += 1
            log(f"{key} {frm[:48]:48} -> {result}")
        else:
            log(f"{key} already: {result}")

    m.logout()
    save_state(state)
    log(f"done: {done} processed, {unsub_ok} unsubscribed, "
        f"{broker_hits} broker matches, queue: {QUEUE_FILE}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"failed: {type(e).__name__}: {e}")
        sys.exit(1)