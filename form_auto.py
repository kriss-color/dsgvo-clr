"""Best-effort automated privacy-form filler.

Only handles simple, server-rendered HTML forms without CAPTCHA.
JS-rendered portals (SayMine, OneTrust, ZoomTranscend) and CAPTCHA forms
are reported as manual-required; nothing bypasses a CAPTCHA.
"""

import os
import sys
import json
import time
import subprocess
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
AGENT = BASE / "fuck_data_brokers.py"
FDB_HOME = Path(os.getenv("FDB_HOME", str(Path.home() / ".fuck_data_brokers")))
STATE = FDB_HOME / "state.json"
LOG = Path(os.getenv("DSGVO_LOG_DIR", str(FDB_HOME / "logs"))) / "form_auto.log"

CAPTCHA_MARKERS = ("recaptcha", "hcaptcha", "turnstile", "cf-turnstile", "captcha")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept-Language": "de-AT,de;q=0.9,en;q=0.8",
}

def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")

def load_state():
    return json.load(open(STATE))

def save_state(state):
    json.dump(state, open(STATE, "w"), indent=1, ensure_ascii=False)

def profile_of(state):
    return state.get("profile", {})

def message_for(profile, ref):
    name = profile.get("name", "")
    email = profile.get("email", "")
    city = ", ".join(p for p in (profile.get("city"), profile.get("region"), profile.get("country")) if p)
    return (
        "I request erasure of my personal data under Article 17 GDPR and object to "
        "processing for direct marketing under Article 21 GDPR.\n\n"
        f"Name: {name}\nEmail: {email}\nLocation: {city}\n"
        f"Reference: {ref}\n\n"
        "Please locate only records matching me. Do not require a government ID. "
        "Reply with confirmation of the action taken."
    )

def analyze_form(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
    except Exception as e:
        return {"status": "fetch_error", "error": str(e)[:200]}
    text = r.text.lower()
    if any(m in text for m in CAPTCHA_MARKERS):
        return {"status": "captcha", "http": r.status_code}
    soup = BeautifulSoup(r.text, "html.parser")
    form = soup.find("form")
    if not form:
        return {"status": "no_form", "http": r.status_code}
    action = urljoin(url, form.get("action") or url)
    method = (form.get("method") or "get").lower()
    fields = {}
    has_textarea = bool(form.find_all("textarea"))
    for el in form.find_all(["input", "textarea", "select"]):
        name = el.get("name")
        if not name:
            continue
        typ = (el.get("type") or "text").lower()
        if typ in ("submit", "button", "reset", "file", "search"):
            continue
        fields[name] = el.get("value", "")
    low_names = [n.lower() for n in fields]
    is_search = any(n in ("s", "q", "query", "search", "searchterm") for n in low_names)
    has_email = any("email" in n for n in low_names)
    has_message = has_textarea or any(k in n for n in low_names for k in ("message", "comment", "request", "details", "description"))
    if is_search or not has_email or not has_message:
        return {"status": "not_dsr_form", "http": r.status_code,
                "action": action, "fields": list(fields.keys())[:8]}
    return {"status": "ready", "http": r.status_code, "action": action,
            "method": method, "fields": list(fields.keys())}

def fill_fields(fields, profile, ref):
    msg = message_for(profile, ref)
    out = {}
    for name in fields:
        low = name.lower()
        if "email" in low:
            out[name] = profile.get("email", "")
        elif "name" in low and "last" not in low:
            out[name] = profile.get("name", "")
        elif "message" in low or "comment" in low or "request" in low or "details" in low:
            out[name] = msg
        elif "city" in low:
            out[name] = profile.get("city", "")
        elif "country" in low:
            out[name] = profile.get("country", "")
        else:
            out[name] = ""
    return out

def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    state = load_state()
    profile = profile_of(state)
    refs = [r for r in state.get("requests", {}).values()
            if r.get("via") == "form" and r.get("state") == "form"]
    if not refs:
        log("no form requests waiting")
        return

    done = 0
    for req in refs[:limit]:
        broker = state["brokers"].get(req["broker"], {})
        url = broker.get("rights_url") or broker.get("website")
        ref = req["ref"]
        if not url:
            log(f"{ref} {broker.get('name')}: no form URL")
            continue
        info = analyze_form(url)
        status = info.get("status")
        if status != "ready":
            log(f"{ref} {broker.get('name')}: {status} -> manual")
            continue
        payload = fill_fields(info["fields"], profile, ref)
        try:
            if info["method"] == "post":
                resp = requests.post(info["action"], data=payload, headers=HEADERS, timeout=25)
            else:
                resp = requests.get(info["action"], params=payload, headers=HEADERS, timeout=25)
            ok = resp.status_code < 400
            log(f"{ref} {broker.get('name')}: submitted HTTP {resp.status_code} {'OK' if ok else 'FAIL'}")
            if ok:
                subprocess.run(["python3", str(AGENT), "sent", ref],
                               capture_output=True, text=True, timeout=60)
                done += 1
        except Exception as e:
            log(f"{ref} {broker.get('name')}: submit error {str(e)[:150]}")

    save_state(state)
    log(f"cycle done: {done} forms submitted")

if __name__ == "__main__":
    main()
