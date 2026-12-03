import os
import json
import time
import base64
import hashlib
import urllib.request
import urllib.error
import ssl
import multiprocessing

CRED_DIR = os.getenv("ATOMIC_MAIL_CREDENTIALS_DIR") or os.path.expanduser("~/.atomicmail")
CRED_FILE = os.path.join(CRED_DIR, "credentials.json")
SESSION_FILE = os.path.join(CRED_DIR, "session.jwt")
CAP_FILE = os.path.join(CRED_DIR, "capability.jwt")

SESSION_MARGIN = 300  # start PoW 5 min before expiry
CAP_MARGIN = 20
POW_DEADLINE = 175  # challenge lives 180s


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] keeper: {msg}", flush=True)


def decode_jwt_payload(token):
    payload_b64 = token.split(".")[1]
    payload_b64 += "=" * (-len(payload_b64) % 4)
    return json.loads(base64.urlsafe_b64decode(payload_b64))


def is_expired(token, margin=0):
    try:
        return decode_jwt_payload(token)["exp"] - margin <= time.time()
    except Exception:
        return True


def read_bearer(resp):
    auth = resp.headers.get("Authorization", "")
    if not auth.lower().startswith("bearer "):
        raise RuntimeError("Missing bearer token")
    return auth[7:].strip()


def http_post(url, body=None, bearer=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else b""
    headers = {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, context=ssl.create_default_context(), timeout=timeout) as resp:
            return resp, resp.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {body}") from None


def has_leading_zero_bits(digest, bits):
    full = bits // 8
    rem = bits % 8
    for i in range(full):
        if digest[i] != 0:
            return False
    if rem > 0:
        mask = (0xFF << (8 - rem)) & 0xFF
        if (digest[full] & mask) != 0:
            return False
    return True


def _pow_worker(args):
    challenge, start, step, difficulty, salt_hex = args
    salt = salt_hex.encode()  # Node crypto.scrypt treats string salt as UTF-8
    nonce = start
    while True:
        digest = hashlib.scrypt(
            f"{challenge}:{nonce}".encode(),
            salt=salt, n=16384, r=8, p=1, dklen=64, maxmem=64 * 1024 * 1024
        )
        if has_leading_zero_bits(digest, difficulty):
            return digest.hex(), str(nonce)
        nonce += step


def solve_pow_parallel(challenge, difficulty, salt_hex):
    workers = max(1, min(os.cpu_count() or 2, 4))
    log(f"Solving PoW with {workers} workers (difficulty {difficulty})...")
    start = time.time()
    ctx = multiprocessing.get_context("fork")
    pool = ctx.Pool(workers)
    results = [
        pool.apply_async(_pow_worker, ((challenge, i, workers, difficulty, salt_hex),))
        for i in range(workers)
    ]
    try:
        while time.time() - start < POW_DEADLINE:
            for r in results:
                if r.ready():
                    solution = r.get()
                    log(f"PoW solved in {time.time() - start:.1f}s")
                    return solution
            time.sleep(0.1)
        raise TimeoutError("PoW deadline exceeded")
    finally:
        pool.terminate()
        pool.join()


def refresh_session(creds):
    auth_url = creds["authUrl"]
    salt = creds["scryptSalt"]
    api_key = creds["apiKey"]
    username = creds.get("inboxId", "")

    log("Fetching challenge...")
    resp, _ = http_post(f"{auth_url}/api/v1/challenge")
    challenge_jwt = read_bearer(resp)
    payload = decode_jwt_payload(challenge_jwt)
    challenge = payload["jti"]
    difficulty = payload["difficulty"]

    pow_hex, nonce = solve_pow_parallel(challenge, difficulty, salt)

    log("Exchanging session...")
    resp, _ = http_post(
        f"{auth_url}/api/v1/session",
        body={"powHex": pow_hex, "nonce": nonce, "apiKey": api_key},
        bearer=challenge_jwt,
    )
    session_jwt = read_bearer(resp)
    with open(SESSION_FILE, "w") as f:
        f.write(session_jwt)
    log("Session JWT written.")
    return session_jwt


def refresh_capability(auth_url, session_jwt):
    log("Refreshing capability JWT...")
    resp, _ = http_post(f"{auth_url}/api/v1/capability", bearer=session_jwt)
    cap_jwt = read_bearer(resp)
    with open(CAP_FILE, "w") as f:
        f.write(cap_jwt)
    log("Capability JWT written.")


def ensure_session(creds):
    session_jwt = None
    if os.path.exists(SESSION_FILE):
        with open(SESSION_FILE) as f:
            session_jwt = f.read().strip()
    if session_jwt and not is_expired(session_jwt, SESSION_MARGIN):
        return session_jwt
    for attempt in range(5):
        try:
            return refresh_session(creds)
        except Exception as e:
            log(f"Session attempt {attempt + 1} failed: {e}")
            time.sleep(2)
    return None


def main():
    if not os.path.exists(CRED_FILE):
        log(f"No credentials at {CRED_FILE}")
        return
    with open(CRED_FILE) as f:
        creds = json.load(f)
    auth_url = creds["authUrl"]

    session_jwt = ensure_session(creds)
    if not session_jwt:
        log("Could not obtain a session. Retrying in 30s.")
        time.sleep(30)
        session_jwt = ensure_session(creds)
    if not session_jwt:
        log("Fatal: no session.")
        return

    try:
        refresh_capability(auth_url, session_jwt)
    except Exception as e:
        log(f"Capability refresh failed: {e}")

    log("Keeper running.")
    while True:
        time.sleep(30)
        try:
            session_jwt = ensure_session(creds)
            if not session_jwt:
                continue
            if not os.path.exists(CAP_FILE) or is_expired(open(CAP_FILE).read().strip(), CAP_MARGIN):
                refresh_capability(auth_url, session_jwt)
        except Exception as e:
            log(f"Loop error: {e}")


if __name__ == "__main__":
    main()
