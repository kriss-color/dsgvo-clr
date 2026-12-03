import os
import json
import subprocess
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
from typing import Optional

app = FastAPI(title="Data Broker Removal Agent API")

AGENT_SCRIPT = os.path.join(os.path.dirname(__file__), "fuck_data_brokers.py")
STATE_FILE = os.path.expanduser("~/.fuck_data_brokers/state.json")
API_KEY = os.getenv("API_KEY", "changeme")

def verify_key(x_api_key: Optional[str] = Header(None)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")

def run_agent(args: list[str]):
    result = subprocess.run(
        ["python3", AGENT_SCRIPT] + args,
        capture_output=True, text=True, timeout=300
    )
    return {
        "stdout": result.stdout,
        "stderr": result.stderr,
        "exit_code": result.returncode
    }

@app.get("/status")
def get_status(x_api_key: str = Header(None)):
    verify_key(x_api_key)
    if not os.path.exists(STATE_FILE):
        return {"status": "no_state"}
    with open(STATE_FILE) as f:
        return json.load(f)

class InitRequest(BaseModel):
    name: str
    email: str
    email2: Optional[str] = ""
    city: str
    region: str
    country: str
    place_num: str


@app.post("/init")
def run_init(req: InitRequest, x_api_key: str = Header(None)):
    verify_key(x_api_key)
    input_data = f"{req.name}\n{req.email}\n{req.email2 or '-'}\n{req.city}\n{req.region}\n{req.country}\n{req.place_num}\n"
    result = subprocess.run(
        ["python3", AGENT_SCRIPT, "setup"],
        input=input_data, capture_output=True, text=True, timeout=60
    )
    return {
        "stdout": result.stdout,
        "stderr": result.stderr,
        "exit_code": result.returncode
    }

@app.post("/auto")
def run_auto(x_api_key: str = Header(None)):
    verify_key(x_api_key)
    return run_agent(["auto"])

@app.post("/find")
def run_find(query: str, x_api_key: str = Header(None)):
    verify_key(x_api_key)
    return run_agent(["find", query])

@app.post("/letters")
def run_letters(x_api_key: str = Header(None)):
    verify_key(x_api_key)
    return run_agent(["letters"])

class SentRequest(BaseModel):
    req_id: str

@app.post("/sent")
def run_sent(req: SentRequest, x_api_key: str = Header(None)):
    verify_key(x_api_key)
    return run_agent(["sent", req.req_id])

class ReplyRequest(BaseModel):
    req_id: str
    reply_text: str

@app.post("/reply")
def run_reply(req: ReplyRequest, x_api_key: str = Header(None)):
    verify_key(x_api_key)
    return run_agent(["reply", req.req_id, req.reply_text])


FILTERS_FILE = os.path.expanduser("~/.fuck_data_brokers/gmail-filters.xml")


@app.get("/filters.xml")
def filters_xml():
    """Gmail filter file for download (Gmail → Filters → Import)."""
    from fastapi.responses import FileResponse
    if not os.path.exists(FILTERS_FILE):
        raise HTTPException(status_code=404, detail="no filters yet")
    return FileResponse(FILTERS_FILE, media_type="application/xml",
                        filename="gmail-filters.xml")
