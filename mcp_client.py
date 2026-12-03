import json
import os
import ssl
import urllib.request
import urllib.error

MCP_URL = "https://mcp.atomicmail.ai/mcp"
PROTOCOL_VERSION = "2024-11-05"

def load_api_key(cred_dir=None):
    cred_dir = cred_dir or os.getenv("ATOMIC_MAIL_CREDENTIALS_DIR") or os.path.expanduser("~/.atomicmail-dsgvo")
    with open(os.path.join(cred_dir, "credentials.json")) as f:
        return json.load(f)["apiKey"]

def load_api_keys(cred_dirs):
    keys = []
    for d in cred_dirs:
        try:
            keys.append(load_api_key(d))
        except Exception:
            pass
    return keys

def mcp_call(api_key, tool, arguments, timeout=45):
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    req = urllib.request.Request(
        MCP_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, context=ssl.create_default_context(), timeout=timeout) as resp:
            raw = resp.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {body}") from None

    data = json.loads(raw)
    if "error" in data:
        raise RuntimeError(json.dumps(data["error"]))
    result = data.get("result", {})
    if result.get("isError"):
        content = result.get("content", [])
        msg = content[0].get("text", "") if content else json.dumps(result)
        raise RuntimeError(msg)
    content = result.get("content", [])
    text = content[0].get("text", "") if content else ""
    return text

def is_active(api_key):
    try:
        mcp_call(api_key, "list_agents", {}, timeout=20)
        return True
    except Exception:
        return False

def send_email(api_key, to, subject, body):
    return mcp_call(api_key, "send_email", {"to": to, "subject": subject, "body": body})

def read_inbox(api_key, limit=20):
    text = mcp_call(api_key, "read_inbox", {"limit": limit})
    return json.loads(text) if text else {}

def read_message(api_key, message_id):
    text = mcp_call(api_key, "read_message", {"message_id": message_id})
    return json.loads(text) if text else {}
