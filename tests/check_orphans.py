"""Vérification ponctuelle : DELETE /api/cuves laisse-t-il des vinifications orphelines ?"""
import os
import requests
from dotenv import dotenv_values

BASE = (dotenv_values("/app/frontend/.env").get("REACT_APP_BACKEND_URL")).rstrip("/") + "/api"
H = {"Authorization": "Bearer test_session_vigneron_2026", "Content-Type": "application/json"}

p = requests.post(f"{BASE}/parcelles", json={"nom": "TESTORPH_P", "cepage": "Syrah", "millesime": 2026}, headers=H).json()
c = requests.post(f"{BASE}/cuves", json={"nom": "TESTORPH_C", "capacite_hl": 10}, headers=H).json()
v = requests.post(f"{BASE}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"], "date": "2026-09-10",
                                             "volume_hl": 5}, headers=H).json()
requests.post(f"{BASE}/releves", json={"cuve_id": c["id"], "date": "2026-09-11", "densite": 1080,
                                       "temperature": 24}, headers=H)
vinif_id = v["vinification_id"]
print("vinif créée:", vinif_id)
requests.delete(f"{BASE}/cuves/{c['id']}", headers=H)
requests.delete(f"{BASE}/parcelles/{p['id']}", headers=H)
vl = requests.get(f"{BASE}/vinifications", headers=H).json()
orphan = [x for x in vl if x["id"] == vinif_id]
print("ORPHELINE APRES DELETE CUVE:", bool(orphan), orphan[:1])
print("GET /vinifications/{id} ->", requests.get(f"{BASE}/vinifications/{vinif_id}", headers=H).status_code)
print("nb vinifications total:", len(vl))
if orphan:
    # nettoyage manuel du résidu
    print("nettoyage direct en base requis (pas d'endpoint DELETE /vinifications)")
