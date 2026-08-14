import requests, uuid, os
from dotenv import dotenv_values
from datetime import date, timedelta
API = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
s = requests.Session(); s.headers.update({"Authorization": "Bearer test_session_vigneron_2026"})
c = s.post(f"{API}/cuves", json={"nom": f"TMP_{uuid.uuid4().hex[:5]}", "capacite_hl": 20, "materiau": "inox"}).json()
d = lambda n: (date.today() - timedelta(days=n)).isoformat()
print("futur:", s.post(f"{API}/releves", json={"cuve_id": c["id"], "date": d(-10), "densite": 1050, "temperature": 22}).status_code)
det = s.get(f"{API}/cuves/{c['id']}").json()
print("vinif:", det["cuve"]["vinification_id"], det["vinification"] and det["vinification"]["date_debut"])
r = s.post(f"{API}/releves", json={"cuve_id": c["id"], "date": d(0), "densite": 1080, "temperature": 24})
print("jour J:", r.status_code, r.text[:200])
v = s.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": "x", "date": d(0), "volume_hl": 5})
print("vendange:", v.status_code, v.text[:120])
print("cleanup:", s.delete(f"{API}/cuves/{c['id']}").status_code)
