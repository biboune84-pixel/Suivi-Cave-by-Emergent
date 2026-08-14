import requests
from dotenv import dotenv_values
API = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
s = requests.Session(); s.headers.update({"Authorization": "Bearer test_session_vigneron_2026"})
cuves = s.get(f"{API}/cuves").json()
print("cuves:", [(c["nom"], c["volume_hl"], c["statut"]) for c in cuves])
parc = s.get(f"{API}/parcelles").json()
print("parcelles:", [p["nom"] for p in parc])
for c in cuves:
    if c["nom"].startswith(("TEST", "TMP")):
        print("delete cuve", c["nom"], s.delete(f"{API}/cuves/{c['id']}").status_code)
for p in parc:
    if p["nom"].startswith(("TEST", "TMP")):
        print("delete parcelle", p["nom"], s.delete(f"{API}/parcelles/{p['id']}").status_code)
vinifs = s.get(f"{API}/vinifications").json()
cids = {c["id"] for c in s.get(f"{API}/cuves").json()}
orph = [(v["id"], v["nom"], v["date_debut"], v["cloturee"]) for v in vinifs if v["cuve_id"] not in cids]
print("total vinifs:", len(vinifs), "orphelines:", len(orph))
for o in orph[:15]:
    print("  ", o)
print("vinifs restantes:", [(v["nom"], v["date_debut"]) for v in vinifs if v["cuve_id"] in cids])
print("dashboard:", s.get(f"{API}/dashboard").json().get("nb_vinifications"))
