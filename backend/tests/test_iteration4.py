"""Itération 4 — verrouillages temporels (check_date) + historique de cycle (/vinifications/{id}).

Modules couverts : POST /releves, /analyses, /operations, /embouteillages, /vendanges, /maturites
et GET /vinifications, /vinifications/{id}.
"""
import os
import uuid
import requests
import pytest
from dotenv import dotenv_values
from datetime import date as _date, timedelta as _td


def _d(n):
    """Date relative : n jours avant aujourd'hui (n<0 => futur)."""
    return (_date.today() - _td(days=n)).isoformat()


TODAY = _d(0)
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
    r = client.post(f"{API}/parcelles", json={"nom": f"TEST4_P_{SUF}_{uuid.uuid4().hex[:4]}",
                                              "cepage": cepage, "surface_ha": 1.0, "millesime": millesime})
    assert r.status_code == 200, r.text
    p = r.json()
    created["parcelles"].append(p["id"])
    return p


def mk_cuve(client, created, capacite=20.0):
    r = client.post(f"{API}/cuves", json={"nom": f"TEST4_C_{SUF}_{uuid.uuid4().hex[:4]}",
                                          "capacite_hl": capacite, "materiau": "inox"})
    assert r.status_code == 200, r.text
    c = r.json()
    created["cuves"].append(c["id"])
    return c


def mk_lot(client, created, jours=5, volume=10.0):
    """Cuve + parcelle + vendange datée de `jours` jours avant aujourd'hui."""
    p = mk_parcelle(client, created)
    c = mk_cuve(client, created)
    r = client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                              "date": _d(jours), "volume_hl": volume,
                                              "densite_initiale": 1090})
    assert r.status_code == 200, r.text
    return c, p, r.json()


# ---------- Verrou chronologique : antérieur à la mise en cuve ----------
class TestVerrouAnterieur:
    def test_releve_avant_mise_en_cuve_refuse(self, client, created):
        c, _, _ = mk_lot(client, created, jours=5)
        r = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(7),
                                                "densite": 1050, "temperature": 24})
        assert r.status_code == 400, r.text
        assert "antérieure à la mise en cuve" in r.json()["detail"]
        assert _d(5) in r.json()["detail"]
        # rien n'a été créé
        got = client.get(f"{API}/releves", params={"cuve_id": c["id"]})
        assert got.status_code == 200
        assert [x for x in got.json() if x["date"] == _d(7)] == []

    def test_releve_le_jour_de_mise_en_cuve_accepte(self, client, created):
        c, _, _ = mk_lot(client, created, jours=5)
        r = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(5),
                                                "densite": 1080, "temperature": 22})
        assert r.status_code == 200, r.text
        assert r.json()["date"] == _d(5)
        got = client.get(f"{API}/releves", params={"cuve_id": c["id"]}).json()
        assert any(x["id"] == r.json()["id"] and x["densite"] == 1080 for x in got)

    def test_analyse_avant_mise_en_cuve_refuse(self, client, created):
        c, _, _ = mk_lot(client, created, jours=4)
        r = client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(6), "ph": 3.4})
        assert r.status_code == 400, r.text
        assert "antérieure à la mise en cuve" in r.json()["detail"]

    def test_operation_avant_mise_en_cuve_refuse(self, client, created):
        c, _, _ = mk_lot(client, created, jours=4)
        r = client.post(f"{API}/operations", json={"cuve_id": c["id"], "date": _d(9),
                                                   "type": "remontage"})
        assert r.status_code == 400, r.text
        assert "antérieure à la mise en cuve" in r.json()["detail"]

    def test_embouteillage_avant_mise_en_cuve_refuse(self, client, created):
        c, _, _ = mk_lot(client, created, jours=3)
        r = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(10),
                                                       "nb_bouteilles": 100, "format_l": 0.75})
        assert r.status_code == 400, r.text
        assert "antérieure à la mise en cuve" in r.json()["detail"]
        # la cuve n'a pas été vidée
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["volume_hl"] == 10.0
        assert cu["statut"] != "vide"


# ---------- Verrou futur ----------
class TestVerrouFutur:
    def test_releve_futur_refuse(self, client, created):
        c, _, _ = mk_lot(client, created, jours=3)
        r = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(-1),
                                                "densite": 1020, "temperature": 25})
        assert r.status_code == 400, r.text
        assert "futur" in r.json()["detail"]

    def test_analyse_future_refusee(self, client, created):
        c, _, _ = mk_lot(client, created, jours=3)
        r = client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(-2), "ph": 3.5})
        assert r.status_code == 400 and "futur" in r.json()["detail"]

    def test_operation_future_refusee(self, client, created):
        c, _, _ = mk_lot(client, created, jours=3)
        r = client.post(f"{API}/operations", json={"cuve_id": c["id"], "date": _d(-3),
                                                   "type": "remontage"})
        assert r.status_code == 400 and "futur" in r.json()["detail"]

    def test_embouteillage_futur_refuse(self, client, created):
        c, _, _ = mk_lot(client, created, jours=3)
        r = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(-1),
                                                       "nb_bouteilles": 10, "format_l": 0.75})
        assert r.status_code == 400 and "futur" in r.json()["detail"]

    def test_vendange_future_refusee(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created)
        r = client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                                  "date": _d(-1), "volume_hl": 5.0})
        assert r.status_code == 400, r.text
        assert "futur" in r.json()["detail"]
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["statut"] == "vide" and (cu["volume_hl"] or 0) == 0

    def test_maturite_future_refusee(self, client, created):
        p = mk_parcelle(client, created)
        r = client.post(f"{API}/maturites", json={"parcelle_id": p["id"], "date": _d(-5),
                                                  "sucre_gl": 210})
        assert r.status_code == 400 and "futur" in r.json()["detail"]
        assert client.get(f"{API}/maturites", params={"parcelle_id": p["id"]}).json() == []

    def test_maturite_aujourdhui_acceptee(self, client, created):
        p = mk_parcelle(client, created)
        r = client.post(f"{API}/maturites", json={"parcelle_id": p["id"], "date": TODAY,
                                                  "sucre_gl": 202})
        assert r.status_code == 200, r.text
        got = client.get(f"{API}/maturites", params={"parcelle_id": p["id"]}).json()
        assert len(got) == 1 and got[0]["date"] == TODAY
        assert got[0]["tav_potentiel"] == round(202 / 16.83, 1)


# ---------- Verrou cycle clôturé + réouverture ----------
class TestCycleCloture:
    def test_saisie_apres_embouteillage_refusee_puis_nouveau_cycle(self, client, created):
        c, p, _ = mk_lot(client, created, jours=6)
        vid1 = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]["vinification_id"]
        emb = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(2),
                                                         "nb_bouteilles": 1200, "format_l": 0.75})
        assert emb.status_code == 200, emb.text
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["statut"] == "vide" and cu["vinification_id"] is None

        # saisie sur l'ancien cycle clôturé (via vinification_id direct impossible :
        # on vérifie que le cycle est bien marqué clôturé)
        v1 = client.get(f"{API}/vinifications/{vid1}").json()["vinification"]
        assert v1["cloturee"] is True and v1["date_fin"] == _d(2)

        # une nouvelle saisie sur la cuve rouvre un NOUVEAU cycle daté du jour de saisie
        r = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": TODAY,
                                                "densite": 1000, "temperature": 20})
        assert r.status_code == 200, r.text
        cu2 = client.get(f"{API}/cuves/{c['id']}").json()
        vid2 = cu2["cuve"]["vinification_id"]
        assert vid2 and vid2 != vid1
        assert cu2["vinification"]["date_debut"] == TODAY
        assert cu2["vinification"]["cloturee"] is False
        # isolation : le nouveau cycle ne contient que le nouveau relevé
        assert [x["id"] for x in cu2["releves"]] == [r.json()["id"]]

    def test_nouveau_cycle_date_de_la_saisie_apres_cloture(self, client, created):
        """Après clôture, une saisie antérieure à la mise en bouteille est refusée ;
        une saisie postérieure ouvre un nouveau cycle daté de cette saisie."""
        c, _, _ = mk_lot(client, created, jours=6)
        emb = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(3),
                                                         "nb_bouteilles": 500, "format_l": 0.75})
        assert emb.status_code == 200, emb.text
        ko = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(4),
                                                 "densite": 1010, "temperature": 21})
        assert ko.status_code == 400, ko.text
        assert "mis en bouteille" in ko.json()["detail"]
        ok = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(1),
                                                 "densite": 1010, "temperature": 21})
        assert ok.status_code == 200, ok.text
        v = client.get(f"{API}/cuves/{c['id']}").json()["vinification"]
        assert v["date_debut"] == _d(1) and v["cloturee"] is False


# ---------- Cycle créé à la volée ----------
class TestCycleALaVolee:
    def test_releve_cuve_vide_cree_cycle_date_du_jour(self, client, created):
        c = mk_cuve(client, created)
        r = client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": TODAY,
                                                "densite": 1085, "temperature": 23})
        assert r.status_code == 200, r.text
        d = client.get(f"{API}/cuves/{c['id']}").json()
        assert d["vinification"]["date_debut"] == TODAY
        assert d["vinification"]["id"] == r.json()["vinification_id"]

    def test_saisie_anterieure_apres_cycle_a_la_volee_refusee(self, client, created):
        c = mk_cuve(client, created)
        r1 = client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(2), "ph": 3.3})
        assert r1.status_code == 200, r1.text
        v = client.get(f"{API}/cuves/{c['id']}").json()["vinification"]
        assert v["date_debut"] == _d(2)
        # postérieure -> OK
        r2 = client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(1), "ph": 3.35})
        assert r2.status_code == 200, r2.text
        # antérieure -> refusée
        r3 = client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(4), "ph": 3.4})
        assert r3.status_code == 400 and "antérieure" in r3.json()["detail"]

    # NB : le cas « relevé futur sur cuve vide » est couvert dans test_iteration4_bugs.py
    # (effet de bord : cycle orphelin daté dans le futur qui verrouille la cuve).


# ---------- Vendange : cuve déjà occupée ----------
class TestVendangeCuveOccupee:
    def test_2e_vendange_anterieure_refusee(self, client, created):
        c, p, _ = mk_lot(client, created, jours=4, volume=8.0)
        r = client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                                  "date": _d(6), "volume_hl": 5.0})
        assert r.status_code == 400, r.text
        assert "antérieure à la mise en cuve" in r.json()["detail"]
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["volume_hl"] == 8.0

    def test_2e_vendange_posterieure_acceptee(self, client, created):
        c, p, _ = mk_lot(client, created, jours=4, volume=8.0)
        r = client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                                  "date": _d(2), "volume_hl": 5.0})
        assert r.status_code == 200, r.text
        cu = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cu["volume_hl"] == 13.0

    def test_cuve_pleine_refusee(self, client, created):
        p = mk_parcelle(client, created)
        c = mk_cuve(client, created, capacite=10.0)
        assert client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                                     "date": _d(3), "volume_hl": 10.0}).status_code == 200
        r = client.post(f"{API}/vendanges", json={"cuve_id": c["id"], "parcelle_id": p["id"],
                                                  "date": _d(2), "volume_hl": 1.0})
        assert r.status_code == 400 and "pleine" in r.json()["detail"]


# ---------- Historique de cycle ----------
class TestHistoriqueCycle:
    def test_detail_vinification_complet(self, client, created):
        c, p, vend = mk_lot(client, created, jours=6, volume=12.0)
        vid = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]["vinification_id"]
        assert client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(5),
                                                   "densite": 1070, "temperature": 25}).status_code == 200
        assert client.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(3),
                                                   "densite": 1010, "temperature": 26}).status_code == 200
        assert client.post(f"{API}/operations", json={"cuve_id": c["id"], "date": _d(2),
                                                      "type": "soutirage",
                                                      "perte_lies_hl": 1.0}).status_code == 200
        assert client.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(2),
                                                    "ph": 3.5, "so2_libre": 25}).status_code == 200
        emb = client.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(1),
                                                         "nb_bouteilles": 1400, "format_l": 0.75})
        assert emb.status_code == 200, emb.text

        d = client.get(f"{API}/vinifications/{vid}")
        assert d.status_code == 200, d.text
        d = d.json()
        v = d["vinification"]
        assert v["id"] == vid and v["cloturee"] is True
        assert v["date_debut"] == _d(6) and v["date_fin"] == _d(1)
        assert v["densite_initiale"] == 1090
        assert len(d["releves"]) == 2 and d["releves"][0]["date"] == _d(5)
        assert len(d["operations"]) == 1 and d["operations"][0]["perte_lies_hl"] == 1.0
        assert len(d["analyses"]) == 1 and d["analyses"][0]["ph"] == 3.5
        assert len(d["vendanges"]) == 1 and d["vendanges"][0]["id"] == vend["id"]
        assert len(d["embouteillages"]) == 1 and d["embouteillages"][0]["nb_bouteilles"] == 1400
        # parcours : mise en cuve + soutirage éventuel + mise en bouteille
        motifs = [p_["motif"] for p_ in v["parcours"]]
        assert "mise en cuve" in motifs and "mise en bouteille" in motifs
        assert "_id" not in v

    def test_liste_vinifications_et_filtre_millesime(self, client, created):
        c, _, _ = mk_lot(client, created, jours=3)
        vid = client.get(f"{API}/cuves/{c['id']}").json()["cuve"]["vinification_id"]
        all_v = client.get(f"{API}/vinifications").json()
        assert any(v["id"] == vid for v in all_v)
        m2026 = client.get(f"{API}/vinifications", params={"millesime": 2026}).json()
        assert any(v["id"] == vid for v in m2026)
        assert all(v["millesime"] == 2026 for v in m2026)
        m2099 = client.get(f"{API}/vinifications", params={"millesime": 2099}).json()
        assert m2099 == []

    def test_vinification_inconnue_404(self, client):
        r = client.get(f"{API}/vinifications/{uuid.uuid4().hex}")
        assert r.status_code == 404

    def test_vinification_sans_token_401(self):
        r = requests.get(f"{API}/vinifications")
        assert r.status_code == 401
        r2 = requests.get(f"{API}/vinifications", headers={"Authorization": "Bearer bad"})
        assert r2.status_code == 401
