"""Itération 2 — tests backend : CRUD complet (cuves/parcelles/analyses/maturites),
poids optionnel, contrôles de capacité de cuve, embouteillage qui vide la cuve,
gestion par millésime et filtrage.
"""
import os
import uuid
import requests
import pytest
from dotenv import dotenv_values

from datetime import date as _date, timedelta as _td


def _d(n):
    """Date relative (n jours avant aujourd'hui) — les saisies futures sont refusées."""
    return (_date.today() - _td(days=n)).isoformat()


_env = dotenv_values("/app/frontend/.env")
BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or _env.get("REACT_APP_BACKEND_URL")).rstrip("/")
TOKEN = "test_session_vigneron_2026"
API = f"{BASE_URL}/api"
SUF = uuid.uuid4().hex[:5]


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def created(client):
    """Track ids for teardown: {'cuves': [], 'parcelles': []}"""
    reg = {"cuves": [], "parcelles": []}
    yield reg
    for cid in reg["cuves"]:
        client.delete(f"{API}/cuves/{cid}")
    for pid in reg["parcelles"]:
        client.delete(f"{API}/parcelles/{pid}")


def mk_parcelle(client, created, millesime=2026, nom=None):
    r = client.post(f"{API}/parcelles", json={"nom": nom or f"TEST_P_{SUF}_{uuid.uuid4().hex[:4]}",
                                             "cepage": "Syrah", "surface_ha": 1.2, "millesime": millesime})
    assert r.status_code == 200, r.text
    p = r.json()
    created["parcelles"].append(p["id"])
    return p


def mk_cuve(client, created, capacite=20.0, nom=None):
    r = client.post(f"{API}/cuves", json={"nom": nom or f"TEST_C_{SUF}_{uuid.uuid4().hex[:4]}",
                                          "capacite_hl": capacite, "materiau": "inox"})
    assert r.status_code == 200, r.text
    c = r.json()
    created["cuves"].append(c["id"])
    return c


# ------------------ CRUD Cuves ------------------
class TestCuveCRUD:
    def test_create_update_get_delete(self, client, created):
        c = mk_cuve(client, created, 30.0)
        assert c["statut"] == "vide" and c["volume_hl"] == 0

        new_nom = f"TEST_C_UPD_{SUF}"
        r = client.put(f"{API}/cuves/{c['id']}", json={"nom": new_nom, "capacite_hl": 45.5, "materiau": "bois"})
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["nom"] == new_nom and u["capacite_hl"] == 45.5 and u["materiau"] == "bois"

        g = client.get(f"{API}/cuves/{c['id']}")
        assert g.status_code == 200
        cu = g.json()["cuve"]
        assert cu["nom"] == new_nom and cu["capacite_hl"] == 45.5 and cu["materiau"] == "bois"

        assert client.delete(f"{API}/cuves/{c['id']}").status_code == 200
        assert client.get(f"{API}/cuves/{c['id']}").status_code == 404
        created["cuves"].remove(c["id"])

    def test_delete_cascade_removes_children(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 20.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                             "date": _d(36), "volume_hl": 5})
        client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(34), "tav": 12.0})
        client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(34),
                                            "densite": 1080, "temperature": 24})
        assert client.delete(f"{API}/cuves/{c['id']}").status_code == 200
        created["cuves"].remove(c["id"])
        assert client.get(f"{API}/analyses", params={"cuve_id": c["id"]}).json() == []
        assert client.get(f"{API}/releves", params={"cuve_id": c["id"]}).json() == []
        assert [v for v in client.get(f"{API}/vendanges").json() if v["cuve_id"] == c["id"]] == []


# ------------------ CRUD Parcelles ------------------
class TestParcelleCRUD:
    def test_crud(self, client, created):
        p = mk_parcelle(client, created)
        r = client.put(f"{API}/parcelles/{p['id']}", json={"nom": f"TEST_P_UPD_{SUF}", "cepage": "Grenache",
                                                           "surface_ha": 3.3, "millesime": 2026})
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["nom"] == f"TEST_P_UPD_{SUF}" and u["cepage"] == "Grenache" and u["surface_ha"] == 3.3
        lst = client.get(f"{API}/parcelles", params={"millesime": 2026}).json()
        got = [x for x in lst if x["id"] == p["id"]]
        assert got and got[0]["cepage"] == "Grenache"

        assert client.delete(f"{API}/parcelles/{p['id']}").status_code == 200
        created["parcelles"].remove(p["id"])
        assert [x for x in client.get(f"{API}/parcelles").json() if x["id"] == p["id"]] == []

    def test_put_unknown_returns_404(self, client):
        r = client.put(f"{API}/parcelles/par_doesnotexist",
                       json={"nom": "X", "cepage": "Y", "millesime": 2026})
        assert r.status_code == 404


# ------------------ CRUD Maturités ------------------
class TestMaturiteCRUD:
    def test_crud_and_tav_recompute(self, client, created):
        p = mk_parcelle(client, created)
        r = client.post(f"{API}/maturites", json={"parcelle_id": p["id"], "date": _d(40),
                                                  "sucre_gl": 200, "ph": 3.4})
        assert r.status_code == 200, r.text
        m = r.json()
        assert m["tav_potentiel"] == round(200 / 16.83, 1)

        r = client.put(f"{API}/maturites/{m['id']}", json={"parcelle_id": p["id"], "date": _d(38),
                                                           "sucre_gl": 220, "ph": 3.5})
        assert r.status_code == 200, r.text
        assert r.json()["tav_potentiel"] == round(220 / 16.83, 1)

        lst = client.get(f"{API}/maturites", params={"parcelle_id": p["id"]}).json()
        assert lst[0]["sucre_gl"] == 220 and lst[0]["date"] == _d(38)

        assert client.delete(f"{API}/maturites/{m['id']}").status_code == 200
        assert client.get(f"{API}/maturites", params={"parcelle_id": p["id"]}).json() == []

    def test_put_unknown_returns_404(self, client):
        r = client.put(f"{API}/maturites/mat_nope", json={"parcelle_id": "x", "date": _d(40)})
        assert r.status_code == 404


# ------------------ CRUD Analyses ------------------
class TestAnalyseCRUD:
    def test_crud(self, client, created):
        c = mk_cuve(client, created)
        p = mk_parcelle(client, created)
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                             "date": _d(26), "volume_hl": 10.0})
        r = client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(12), "tav": 13.1,
                                                 "ph": 3.5, "so2_libre": 25, "laboratoire": "TEST_LAB"})
        assert r.status_code == 200, r.text
        a = r.json()

        r = client.put(f"{API}/analyses/{a['id']}", json={"cuve_id": c["id"], "date": _d(10),
                                                          "tav": 13.8, "ph": 3.6, "so2_libre": 30,
                                                          "laboratoire": "TEST_LAB2"})
        assert r.status_code == 200, r.text
        u = r.json()
        assert u["tav"] == 13.8 and u["laboratoire"] == "TEST_LAB2" and u["cuve_id"] == c["id"]

        lst = client.get(f"{API}/analyses", params={"cuve_id": c["id"]}).json()
        assert len(lst) == 1 and lst[0]["tav"] == 13.8 and lst[0]["date"] == _d(10)

        assert client.delete(f"{API}/analyses/{a['id']}").status_code == 200
        assert client.get(f"{API}/analyses", params={"cuve_id": c["id"]}).json() == []

    def test_put_unknown_returns_404(self, client):
        r = client.put(f"{API}/analyses/ana_nope", json={"cuve_id": "x", "date": _d(12)})
        assert r.status_code == 404


# ------------------ Vendange : poids optionnel + capacité ------------------
class TestVendangeRules:
    def test_vendange_sans_poids(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 20.0)
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(32), "volume_hl": 8,
                                                  "densite_initiale": 1085})
        assert r.status_code == 200, r.text
        v = r.json()
        assert v["poids_kg"] is None and v["volume_hl"] == 8
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["volume_hl"] == 8 and cu["statut"] == "fa" and cu["millesime"] == 2026

    def test_volume_obligatoire(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 20.0)
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(32)})
        assert r.status_code == 422

    def test_volume_trop_important_400(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 10.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                              "date": _d(32), "volume_hl": 6})
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(30), "volume_hl": 5})
        assert r.status_code == 400, r.text
        assert "4.0 hL disponibles" in r.json()["detail"]

    def test_cuve_pleine_400(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 10.0)
        assert client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                     "date": _d(32), "volume_hl": 10}).status_code == 200
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(30), "volume_hl": 1})
        assert r.status_code == 400, r.text
        assert "pleine" in r.json()["detail"].lower()

    def test_delete_vendange_decremente(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 20.0)
        v = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(32), "volume_hl": 7}).json()
        assert client.get(f"{API}/cuves/{c['id']}").json()["cuve"]["volume_hl"] == 7
        assert client.delete(f"{API}/vendanges/{v['id']}").status_code == 200
        assert client.get(f"{API}/cuves/{c['id']}").json()["cuve"]["volume_hl"] == 0
        assert client.delete(f"{API}/vendanges/{v['id']}").status_code == 404


# ------------------ Embouteillage ------------------
class TestEmbouteillage:
    def test_vide_la_cuve_et_reutilisable(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 20.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                              "date": _d(32), "volume_hl": 10,
                                              "densite_initiale": 1090})
        client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(30),
                                            "densite": 1050, "temperature": 32})
        r = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(8),
                                                       "nb_bouteilles": 1200, "format_l": 0.75,
                                                       "lot": f"TEST_LOT_{SUF}"})
        assert r.status_code == 200, r.text
        assert r.json()["volume_hl"] == round(1200 * 0.75 / 100, 2)

        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["statut"] == "vide" and cu["volume_hl"] == 0
        assert cu["cepage"] is None and cu["millesime"] is None
        assert cu["densite_initiale"] is None and cu["date_remplissage"] is None

        # La carte de cuve vide ne montre plus le dernier relevé / TAV / alertes
        lst = client.get(f"{API}/cuves").json()
        card = next(x for x in lst if x["id"] == c["id"])
        assert card["dernier_releve"] is None and card["tav_estime"] is None and card["alertes"] == []

        # Réutilisable, même pour un autre millésime
        p27 = mk_parcelle(client, created, millesime=2027)
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p27["id"], "cuve_id": c["id"],
                                                  "date": _d(2), "volume_hl": 6})
        assert r.status_code == 200, r.text
        assert r.json()["millesime"] == 2027
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["millesime"] == 2027 and cu["volume_hl"] == 6


# ------------------ Millésimes ------------------
class TestMillesimes:
    def test_list_millesimes(self, client):
        r = client.get(f"{API}/millesimes")
        assert r.status_code == 200
        vals = r.json()
        assert isinstance(vals, list) and 2026 in vals
        assert vals == sorted(vals, reverse=True)

    def test_filtrage_par_millesime(self, client, created):
        p26 = mk_parcelle(client, created, 2026)
        p27 = mk_parcelle(client, created, 2027)
        c26 = mk_cuve(client, created, 20.0)
        c27 = mk_cuve(client, created, 20.0)
        libre = mk_cuve(client, created, 20.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p26["id"], "cuve_id": c26["id"],
                                              "date": _d(32), "volume_hl": 5})
        client.post(f"{API}/vendanges", json={"parcelle_id": p27["id"], "cuve_id": c27["id"],
                                              "date": _d(2), "volume_hl": 5})

        ids26 = [x["id"] for x in client.get(f"{API}/cuves", params={"millesime": 2026}).json()]
        assert c26["id"] in ids26 and libre["id"] in ids26 and c27["id"] not in ids26
        ids27 = [x["id"] for x in client.get(f"{API}/cuves", params={"millesime": 2027}).json()]
        assert c27["id"] in ids27 and libre["id"] in ids27 and c26["id"] not in ids27

        pars27 = [x["id"] for x in client.get(f"{API}/parcelles", params={"millesime": 2027}).json()]
        assert p27["id"] in pars27 and p26["id"] not in pars27

        v27 = client.get(f"{API}/vendanges", params={"millesime": 2027}).json()
        assert all(v["millesime"] == 2027 for v in v27)
        assert any(v["cuve_id"] == c27["id"] for v in v27)

        d = client.get(f"{API}/dashboard", params={"millesime": 2027}).json()
        dids = [x["id"] for x in d["cuves"]]
        assert c26["id"] not in dids and c27["id"] in dids

    def test_millesime_different_dans_cuve_occupee(self, client, created):
        p26 = mk_parcelle(client, created, 2026)
        p27 = mk_parcelle(client, created, 2027)
        c = mk_cuve(client, created, 40.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p26["id"], "cuve_id": c["id"],
                                              "date": _d(32), "volume_hl": 5})
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p27["id"], "cuve_id": c["id"],
                                                  "date": _d(2), "volume_hl": 5})
        assert r.status_code == 400 and "2026" in r.json()["detail"]


# ------------------ Auth / erreurs ------------------
class TestAuthAndErrors:
    def test_no_token_401(self):
        assert requests.get(f"{API}/cuves").status_code == 401

    def test_bad_token_401(self):
        assert requests.get(f"{API}/cuves", headers={"Authorization": "Bearer nope"}).status_code == 401

    def test_vendange_cuve_inconnue_404(self, client, created):
        p = mk_parcelle(client, created)
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": "cuv_nope",
                                                  "date": _d(32), "volume_hl": 1})
        assert r.status_code == 404

    def test_analyse_cuve_inconnue_404(self, client):
        r = client.post(f"{API}/analyses", json={"cuve_id": "cuv_nope", "date": _d(12)})
        assert r.status_code == 404
