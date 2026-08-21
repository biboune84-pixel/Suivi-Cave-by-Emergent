"""Itération 3 — vérification des correctifs :
FIX1 POST /millesimes persistant, FIX2 DELETE vendange -> reset complet de la cuve,
FIX3 isolation des lots (Vinification) après embouteillage, FIX4 saisie non bloquée
(relevé/analyse/opération sur cuve sans vendange), + non-régression transfert/alertes/auth.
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
    reg = {"cuves": [], "parcelles": []}
    yield reg
    for cid in reg["cuves"]:
        client.delete(f"{API}/cuves/{cid}")
    for pid in reg["parcelles"]:
        client.delete(f"{API}/parcelles/{pid}")


def mk_parcelle(client, created, millesime=2026, cepage="Syrah"):
    r = client.post(f"{API}/parcelles", json={"nom": f"TEST3_P_{SUF}_{uuid.uuid4().hex[:4]}",
                                             "cepage": cepage, "surface_ha": 1.0, "millesime": millesime})
    assert r.status_code == 200, r.text
    p = r.json()
    created["parcelles"].append(p["id"])
    return p


def mk_cuve(client, created, capacite=20.0):
    r = client.post(f"{API}/cuves", json={"nom": f"TEST3_C_{SUF}_{uuid.uuid4().hex[:4]}",
                                          "capacite_hl": capacite, "materiau": "inox"})
    assert r.status_code == 200, r.text
    c = r.json()
    created["cuves"].append(c["id"])
    return c


def get_cuve(client, cid):
    r = client.get(f"{API}/cuves/{cid}")
    assert r.status_code == 200, r.text
    return r.json()


# ------------------ FIX 1 : millésimes persistés ------------------
class TestMillesimesPersistance:
    def test_post_millesime_persiste_et_apparait_dans_get(self, client):
        annee = _date.today().year + 1  # dans la plage autorisée (année courante + 2 max)
        r = client.post(f"{API}/millesimes", json={"annee": annee})
        assert r.status_code == 200, r.text
        assert annee in r.json(), r.json()
        # persistance : nouvelle requête GET
        g = client.get(f"{API}/millesimes")
        assert g.status_code == 200
        data = g.json()
        assert annee in data
        assert 2026 in data
        assert data == sorted(data, reverse=True)

    def test_post_millesime_idempotent(self, client):
        annee = _date.today().year + 2
        client.post(f"{API}/millesimes", json={"annee": annee})
        r = client.post(f"{API}/millesimes", json={"annee": annee})
        assert r.status_code == 200
        assert r.json().count(annee) == 1


# ------------------ FIX 2 : DELETE vendange -> reset cuve ------------------
class TestDeleteVendangeReset:
    def test_delete_derniere_vendange_reinitialise_la_cuve(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 20.0)
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                 "date": _d(36), "volume_hl": 12.0,
                                                 "densite_initiale": 1090.0})
        assert r.status_code == 200, r.text
        v = r.json()
        cu = get_cuve(client, c["id"])["cuve"]
        assert cu["statut"] == "fa" and cu["volume_hl"] == 12.0
        assert cu["vinification_id"]

        d = client.delete(f"{API}/vendanges/{v['id']}")
        assert d.status_code == 200, d.text
        detail = get_cuve(client, c["id"])
        cu = detail["cuve"]
        assert cu["volume_hl"] == 0
        assert cu["statut"] == "vide"
        assert cu["cepage"] is None
        assert cu["millesime"] is None
        assert cu["densite_initiale"] is None
        assert cu["date_remplissage"] is None
        assert cu["vinification_id"] is None
        assert detail["alertes"] == []
        assert detail["releves"] == []
        # la cuve réapparait dans la liste et sans dernier relevé
        lst = client.get(f"{API}/cuves").json()
        me = [x for x in lst if x["id"] == c["id"]][0]
        assert me["dernier_releve"] is None and me["nb_releves"] == 0 and me["alertes"] == []

    def test_delete_vendange_partielle_decremente_sans_reset(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 30.0)
        v1 = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(36), "volume_hl": 10.0}).json()
        v2 = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(34), "volume_hl": 8.0}).json()
        assert client.delete(f"{API}/vendanges/{v2['id']}").status_code == 200
        cu = get_cuve(client, c["id"])["cuve"]
        assert cu["volume_hl"] == 10.0
        assert cu["statut"] == "fa"
        assert cu["vinification_id"] is not None
        client.delete(f"{API}/vendanges/{v1['id']}")


# ------------------ FIX 3 : isolation des lots ------------------
class TestIsolationLots:
    def test_nouveau_lot_apres_embouteillage_naffiche_pas_lancien(self, client, created):
        p26 = mk_parcelle(client, created, 2026, "Grenache")
        p27 = mk_parcelle(client, created, 2027, "Mourvedre")
        c = mk_cuve(client, created, 25.0)

        client.post(f"{API}/vendanges", json={"parcelle_id": p26["id"], "cuve_id": c["id"],
                                             "date": _d(32), "volume_hl": 20.0,
                                             "densite_initiale": 1095.0})
        vinif1 = get_cuve(client, c["id"])["cuve"]["vinification_id"]
        assert vinif1
        client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(30),
                                            "densite": 1049.5, "temperature": 32.0})
        client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(28),
                                            "densite": 1049.0, "temperature": 33.0})
        client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(28), "tav": 6.0})
        client.post(f"{API}/operations", json={"cuve_id": c["id"], "date": _d(28), "type": "remontage"})
        d1 = get_cuve(client, c["id"])
        assert len(d1["releves"]) == 2 and len(d1["analyses"]) == 1 and len(d1["operations"]) == 1
        assert len(d1["alertes"]) >= 1  # temp 33°C

        # embouteillage : clôture du cycle + cuve vidée
        e = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(8),
                                                       "nb_bouteilles": 2000})
        assert e.status_code == 200, e.text
        cu = get_cuve(client, c["id"])["cuve"]
        assert cu["statut"] == "vide" and cu["volume_hl"] == 0 and cu["vinification_id"] is None

        # nouvelle vendange millésime 2027 dans la même cuve
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p27["id"], "cuve_id": c["id"],
                                                 "date": _d(2), "volume_hl": 15.0,
                                                 "densite_initiale": 1088.0})
        assert r.status_code == 200, r.text
        d2 = get_cuve(client, c["id"])
        assert d2["cuve"]["vinification_id"] != vinif1
        assert d2["cuve"]["millesime"] == 2027
        assert d2["releves"] == [], d2["releves"]
        assert d2["analyses"] == []
        assert d2["operations"] == []
        assert d2["alertes"] == []
        assert d2["tav_estime"] is None
        assert len(d2["vendanges"]) == 1 and d2["vendanges"][0]["millesime"] == 2027
        # la carte de la liste ne montre rien de l'ancien lot
        me = [x for x in client.get(f"{API}/cuves").json() if x["id"] == c["id"]][0]
        assert me["dernier_releve"] is None and me["nb_releves"] == 0 and me["alertes"] == []
        # historique consultable
        assert any(h["id"] == vinif1 for h in d2["historique_vinifications"])
        vl = client.get(f"{API}/vinifications").json()
        old = [v for v in vl if v["id"] == vinif1]
        assert old and old[0]["cloturee"] is True and old[0]["millesime"] == 2026
        det = client.get(f"{API}/vinifications/{vinif1}")
        assert det.status_code == 200
        dj = det.json()
        assert len(dj["releves"]) == 2 and len(dj["analyses"]) == 1 and len(dj["embouteillages"]) == 1


# ------------------ Saisie autorisée sur une cuve sans vendange ------------------
class TestSaisieSansVendange:
    def test_releve_analyse_operation_sur_cuve_vide(self, client, created):
        c = mk_cuve(client, created, 15.0)
        for path, body in [
            ("releves", {"date": _d(24), "densite": 1080.0, "temperature": 22.0}),
            ("analyses", {"date": _d(24), "tav": 3.0}),
            ("operations", {"date": _d(24), "type": "pigeage"}),
        ]:
            r = client.post(f"{API}/{path}", json={"cuve_id": c["id"], **body})
            assert r.status_code == 200, r.text
            assert r.json()["vinification_id"]
        d = get_cuve(client, c["id"])
        assert d["vinification"] is not None
        assert len(d["releves"]) == 1 and len(d["analyses"]) == 1 and len(d["operations"]) == 1

    def test_embouteillage_sur_cuve_sans_vendange(self, client, created):
        c = mk_cuve(client, created, 10.0)
        e = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(6),
                                                      "nb_bouteilles": 100})
        assert e.status_code == 400, e.text
        assert "est vide" in e.json()["detail"]


# ------------------ Non-régression opérations / transfert ------------------
class TestOperationsTransfert:
    def test_soutirage_avec_perte_et_transfert(self, client, created):
        p = mk_parcelle(client, created)
        src = mk_cuve(client, created, 20.0)
        dst = mk_cuve(client, created, 20.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": src["id"],
                                             "date": _d(26), "volume_hl": 18.0,
                                             "densite_initiale": 1092.0})
        vid = get_cuve(client, src["id"])["cuve"]["vinification_id"]
        o = client.post(f"{API}/operations", json={"cuve_id": src["id"], "date": _d(12),
                                                  "type": "soutirage", "perte_lies_hl": 1.5,
                                                  "cuve_destination_id": dst["id"]})
        assert o.status_code == 200, o.text
        assert o.json()["volume_transfere_hl"] == 16.5
        s = get_cuve(client, src["id"])["cuve"]
        assert s["volume_hl"] == 0 and s["statut"] == "vide" and s["vinification_id"] is None
        dd = get_cuve(client, dst["id"])
        assert dd["cuve"]["volume_hl"] == 16.5 and dd["cuve"]["vinification_id"] == vid
        assert dd["pertes_lies_hl"] == 1.5
        # parcours de la vinification
        v = client.get(f"{API}/vinifications/{vid}").json()["vinification"]
        assert v["cuve_id"] == dst["id"]
        assert len(v["parcours"]) == 2 and v["parcours"][-1]["cuve_id"] == dst["id"]

    def test_perte_superieure_au_volume_refusee(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 10.0)
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                             "date": _d(26), "volume_hl": 4.0})
        r = client.post(f"{API}/operations", json={"cuve_id": c["id"], "date": _d(12),
                                                  "type": "soutirage", "perte_lies_hl": 5.0})
        assert r.status_code == 400
        assert "Perte de lies" in r.json()["detail"]


# ------------------ Non-régression contrôles vendange ------------------
class TestControlesVendange:
    def test_cuve_pleine_refusee_et_poids_optionnel(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, 10.0)
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                 "date": _d(36), "volume_hl": 10.0})
        assert r.status_code == 200, r.text
        assert r.json()["poids_kg"] is None
        r2 = client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                  "date": _d(34), "volume_hl": 1.0})
        assert r2.status_code == 400
        assert "pleine" in r2.json()["detail"]

    def test_millesime_different_dans_cuve_occupee_refuse(self, client, created):
        p26 = mk_parcelle(client, created, 2026)
        p27 = mk_parcelle(client, created, 2027)
        c = mk_cuve(client, created, 30.0)
        assert client.post(f"{API}/vendanges", json={"parcelle_id": p26["id"], "cuve_id": c["id"],
                                                    "date": _d(36), "volume_hl": 5.0}).status_code == 200
        r = client.post(f"{API}/vendanges", json={"parcelle_id": p27["id"], "cuve_id": c["id"],
                                                 "date": _d(4), "volume_hl": 5.0})
        assert r.status_code == 400
        assert "2026" in r.json()["detail"]


# ------------------ Dashboard / auth ------------------
class TestDashboardAuth:
    def test_dashboard_millesime(self, client, created):
        r = client.get(f"{API}/dashboard", params={"millesime": 2026})
        assert r.status_code == 200
        d = r.json()
        for k in ["nb_cuves", "en_fa", "volume_total_hl", "total_alertes", "nb_vinifications",
                  "nb_vinifications_cloturees", "poids_vendange_kg", "cuves"]:
            assert k in d
        assert isinstance(d["cuves"], list)
        assert all("_id" not in c for c in d["cuves"])

    def test_401_sans_token(self):
        for path in ["/cuves", "/vinifications", "/millesimes", "/dashboard", "/analyses"]:
            r = requests.get(f"{API}{path}")
            assert r.status_code == 401, f"{path} -> {r.status_code}"

    def test_401_token_invalide(self):
        r = requests.get(f"{API}/cuves", headers={"Authorization": "Bearer nope_invalid"})
        assert r.status_code == 401
