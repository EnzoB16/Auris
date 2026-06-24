"""
Backend FastAPI — encapsule les appels a l'API Vexa.
La cle Vexa reste cote serveur (jamais exposee au frontend).

Lancer en local :  uvicorn main:app --reload
Railway start cmd :  uvicorn main:app --host 0.0.0.0 --port $PORT
"""
import os
import re
from pathlib import Path

import requests
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

API_BASE = "https://api.cloud.vexa.ai"

# Jeton secret partage frontend <-> backend (empeche un proxy ouvert).
# Si non defini : backend ouvert (dev local uniquement).
APP_TOKEN = os.environ.get("APP_TOKEN", "").strip()


def require_token(x_app_token: str | None = Header(default=None)):
    if APP_TOKEN and x_app_token != APP_TOKEN:
        raise HTTPException(401, "Jeton applicatif manquant ou invalide.")


# ---------------------------------------------------------------- cle API
def load_api_key() -> str:
    """Priorite a la variable d'env (prod). Fallback api_key.txt (dev local)."""
    key = os.environ.get("VEXA_API_KEY")
    if key:
        return key.strip()
    p = Path(__file__).resolve().parent.parent / "api_key.txt"
    if p.exists():
        m = re.search(r"(vxa_[A-Za-z0-9_]+)", p.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return ""


API_KEY = load_api_key()


def headers(json_body: bool = False) -> dict:
    h = {"X-API-Key": API_KEY}
    if json_body:
        h["Content-Type"] = "application/json"
    return h


# ---------------------------------------------------------------- parsing des liens
def parse_meeting(platform: str, link: str):
    """Extrait (native_meeting_id, passcode, erreur) depuis un lien de reunion."""
    link = (link or "").strip()
    if not link:
        return "", "", "Lien vide."

    if platform == "google_meet":
        m = re.search(r"meet\.google\.com/([a-z0-9-]+)", link, re.I)
        if m:
            return m.group(1), "", ""
        if re.fullmatch(r"[a-z]{3}-[a-z]{4}-[a-z]{3}", link, re.I):
            return link, "", ""
        return "", "", "Lien Google Meet non reconnu (attendu : meet.google.com/abc-defg-hij)."

    if platform == "teams":
        mid = re.search(r"/meet/(\d{8,})", link)
        pc = re.search(r"[?&]p=([^&]+)", link)
        if mid:
            return mid.group(1), (pc.group(1) if pc else ""), ""
        return "", "", ("Lien Teams non reconnu. Pour les liens entreprise, fournis "
                        "native_meeting_id + passcode directement.")

    if platform == "zoom":
        mid = re.search(r"/j/(\d{9,11})", link)
        pc = re.search(r"[?&]pwd=([^&]+)", link)
        if mid:
            return mid.group(1), (pc.group(1) if pc else ""), ""
        return "", "", "Lien Zoom non reconnu (attendu : zoom.us/j/12345678901)."

    return "", "", f"Plateforme inconnue : {platform}"


# ---------------------------------------------------------------- modeles
class JoinRequest(BaseModel):
    platform: str                       # google_meet | teams | zoom
    link: str | None = None             # lien complet (sera parse)
    native_meeting_id: str | None = None  # ou ID fourni directement
    passcode: str | None = None
    bot_name: str = "Vexa"


# ---------------------------------------------------------------- app
app = FastAPI(title="Vexa backend", version="1.0")


@app.get("/health")
def health():
    return {"ok": True, "vexa_key_loaded": bool(API_KEY)}


@app.post("/meetings/join", dependencies=[Depends(require_token)])
def join(req: JoinRequest):
    if not API_KEY:
        raise HTTPException(500, "Cle Vexa non configuree (VEXA_API_KEY).")

    native_id = (req.native_meeting_id or "").strip()
    passcode = (req.passcode or "").strip()

    # Si pas d'ID fourni, on parse le lien
    if not native_id:
        native_id, parsed_pc, err = parse_meeting(req.platform, req.link or "")
        if err:
            raise HTTPException(400, err)
        passcode = passcode or parsed_pc

    payload = {"platform": req.platform, "native_meeting_id": native_id, "bot_name": req.bot_name}
    if passcode:
        payload["passcode"] = passcode

    r = requests.post(f"{API_BASE}/bots", headers=headers(json_body=True), json=payload, timeout=30)
    if r.status_code not in (200, 201):
        raise HTTPException(r.status_code, r.text)

    data = r.json()
    return {
        "platform": req.platform,
        "native_meeting_id": native_id,
        "meeting_id": data.get("id"),
        "status": data.get("status"),
    }


@app.get("/meetings/{platform}/{native_meeting_id}", dependencies=[Depends(require_token)])
def status(platform: str, native_meeting_id: str):
    if not API_KEY:
        raise HTTPException(500, "Cle Vexa non configuree (VEXA_API_KEY).")
    r = requests.get(
        f"{API_BASE}/transcripts/{platform}/{native_meeting_id}",
        headers=headers(), timeout=30,
    )
    if r.status_code != 200:
        raise HTTPException(r.status_code, r.text)
    d = r.json()
    segments = [
        {
            "speaker": s.get("speaker"),
            "text": (s.get("text") or "").strip(),
            "start": s.get("absolute_start_time"),
            "language": s.get("language"),
        }
        for s in d.get("segments", [])
        if (s.get("text") or "").strip()
    ]
    return {"status": d.get("status"), "segments": segments}


@app.delete("/meetings/{platform}/{native_meeting_id}", dependencies=[Depends(require_token)])
def stop(platform: str, native_meeting_id: str):
    if not API_KEY:
        raise HTTPException(500, "Cle Vexa non configuree (VEXA_API_KEY).")
    r = requests.delete(
        f"{API_BASE}/bots/{platform}/{native_meeting_id}",
        headers=headers(), timeout=30,
    )
    if r.status_code not in (200, 201, 202, 204):
        raise HTTPException(r.status_code, r.text)
    return {"stopped": True}
