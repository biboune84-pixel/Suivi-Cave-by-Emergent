"""Itération 4 — reproduction des deux anomalies détectées (effet de bord de check_date)."""
import os
import uuid
import requests
import pytest
from dotenv import dotenv_values
from datetime import date as _date, timedelta as _td


def _d(n):
    return (_date.today() - _td(days=n)).isoformat()


_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"
TOKEN = "test_session_vigneron_2026"
SUF = uuid.uuid4().hex[:5]


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def created(client):
    reg = []
    yield reg
    for cid in reg:
        client.delete(f"{API}/cuves/{cid}")


def mk_cuve(client, created):
    r = client.post(f"{API}/cuves", json={"nom": f"TEST4B_C_{SUF}_{uuid.uuid4().hex[:4]}",
                                          "capacite_hl": 20.0, "materiau": "inox"})
    assert r.status_code == 200, r.text
    created.append(r.json()["id"])
    return r.json()


class TestBugEffetDeBord:
    def test_relevé_futur_verrouille_definitivement_la_cuve(self, client, created):
        """BUG : vinif_courante() crée le cycle AVANT check_date(). Un relevé futur refusé
        laisse un cycle avec date_debut dans le futur -> toutes les saisies valides suivantes
        sont ensuite refusées ('antérieure à la mise en cuve')."""
        c = mk_cuve(client, created)
        ko = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(-10),
                                                 "densite": 1050, "temperature": 22})
        assert ko.status_code == 400  # refus attendu

        d = client.get(f"{API}/cuves/{c['id']}").json()
        vid = d["cuve"]["vinification_id"]
        print("cycle après refus:", vid, d["vinification"] and d["vinification"]["date_debut"])

        ok = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(0),
                                                 "densite": 1080, "temperature": 24})
        print("relevé du jour ->", ok.status_code, ok.text[:200])
        assert vid is None, f"cycle orphelin {vid} créé par une requête refusée"
        assert ok.status_code == 200, "cuve verrouillée : saisie du jour refusée après un refus de date future"

    def test_nouveau_cycle_refuse_une_date_anterieure_a_la_cloture(self, client, created):
        """Après clôture d'un lot, aucune saisie antérieure à la mise en bouteille
        n'est acceptée sur la cuve (pas de chevauchement de lots)."""
        p = client.post(f"{API}/parcelles", json={"nom": f"TEST4B_P_{SUF}", "cepage": "Syrah",
                                                  "surface_ha": 1.0, "millesime": 2026}).json()
        c = mk_cuve(client, created)
        assert client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                                     "date": _d(6), "volume_hl": 10.0}).status_code == 200
        assert client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(3),
                                                          "nb_bouteilles": 500,
                                                          "format_l": 0.75}).status_code == 200
        r = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(4),
                                                "densite": 1010, "temperature": 21})
        client.delete(f"{API}/parcelles/{p['id']}")
        print("relevé antérieur à la clôture ->", r.status_code)
        assert r.status_code == 400, r.text
        assert "mis en bouteille" in r.json()["detail"]
