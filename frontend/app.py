"""
Frontend Streamlit — appelle le backend FastAPI (jamais Vexa directement).

Lancer en local :  streamlit run app.py
(le backend doit tourner, par defaut sur http://localhost:8000)
Railway start cmd :  streamlit run app.py --server.port $PORT --server.address 0.0.0.0
"""
import os

import requests
import streamlit as st

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")   # mot de passe d'acces (humain)
APP_TOKEN = os.environ.get("APP_TOKEN", "")          # jeton partage avec le backend


def auth_headers() -> dict:
    """Jeton envoye au backend sur chaque appel."""
    return {"X-App-Token": APP_TOKEN} if APP_TOKEN else {}


st.set_page_config(page_title="Vexa - Bot de reunion", page_icon="🎙️", layout="centered")


def check_password() -> bool:
    """Bloque l'UI tant que le bon mot de passe n'est pas saisi."""
    if not APP_PASSWORD:          # pas de mot de passe configure -> acces libre (dev local)
        return True
    if st.session_state.get("auth_ok"):
        return True
    st.title("🔒 Acces protege")
    pw = st.text_input("Mot de passe", type="password")
    if st.button("Se connecter"):
        if pw == APP_PASSWORD:
            st.session_state["auth_ok"] = True
            st.rerun()
        else:
            st.error("Mot de passe incorrect.")
    return False


if not check_password():
    st.stop()

st.title("🎙️ Vexa — envoyer un bot en reunion")

PLATFORMS = {"Google Meet": "google_meet", "Microsoft Teams": "teams", "Zoom": "zoom"}
PLACEHOLDER = {
    "google_meet": "https://meet.google.com/abc-defg-hij",
    "teams": "https://teams.live.com/meet/1234567890123?p=passcode",
    "zoom": "https://us05web.zoom.us/j/12345678901?pwd=...",
}

label = st.radio("Plateforme", list(PLATFORMS.keys()), horizontal=True)
platform = PLATFORMS[label]

link = st.text_input("Lien de la reunion", placeholder=PLACEHOLDER[platform])
bot_name = st.text_input("Nom du bot", value="Vexa")

# Pour les liens entreprise (Teams) : saisie manuelle optionnelle
with st.expander("Saisie manuelle (liens entreprise / si le lien n'est pas reconnu)"):
    manual_id = st.text_input("native_meeting_id")
    manual_pc = st.text_input("passcode")

# --------------------------------------------------------------- envoyer le bot
if st.button("🚀 Envoyer le bot", type="primary", use_container_width=True):
    body = {"platform": platform, "link": link, "bot_name": bot_name}
    if manual_id.strip():
        body["native_meeting_id"] = manual_id.strip()
    if manual_pc.strip():
        body["passcode"] = manual_pc.strip()
    with st.spinner("Le bot rejoint la reunion..."):
        try:
            r = requests.post(f"{BACKEND_URL}/meetings/join", json=body,
                              headers=auth_headers(), timeout=40)
            if r.status_code == 200:
                d = r.json()
                st.session_state["meeting"] = {
                    "platform": d["platform"], "id": d["native_meeting_id"]
                }
                st.success(f"✅ Bot envoye ! Statut : {d.get('status')} (reunion #{d.get('meeting_id')})")
                st.info(f"👉 Admets le participant « {bot_name} » dans ta reunion.")
            else:
                st.error(f"Erreur {r.status_code} : {r.text}")
        except Exception as e:
            st.error(f"Backend injoignable ({BACKEND_URL}) : {e}")

# --------------------------------------------------------------- suivi
if "meeting" in st.session_state:
    st.divider()
    m = st.session_state["meeting"]
    col1, col2 = st.columns(2)

    if col1.button("🔄 Statut / transcription", use_container_width=True):
        try:
            r = requests.get(f"{BACKEND_URL}/meetings/{m['platform']}/{m['id']}",
                             headers=auth_headers(), timeout=30)
            if r.status_code == 200:
                d = r.json()
                st.write(f"**Statut :** {d.get('status')}  |  **Segments :** {len(d.get('segments', []))}")
                for s in d.get("segments", [])[-15:]:
                    st.write(f"**{s.get('speaker','?')}** : {s.get('text')}")
            else:
                st.error(f"Erreur {r.status_code} : {r.text}")
        except Exception as e:
            st.error(f"Backend injoignable : {e}")

    if col2.button("🛑 Faire partir le bot", use_container_width=True):
        with st.spinner("Arret du bot..."):
            try:
                r = requests.delete(f"{BACKEND_URL}/meetings/{m['platform']}/{m['id']}",
                                    headers=auth_headers(), timeout=30)
                if r.status_code == 200:
                    st.success("✅ Bot arrete, il quitte la reunion.")
                else:
                    st.error(f"Erreur {r.status_code} : {r.text}")
            except Exception as e:
                st.error(f"Backend injoignable : {e}")
