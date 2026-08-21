"""Backend API tests for the Vendange (wine harvest tracking) app.
Covers auth, isolation, parcelles, maturite, cuves, vendanges, releves,
analyses, operations, embouteillages, dashboard and assistant history.
"""
import os
import time
import uuid
import requests
import pytest

from datetime import date as _date, timedelta as _td


def _d(n):
    """Date relative (n jours avant aujourd'hui) — les saisies futures sont refusées."""
    return (_date.today() - _td(days=n)).isoformat()


BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://wine-production-2.preview.emergentagent.com").rstrip("/")
TOKEN = "test_session_vigneron_2026"
API = f"{BASE_URL}/api"


# ------------------ Fixtures ------------------
@pytest.fixture(scope="session")
def client():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def anon():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def second_user():
    """Create a second user + session via mongosh, return a requests session."""
    import subprocess, json as _json
    uid = f"test-user-secondary-{uuid.uuid4().hex[:6]}"
    tok = f"test_session_secondary_{uuid.uuid4().hex[:6]}"
    script = f"""
use('test_database');
db.users.insertOne({{user_id:'{uid}',email:'secondary@domaine-test.fr',name:'Secondary',tenant_id:'domaine-test.fr',created_at:new Date()}});
db.domaines.updateOne({{domaine:'domaine-test.fr'}},{{$set:{{actif:true,nom:'Domaine Test'}}}},{{upsert:true}});
db.user_sessions.insertOne({{user_id:'{uid}',session_token:'{tok}',expires_at:new Date(Date.now()+7*86400000),created_at:new Date()}});
"""
    subprocess.run(["mongosh", "--quiet", "--eval", script], check=True, capture_output=True)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    s.user_id = uid  # type: ignore
    yield s
    # cleanup
    cleanup = f"""
use('test_database');
db.users.deleteOne({{user_id:'{uid}'}});
db.user_sessions.deleteMany({{user_id:'{uid}'}});
db.parcelles.deleteMany({{user_id:'{uid}'}});
db.cuves.deleteMany({{user_id:'{uid}'}});
"""
    subprocess.run(["mongosh", "--quiet", "--eval", cleanup], capture_output=True)


# ------------------ Auth ------------------
class TestAuth:
    def test_me_ok(self, client):
        r = client.get(f"{API}/auth/me")
        assert r.status_code == 200
        d = r.json()
        assert d["user_id"] == "test-user-vigneron"
        assert d["email"] == "vigneron.test@pourra.fr"
        assert d["tenant_id"] == "pourra.fr"

    def test_me_unauth(self, anon):
        r = anon.get(f"{API}/auth/me")
        assert r.status_code == 401

    def test_protected_routes_require_auth(self, anon):
        for path in ["/cuves", "/dashboard", "/releves", "/parcelles", "/maturites", "/vendanges", "/analyses", "/operations", "/embouteillages", "/assistant/history"]:
            r = anon.get(f"{API}{path}")
            assert r.status_code == 401, f"{path} should require auth, got {r.status_code}"


# ------------------ Parcelles / Maturité ------------------
class TestParcellesMaturite:
    def test_create_list_parcelle(self, client):
        r = client.post(f"{API}/parcelles", json={"nom": "TEST_Parc_1", "cepage": "Merlot", "millesime": 2026, "surface_ha": 1.2})
        assert r.status_code == 200
        p = r.json()
        assert p["nom"] == "TEST_Parc_1" and p["cepage"] == "Merlot"
        pid = p["id"]
        lst = client.get(f"{API}/parcelles").json()
        assert any(x["id"] == pid for x in lst)
        # store for later
        pytest.parcelle_id = pid

    def test_create_maturite_computes_tav(self, client):
        pid = pytest.parcelle_id
        r = client.post(f"{API}/maturites", json={"parcelle_id": pid, "date": _d(26), "sucre_gl": 210})
        assert r.status_code == 200
        m = r.json()
        assert m["tav_potentiel"] == round(210 / 16.83, 1)  # ~12.5
        pytest.maturite_id = m["id"]

    def test_delete_parcelle_cascades_maturites(self, client):
        pid = pytest.parcelle_id
        del_r = client.delete(f"{API}/parcelles/{pid}")
        assert del_r.status_code == 200
        maturites = client.get(f"{API}/maturites?parcelle_id={pid}").json()
        assert maturites == []


# ------------------ Cuves lifecycle ------------------
class TestCuvesLifecycle:
    def test_create_cuve(self, client):
        r = client.post(f"{API}/cuves", json={"nom": f"TEST_Cuve_{uuid.uuid4().hex[:4]}", "capacite_hl": 50, "materiau": "inox"})
        assert r.status_code == 200
        c = r.json()
        assert c["statut"] == "vide" and c["volume_hl"] == 0
        pytest.cuve_id = c["id"]
        pytest.cuve_nom = c["nom"]

    def test_list_cuves_has_aggregates(self, client):
        lst = client.get(f"{API}/cuves").json()
        found = [c for c in lst if c["id"] == pytest.cuve_id][0]
        assert "dernier_releve" in found and "nb_releves" in found and "tav_estime" in found and "alertes" in found

    def test_create_parcelle_for_vendange(self, client):
        r = client.post(f"{API}/parcelles", json={"nom": "TEST_Parc_Vend", "cepage": "Syrah", "millesime": 2026})
        assert r.status_code == 200
        pytest.parcelle_id2 = r.json()["id"]

    def test_vendange_updates_cuve(self, client):
        r = client.post(f"{API}/vendanges", json={
            "parcelle_id": pytest.parcelle_id2, "cuve_id": pytest.cuve_id,
            "date": _d(24), "poids_kg": 1500, "volume_hl": 10, "densite_initiale": 1090
        })
        assert r.status_code == 200
        # verify cuve changed
        detail = client.get(f"{API}/cuves/{pytest.cuve_id}").json()
        c = detail["cuve"]
        assert c["statut"] == "fa"
        assert c["volume_hl"] == 10
        assert c["cepage"] == "Syrah"
        assert c["millesime"] == 2026
        assert c["densite_initiale"] == 1090

    def test_releve_and_tav_estime(self, client):
        # first releve
        r = client.post(f"{API}/releves", json={"cuve_id": pytest.cuve_id, "date": _d(22), "densite": 1085, "temperature": 22})
        assert r.status_code == 200
        r2 = client.post(f"{API}/releves", json={"cuve_id": pytest.cuve_id, "date": _d(20), "densite": 1050, "temperature": 24})
        assert r2.status_code == 200
        detail = client.get(f"{API}/cuves/{pytest.cuve_id}").json()
        expected_tav = round((1090 - 1050) / 7.6, 1)
        assert detail["tav_estime"] == expected_tav
        # rapid fall alert (delta > 15: 1085-1050 = 35)
        titres = [a["titre"] for a in detail["alertes"]]
        assert any("rapide" in t.lower() for t in titres)

    def test_releve_high_temp_alert(self, client):
        client.post(f"{API}/releves", json={"cuve_id": pytest.cuve_id, "date": _d(18), "densite": 1048, "temperature": 32})
        detail = client.get(f"{API}/cuves/{pytest.cuve_id}").json()
        assert any("Température" in a["titre"] for a in detail["alertes"])

    def test_releve_stuck_fermentation(self, client):
        # Two stable high densities => stuck alert
        # Create new cuve to isolate
        c = client.post(f"{API}/cuves", json={"nom": f"TEST_Stuck_{uuid.uuid4().hex[:4]}", "capacite_hl": 20, "materiau": "inox"}).json()
        cid = c["id"]
        p = client.post(f"{API}/parcelles", json={"nom": f"TEST_PS_{uuid.uuid4().hex[:4]}", "cepage": "Syrah", "millesime": 2026}).json()
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": cid,
                                             "date": _d(24), "volume_hl": 10, "densite_initiale": 1090})
        client.put(f"{API}/cuves/{cid}", json={"statut": "fa"})
        client.post(f"{API}/releves", json={"cuve_id": cid, "date": _d(16), "densite": 1030, "temperature": 22})
        client.post(f"{API}/releves", json={"cuve_id": cid, "date": _d(14), "densite": 1030, "temperature": 22})
        detail = client.get(f"{API}/cuves/{cid}").json()
        # delta=0 < 1, densite>1005 -> stuck
        assert any("blo" in a["titre"].lower() for a in detail["alertes"])
        client.delete(f"{API}/cuves/{cid}")

    def test_releve_fin_fa(self, client):
        c = client.post(f"{API}/cuves", json={"nom": f"TEST_Finfa_{uuid.uuid4().hex[:4]}", "capacite_hl": 20, "materiau": "inox"}).json()
        cid = c["id"]
        p = client.post(f"{API}/parcelles", json={"nom": f"TEST_PF_{uuid.uuid4().hex[:4]}", "cepage": "Syrah", "millesime": 2026}).json()
        client.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": cid,
                                             "date": _d(24), "volume_hl": 10, "densite_initiale": 1090})
        client.put(f"{API}/cuves/{cid}", json={"statut": "fa"})
        client.post(f"{API}/releves", json={"cuve_id": cid, "date": _d(16), "densite": 1000, "temperature": 22})
        client.post(f"{API}/releves", json={"cuve_id": cid, "date": _d(14), "densite": 993, "temperature": 22})
        detail = client.get(f"{API}/cuves/{cid}").json()
        assert any("Fin de fermentation" in a["titre"] for a in detail["alertes"])
        client.delete(f"{API}/cuves/{cid}")

    def test_analyse_create(self, client):
        r = client.post(f"{API}/analyses", json={
            "cuve_id": pytest.cuve_id, "date": _d(16), "tav": 12.5,
            "sucres_residuels": 3, "acidite_volatile": 0.4, "ph": 3.5,
            "acide_malique": 2.1, "so2_libre": 25, "so2_total": 80
        })
        assert r.status_code == 200
        detail = client.get(f"{API}/cuves/{pytest.cuve_id}").json()
        assert len(detail["analyses"]) >= 1

    def test_operation_types(self, client):
        r = client.get(f"{API}/operations/types")
        assert r.status_code == 200
        types = r.json()
        for expected in ["remontage", "soutirage", "pigeage"]:
            assert expected in types

    def test_soutirage_perte_lies(self, client):
        # cuve currently has volume 10
        detail_before = client.get(f"{API}/cuves/{pytest.cuve_id}").json()
        vol_before = detail_before["cuve"]["volume_hl"]
        r = client.post(f"{API}/operations", json={
            "cuve_id": pytest.cuve_id, "date": _d(12), "type": "soutirage",
            "perte_lies_hl": 0.5, "notes": "TEST soutirage"
        })
        assert r.status_code == 200
        detail_after = client.get(f"{API}/cuves/{pytest.cuve_id}").json()
        assert detail_after["cuve"]["volume_hl"] == round(vol_before - 0.5, 2)
        assert detail_after["pertes_lies_hl"] >= 0.5

    def test_update_cuve_statut(self, client):
        r = client.put(f"{API}/cuves/{pytest.cuve_id}", json={"statut": "elevage"})
        assert r.status_code == 200 and r.json()["statut"] == "elevage"

    def test_embouteillage(self, client):
        r = client.post(f"{API}/embouteillages", json={
            "cuve_id": pytest.cuve_id, "date": _d(8),
            "nb_bouteilles": 1000, "format_l": 0.75, "lot": "TEST_L1"
        })
        assert r.status_code == 200
        e = r.json()
        assert e["volume_hl"] == round(1000 * 0.75 / 100, 2)  # 7.5
        c = client.get(f"{API}/cuves/{pytest.cuve_id}").json()["cuve"]
        # Itération 2 : après embouteillage la cuve est vidée et redevient disponible
        assert c["statut"] == "vide" and c["volume_hl"] == 0
        assert c["cepage"] is None and c["millesime"] is None
        assert c["densite_initiale"] is None and c["date_remplissage"] is None

    def test_dashboard(self, client):
        r = client.get(f"{API}/dashboard")
        assert r.status_code == 200
        d = r.json()
        for k in ["nb_cuves", "en_fa", "en_fml", "volume_total_hl", "total_alertes", "poids_vendange_kg", "cuves"]:
            assert k in d

    def test_delete_cuve_cascade(self, client):
        r = client.delete(f"{API}/cuves/{pytest.cuve_id}")
        assert r.status_code == 200
        r2 = client.get(f"{API}/cuves/{pytest.cuve_id}")
        assert r2.status_code == 404
        # cleanup parcelle
        client.delete(f"{API}/parcelles/{pytest.parcelle_id2}")


# ------------------ Isolation ------------------
class TestIsolation:
    def test_second_user_cannot_see_first(self, client, second_user):
        # first user creates parcelle
        p = client.post(f"{API}/parcelles", json={"nom": "TEST_Isol_P", "cepage": "Merlot", "millesime": 2026}).json()
        c = client.post(f"{API}/cuves", json={"nom": "TEST_Isol_C", "capacite_hl": 30, "materiau": "inox"}).json()
        # second user lists
        parcelles2 = second_user.get(f"{API}/parcelles").json()
        cuves2 = second_user.get(f"{API}/cuves").json()
        assert not any(x["id"] == p["id"] for x in parcelles2)
        assert not any(x["id"] == c["id"] for x in cuves2)
        # detail from wrong user -> 404
        r = second_user.get(f"{API}/cuves/{c['id']}")
        assert r.status_code == 404
        # cleanup
        client.delete(f"{API}/cuves/{c['id']}")
        client.delete(f"{API}/parcelles/{p['id']}")


# ------------------ Assistant ------------------
class TestAssistant:
    def test_history_ok(self, client):
        r = client.get(f"{API}/assistant/history")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_assistant_stream(self, client):
        # short prompt - stream and check for delta events
        with client.post(f"{API}/assistant", json={"message": "Réponds en un mot: bonjour."}, stream=True, timeout=60) as r:
            assert r.status_code == 200
            got_delta = False
            got_done = False
            for line in r.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data:"):
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        got_done = True
                        break
                    if '"delta"' in payload:
                        got_delta = True
                    if '"error"' in payload:
                        pytest.fail(f"Assistant returned error: {payload}")
            assert got_delta and got_done
