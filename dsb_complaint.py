"""File at most 7 DSB complaints, only for brokers that plausibly hold data.

Criteria:
  - state == 'refused'
  - 'final_notice' already sent and notice_due passed
  - refusal reason indicates data exists: 'wants_details' or 'wants_id'
  - not already complained
  - max 7 total (tracked via 'complained' answers)
"""

import os
import json
import time
import smtplib
from email.message import EmailMessage
from pathlib import Path

BASE = Path(__file__).resolve().parent
FDB_HOME = Path(os.getenv("FDB_HOME", str(Path.home() / ".fuck_data_brokers")))
STATE = FDB_HOME / "state.json"

SMTP_USER = os.getenv("FDB_SMTP_USER", "")
SMTP_FROM = os.getenv("FDB_FROM", "") or SMTP_USER
SMTP_PASS = os.getenv("FDB_SMTP_PASS", "").replace(" ", "")
SMTP_HOST = os.getenv("FDB_SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("FDB_SMTP_PORT", "587"))

DSB_EMAIL = "dsb@dsb.gv.at"
MAX_DSB = 7
DATA_REASONS = {"wants_details", "wants_id"}

DRY = os.getenv("DSB_DRY_RUN", "") == "1"


def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] dsb: {msg}", flush=True)


def load_state():
    return json.load(open(STATE))


def save_state(state):
    json.dump(state, open(STATE, "w"), indent=1, ensure_ascii=False)


def fmt_date(ts):
    try:
        return time.strftime("%d.%m.%Y", time.localtime(ts))
    except Exception:
        return "unbekannt"


def complaint_text(profile, broker, req):
    name = profile.get("name", "")
    email = profile.get("email", "")
    city = ", ".join(p for p in (profile.get("city"), profile.get("region"), profile.get("country")) if p)
    bname = broker.get("name", "")
    bmail = broker.get("email", "")
    bsite = broker.get("website", "")
    ref = req["ref"]
    sent = fmt_date(req.get("sent_at", 0))
    return f"""An die Österreichische Datenschutzbehörde
Barichgasse 40-42, 1030 Wien
dsb@dsb.gv.at

Betreff: Beschwerde nach Art. 77 DSGVO gegen {bname} (Referenz {ref})

Sehr geehrte Damen und Herren,

hiermit erhebe ich Beschwerde gegen den Verantwortlichen {bname}
(Website: {bsite}, E-Mail: {bmail}).

Sachverhalt:
Ich habe am {sent} einen Antrag auf Löschung meiner personenbezogenen Daten
nach Art. 17 DSGVO sowie einen Widerspruch gegen die Verarbeitung nach
Art. 21 DSGVO gestellt (Referenz: {ref}).

Der Verantwortliche hat die Löschung verweigert bzw. nicht durchgeführt
und stattdessen weitere Angaben bzw. einen Identitätsnachweis verlangt.
Eine Kopie meines Antrags und der Antwort liegt bei.

Begehren:
Ich beantrage, die Rechtsverletzung festzustellen und den Verantwortlichen
zur Löschung meiner personenbezogenen Daten zu verpflichten.

Name: {name}
E-Mail: {email}
Ort: {city}

Mit freundlichen Grüßen
{name}
"""


def send_complaint(profile, broker, req):
    body = complaint_text(profile, broker, req)
    msg = EmailMessage()
    msg["From"] = SMTP_FROM
    msg["To"] = DSB_EMAIL
    msg["Subject"] = f"Beschwerde Art. 77 DSGVO gegen {broker.get('name','')} [{req['ref']}]"
    msg.set_content(body)
    if DRY:
        log(f"DRY-RUN would send to {DSB_EMAIL}: {msg['Subject']}")
        return
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=60) as s:
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)


def main():
    if not DRY and (not SMTP_USER or not SMTP_PASS):
        log("no SMTP credentials; skipping")
        return
    state = load_state()
    profile = state.get("profile", {})
    reqs = state.get("requests", {})
    now = time.time()

    filed = sum(1 for r in reqs.values() if "complained" in r.get("answers", []))
    remaining = MAX_DSB - filed
    if remaining <= 0:
        log(f"max {MAX_DSB} DSB complaints already filed; nothing to do")
        return

    candidates = []
    for r in reqs.values():
        if r.get("state") != "refused":
            continue
        answers = set(r.get("answers", []))
        if "final_notice" not in answers or "complained" in answers:
            continue
        if r.get("notice_due", 0) >= now:
            continue
        if not (answers & DATA_REASONS):
            continue
        candidates.append(r)

    if not candidates:
        log("no data-plausible refusals past deadline")
        return

    sent = 0
    for req in candidates[:remaining]:
        broker = state["brokers"].get(req["broker"], {})
        try:
            send_complaint(profile, broker, req)
            req.setdefault("answers", []).append("complained")
            req["state"] = "complained"
            log(f"filed {req['ref']} against {broker.get('name','')} ({sent + 1}/{remaining})")
            sent += 1
        except Exception as e:
            log(f"failed {req['ref']}: {str(e)[:200]}")
    save_state(state)
    log(f"done: {sent} complaint(s) filed ({filed + sent}/{MAX_DSB} total)")


if __name__ == "__main__":
    main()