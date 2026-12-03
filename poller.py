import os
import json
import re
import subprocess
import tempfile
from pathlib import Path

import mcp_client

AGENT_SCRIPT = os.path.join(os.path.dirname(__file__), "fuck_data_brokers.py")
SEEN_FILE = Path(os.getenv("FDB_HOME", str(Path.home() / ".fuck_data_brokers"))) / "poller_seen.json"

def get_seen():
    if SEEN_FILE.exists():
        try:
            return set(json.loads(SEEN_FILE.read_text()))
        except Exception:
            return set()
    return set()

def save_seen(seen):
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps(sorted(seen)))

def extract_list(method_responses):
    for resp in method_responses:
        if resp[0] == "Email/get" and len(resp) > 1:
            return resp[1].get("list", [])
    return []

def extract_text(msg):
    for key in ("body", "textBody", "preview", "text"):
        val = msg.get(key)
        if isinstance(val, str) and val.strip():
            return val
        if isinstance(val, list):
            parts = []
            for p in val:
                if isinstance(p, str):
                    parts.append(p)
                elif isinstance(p, dict):
                    parts.append(p.get("value", ""))
            joined = "\n".join(parts).strip()
            if joined:
                return joined
    return ""

def process_messages(api_key):
    inbox = mcp_client.read_inbox(api_key, 20)
    messages = extract_list(inbox.get("methodResponses", []))
    seen = get_seen()
    new_seen = set(seen)
    processed = 0

    for msg in messages:
        msg_id = msg.get("id")
        if not msg_id or msg_id in seen:
            continue

        subject = msg.get("subject", "")
        sender = ""
        if isinstance(msg.get("from"), list) and msg["from"]:
            sender = msg["from"][0].get("email", "")

        full = mcp_client.read_message(api_key, msg_id)
        msg_obj = {}
        lst = extract_list(full.get("methodResponses", []))
        if lst:
            msg_obj = lst[0]
        body = extract_text(msg_obj)
        if not body:
            new_seen.add(msg_id)
            continue

        combined = f"From: {sender}\nSubject: {subject}\n\n{body}"
        match = re.search(r"req-[0-9a-f]{8}", combined)
        if not match:
            new_seen.add(msg_id)
            continue

        ref = match.group(0)
        print(f"Processing reply for {ref} (msg {msg_id}, from {sender})")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(combined)
            temp_path = f.name

        try:
            result = subprocess.run(
                ["python3", AGENT_SCRIPT, "reply", ref, temp_path],
                capture_output=True, text=True, timeout=60
            )
            print(result.stdout)
            if result.stderr:
                print("stderr:", result.stderr)
            processed += 1
        except subprocess.TimeoutExpired:
            print(f"Poller: reply processing timed out for {ref}")
        finally:
            os.unlink(temp_path)

        new_seen.add(msg_id)

    save_seen(new_seen)
    if processed:
        print(f"Poller: processed {processed} broker replies.")
    else:
        print("Poller: no new broker replies.")

if __name__ == "__main__":
    api_key = os.getenv("FDB_MCP_KEY") or mcp_client.load_api_key()
    process_messages(api_key)
