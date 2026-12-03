"""Clean up Gmail broker mail only (UID-based).

Deletes:
  - sent broker letters older than KEEP_DAYS (subject contains 'req-')
  - received broker replies already processed (Message-ID in state['read'])
Keeps refused/complained cases (DSB evidence).
Dry-run by default: CLEANUP_DRY_RUN=0 to delete.
"""

import os
import re
import imaplib
import email
import json
import time
from email import policy
from pathlib import Path

FDB_HOME = Path(os.getenv("FDB_HOME", str(Path.home() / ".fuck_data_brokers")))
STATE = FDB_HOME / "state.json"

USER = os.getenv("FDB_SMTP_USER", "")
PASS = os.getenv("FDB_SMTP_PASS", "").replace(" ", "")
FROM = os.getenv("FDB_FROM", "") or USER
DRY = os.getenv("CLEANUP_DRY_RUN", "1") != "0"
KEEP_DAYS = int(os.getenv("CLEANUP_KEEP_DAYS", "7"))
IMAP_HOST = os.getenv("FDB_IMAP_HOST", "imap.gmail.com")
LIMIT = int(os.getenv("CLEANUP_LIMIT", "300"))


def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] cleanup: {msg}", flush=True)


def load_state():
    return json.load(open(STATE))


def refused_refs(state):
    return {r["ref"] for r in state.get("requests", {}).values()
            if r.get("state") in ("refused", "complained")}


def find_folder(M, *names):
    typ, folders = M.list()
    for f in folders or []:
        line = f.decode(errors="replace")
        for n in names:
            if n.lower() in line.lower():
                return line.split(' "/" ')[-1].strip('"')
    return None


def fetch_headers(M, criteria, limit=LIMIT):
    typ, data = M.uid("SEARCH", *criteria)
    uids = data[0].split()[:limit]
    out = []
    for i in range(0, len(uids), 100):
        chunk = uids[i:i+100]
        typ, msg_data = M.uid("FETCH", b",".join(chunk), "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID SUBJECT FROM)])")
        for p in msg_data:
            if isinstance(p, tuple):
                m = email.message_from_bytes(p[1], policy=policy.default)
                mm = re.search(rb"UID (\d+)", p[0])
                uid = mm.group(1) if mm else p[0]
                out.append((uid,
                            m.get("Message-ID", "").strip("<>"),
                            m.get("Subject", "")))
    return out


def delete_uids(M, uids):
    for uid in uids:
        try:
            M.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
        except Exception as e:
            log(f"  store failed for {uid!r}: {e}")
            raise
    M.expunge()


def main():
    if not USER or not PASS:
        log("no IMAP credentials")
        return
    state = load_state()
    read_ids = {x.strip("<>") for x in state.get("read", [])}
    keep = refused_refs(state)
    log(f"mode={'DRY-RUN' if DRY else 'DELETE'} keep_days={KEEP_DAYS} from={FROM}")

    M = imaplib.IMAP4_SSL(IMAP_HOST, 993)
    M.login(USER, PASS)

    sent_folder = find_folder(M, "Sent", "Gesendet")
    sent_uids = []
    if sent_folder:
        M.select(f'"{sent_folder}"', readonly=True)
        cutoff = time.strftime("%d-%b-%Y", time.localtime(time.time() - KEEP_DAYS * 86400))
        for uid, mid, subj in fetch_headers(M, ("BEFORE", cutoff, "FROM", f'"{FROM}"', "SUBJECT", '"req-"')):
            sent_uids.append(uid)
            if len(sent_uids) <= 3:
                log(f"  sent: {subj[:70]}")
    log(f"sent broker mail to delete: {len(sent_uids)}")

    M.select('"INBOX"', readonly=True)
    inbox_uids = []
    for uid, mid, subj in fetch_headers(M, ("SUBJECT", '"req-"')):
        if mid not in read_ids:
            continue
        if any(ref in subj for ref in keep):
            continue
        inbox_uids.append(uid)
        if len(inbox_uids) <= 3:
            log(f"  inbox: {subj[:70]}")
    log(f"received broker mail to delete: {len(inbox_uids)}")
    M.logout()

    total = len(sent_uids) + len(inbox_uids)
    if DRY:
        log(f"DRY-RUN: {total} candidates, nothing deleted")
        return

    M = imaplib.IMAP4_SSL(IMAP_HOST, 993)
    M.login(USER, PASS)
    if sent_folder and sent_uids:
        M.select(f'"{sent_folder}"')
        delete_uids(M, sent_uids)
    if inbox_uids:
        M.select('"INBOX"')
        delete_uids(M, inbox_uids)
    M.logout()
    log(f"deleted {total} broker mail(s)")


if __name__ == "__main__":
    main()