#!/usr/bin/env python3
"""
Viewer LIVE de transcription Vexa (cloud) - sans dependance.
Affiche timestamps + locuteur, filtre les hallucinations de silence.

Usage:
    python watch_transcript.py rjt-koqi-gbq
    python watch_transcript.py rjt-koqi-gbq google_meet
"""
import sys, os, time, json, re, urllib.request
from datetime import datetime, timezone

# Force UTF-8 sur la sortie (sinon accents casses sous Windows)
if os.name == "nt":
    os.system("chcp 65001 >nul 2>&1")   # console Windows en UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

API = "https://api.cloud.vexa.ai"
KEY = "vxa_bot_V6kZzbqVKy0wWrwQUeujLf39akcaEPRqmzjp419v"

meeting_id = sys.argv[1] if len(sys.argv) > 1 else "rjt-koqi-gbq"
platform   = sys.argv[2] if len(sys.argv) > 2 else "google_meet"

# Motifs d'hallucination Whisper sur silence
HALLU = re.compile(r"^[\.\s…]*$|sous-titrage|st'?\s*501|amara\.org", re.I)

def local_hms(iso):
    """ '2026-06-23T12:56:16.209000Z' -> 'HH:MM:SS' en heure locale """
    if not iso:
        return "--:--:--"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.astimezone().strftime("%H:%M:%S")
    except Exception:
        return iso[11:19]

def fetch():
    req = urllib.request.Request(
        f"{API}/transcripts/{platform}/{meeting_id}",
        headers={"X-API-Key": KEY},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)

def render(data):
    os.system("cls" if os.name == "nt" else "clear")
    segs = data.get("segments", [])
    # statut de diarisation observe (dernier segment non vide)
    diar = "—"
    for s in reversed(segs):
        if s.get("speaker_mapping_status"):
            diar = s["speaker_mapping_status"]
            break
    print(f"=== Vexa LIVE | {platform}/{meeting_id} | statut: {data.get('status','?')} "
          f"| diarisation: {diar} | {len(segs)} segments ===")
    print("=" * 78)
    last_spk = None
    for s in segs:
        txt = (s.get("text") or "").strip()
        if not txt or HALLU.match(txt):      # filtre silences/hallucinations
            continue
        spk = s.get("speaker") or "?"
        t   = local_hms(s.get("absolute_start_time"))
        head = f"{spk:>16}" if spk != last_spk else " " * 16
        print(f"[{t}] {head} | {txt}")
        last_spk = spk
    print("=" * 78)
    print("(Ctrl+C pour quitter - rafraichissement 3s)")

if __name__ == "__main__":
    try:
        while True:
            try:
                render(fetch())
            except Exception as e:
                print("Erreur (nouvel essai dans 3s):", e)
            time.sleep(3)
    except KeyboardInterrupt:
        print("\nArrete.")
