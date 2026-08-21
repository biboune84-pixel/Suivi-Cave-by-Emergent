"""Itération 7 — vérification des 3 correctifs issus de l'itération 6.
CORRECTIF A : DELETE /api/millesimes/{annee} -> 404 (inexistant / autre domaine), 200 légitime, 400 si données.
CORRECTIF B : normalisation (BeforeValidator) AVANT validation -> nom '   ' = 422, nom entouré d'espaces strippé.
CORRECTIF C : delete_vendange relit la cuve avec le filtre tenant_id (pas d'impact cross-domaine).
Les tests provisionnent leurs propres données et les suppriment ensuite.
"""
import os
import subprocess
import uuid
from datetime import date, timedelta

import pytest
import requests
from dotenv import dotenv_values

frontend_env = dotenv_values("/app/frontend/.env")
BASE = (os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")).rstrip("/")
API = f"{BASE}/api"
TOK_VIGNERON = "test_session_vigneron_2026"
TOK_CHEF = "test_session_chefcave"
TOK_INTRUS = "test_session_intrus"
TODAY = date.today()
DB = dotenv_values("/app/backend/.env")["DB_NAME"]


def _d(n=0):
    return (TODAY + timedelta(days=n)).isoformat()


def mongo(script):
    subprocess.run(["mongosh", "--quiet", "--eval", f"use('{DB}');{script}"],
                   check=True, capture_output=True)


def session(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def vigneron():
    return session(TOK_VIGNERON)


@pytest.fixture(scope="module")
def amay():
    """Utilisateur du 2e domaine autorisé amayconsulting.fr (créé puis nettoyé)."""
    uid = f"TEST7-user-{uuid.uuid4().hex[:8]}"
    tok = f"test_session_amay_{uuid.uuid4().hex[:8]}"
    email = f"qa.test.{uuid.uuid4().hex[:6]}@amayconsulting.fr"
    exp = "new Date(Date.now()+7*24*3600*1000)"
    mongo(f"db.users.insertOne({{user_id:'{uid}',email:'{email}',name:'QA AMay',"
          f"tenant_id:'amayconsulting.fr',created_at:new Date()}});"
          f"db.user_sessions.insertOne({{user_id:'{uid}',session_token:'{tok}',"
          f"expires_at:{exp},created_at:new Date()}});")
    s = session(tok)
    s.email = email
    yield s
    mongo(f"db.users.deleteMany({{user_id:'{uid}'}});"
          f"db.user_sessions.deleteMany({{user_id:'{uid}'}});"
          f"db.chat_messages.deleteMany({{user_id:'{uid}'}});")


@pytest.fixture
def cuve(vigneron):
    r = vigneron.post(f"{API}/cuves", json={"nom": f"TEST7-C-{uuid.uuid4().hex[:5]}",
                                            "capacite_hl": 50, "materiau": "inox"})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    yield r.json()
    vigneron.delete(f"{API}/cuves/{cid}")


@pytest.fixture
def parcelle(vigneron):
    r = vigneron.post(f"{API}/parcelles", json={"nom": f"TEST7-P-{uuid.uuid4().hex[:5]}",
                                                "cepage": "Syrah", "surface_ha": 1.2,
                                                "millesime": TODAY.year})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    yield r.json()
    vigneron.delete(f"{API}/parcelles/{pid}")


# ---------------- CORRECTIF A : DELETE millesimes -> 404 ----------------
class TestCorrectifAMillesimes:
    def test_delete_millesime_inexistant_404(self, vigneron):
        r = vigneron.delete(f"{API}/millesimes/1975")
        assert r.status_code == 404, r.text
        assert "1975" in r.json()["detail"]

    def test_delete_millesime_legitime_200(self, vigneron):
        annee = TODAY.year + 2
        assert vigneron.post(f"{API}/millesimes", json={"annee": annee}).status_code == 200
        assert annee in vigneron.get(f"{API}/millesimes").json()
        r = vigneron.delete(f"{API}/millesimes/{annee}")
        assert r.status_code == 200, r.text
        assert annee not in r.json()
        assert annee not in vigneron.get(f"{API}/millesimes").json()

    def test_delete_millesime_autre_domaine_404_et_pas_de_suppression(self, vigneron, amay):
        annee = TODAY.year + 1
        assert amay.post(f"{API}/millesimes", json={"annee": annee}).status_code == 200
        # pourra.fr ne doit pas pouvoir supprimer le millésime d'amayconsulting.fr
        r = vigneron.delete(f"{API}/millesimes/{annee}")
        assert r.status_code == 404, r.text
        # toujours présent chez son propriétaire
        assert annee in amay.get(f"{API}/millesimes").json()
        assert amay.delete(f"{API}/millesimes/{annee}").status_code == 200

    def test_delete_millesime_avec_donnees_400(self, vigneron):
        annee = TODAY.year - 1
        assert vigneron.post(f"{API}/millesimes", json={"annee": annee}).status_code == 200
        p = vigneron.post(f"{API}/parcelles", json={"nom": f"TEST7-MIL-{uuid.uuid4().hex[:5]}",
                                                   "cepage": "Gamay", "millesime": annee})
        assert p.status_code == 200, p.text
        pid = p.json()["id"]
        r = vigneron.delete(f"{API}/millesimes/{annee}")
        assert r.status_code == 400, r.text
        assert "contient des données" in r.json()["detail"]
        # nettoyage : sans données, la suppression passe
        assert vigneron.delete(f"{API}/parcelles/{pid}").status_code == 200
        assert vigneron.delete(f"{API}/millesimes/{annee}").status_code == 200

    def test_delete_millesime_sans_auth_401(self):
        assert requests.delete(f"{API}/millesimes/1975").status_code == 401


# ---------------- CORRECTIF B : normalisation avant validation ----------------
class TestCorrectifBValidationNoms:
    @pytest.mark.parametrize("nom", ["   ", "\t", " \n ", ""])
    def test_post_cuve_nom_blanc_422(self, vigneron, nom):
        r = vigneron.post(f"{API}/cuves", json={"nom": nom, "capacite_hl": 10})
        assert r.status_code == 422, f"{nom!r} -> {r.status_code} {r.text}"

    def test_post_cuve_nom_espaces_strippe(self, vigneron):
        suffixe = uuid.uuid4().hex[:5]
        r = vigneron.post(f"{API}/cuves", json={"nom": f"  Cuve QA {suffixe}  ", "capacite_hl": 12})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["nom"] == f"Cuve QA {suffixe}"
        # persistance
        g = vigneron.get(f"{API}/cuves/{d['id']}")
        assert g.status_code == 200
        assert g.json()["cuve"]["nom"] == f"Cuve QA {suffixe}"
        assert vigneron.delete(f"{API}/cuves/{d['id']}").status_code == 200

    def test_put_cuve_nom_blanc_422(self, vigneron, cuve):
        r = vigneron.put(f"{API}/cuves/{cuve['id']}", json={"nom": "   "})
        assert r.status_code == 422, r.text
        # nom inchangé
        assert vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]["nom"] == cuve["nom"]

    def test_put_cuve_nom_espaces_strippe(self, vigneron, cuve):
        r = vigneron.put(f"{API}/cuves/{cuve['id']}", json={"nom": "  Cuve QA PUT  "})
        assert r.status_code == 200, r.text
        assert r.json()["nom"] == "Cuve QA PUT"
        assert vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]["nom"] == "Cuve QA PUT"

    @pytest.mark.parametrize("payload", [
        {"nom": "   ", "cepage": "Syrah"},
        {"nom": "Parcelle", "cepage": "   "},
        {"nom": "  ", "cepage": " "},
    ])
    def test_post_parcelle_blanc_422(self, vigneron, payload):
        body = dict(payload, millesime=TODAY.year)
        r = vigneron.post(f"{API}/parcelles", json=body)
        assert r.status_code == 422, f"{payload} -> {r.status_code} {r.text}"

    def test_post_parcelle_espaces_strippe(self, vigneron):
        suffixe = uuid.uuid4().hex[:5]
        r = vigneron.post(f"{API}/parcelles", json={"nom": f"  Parcelle QA {suffixe}  ",
                                                   "cepage": "  Syrah  ",
                                                   "millesime": TODAY.year})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["nom"] == f"Parcelle QA {suffixe}"
        assert d["cepage"] == "Syrah"
        lst = vigneron.get(f"{API}/parcelles").json()
        stored = [p for p in lst if p["id"] == d["id"]][0]
        assert stored["nom"] == f"Parcelle QA {suffixe}" and stored["cepage"] == "Syrah"
        assert vigneron.delete(f"{API}/parcelles/{d['id']}").status_code == 200

    def test_put_parcelle_blanc_422(self, vigneron, parcelle):
        r = vigneron.put(f"{API}/parcelles/{parcelle['id']}",
                         json={"nom": "   ", "cepage": "Syrah", "millesime": TODAY.year})
        assert r.status_code == 422, r.text
        r2 = vigneron.put(f"{API}/parcelles/{parcelle['id']}",
                          json={"nom": "Parcelle", "cepage": "  ", "millesime": TODAY.year})
        assert r2.status_code == 422, r2.text

    def test_put_parcelle_espaces_strippe(self, vigneron, parcelle):
        r = vigneron.put(f"{API}/parcelles/{parcelle['id']}",
                         json={"nom": "  Parcelle QA PUT  ", "cepage": "  Merlot  ",
                               "millesime": TODAY.year})
        assert r.status_code == 200, r.text
        assert r.json()["nom"] == "Parcelle QA PUT"
        assert r.json()["cepage"] == "Merlot"

    def test_aucune_entite_nom_vide_en_base(self, vigneron):
        cuves = vigneron.get(f"{API}/cuves").json()
        parcelles = vigneron.get(f"{API}/parcelles").json()
        assert all(c["nom"].strip() for c in cuves), cuves
        assert all(p["nom"].strip() and p["cepage"].strip() for p in parcelles), parcelles


# ---------------- CORRECTIF C : delete_vendange scopé au tenant ----------------
class TestCorrectifCDeleteVendange:
    def test_delete_vendange_decremente_sa_propre_cuve(self, vigneron, cuve, parcelle):
        v1 = vigneron.post(f"{API}/vendanges", json={"parcelle_id": parcelle["id"], "cuve_id": cuve["id"],
                                                     "date": _d(-2), "volume_hl": 20, "poids_kg": 2600,
                                                     "densite_initiale": 1090})
        assert v1.status_code == 200, v1.text
        v2 = vigneron.post(f"{API}/vendanges", json={"parcelle_id": parcelle["id"], "cuve_id": cuve["id"],
                                                     "date": _d(-1), "volume_hl": 10})
        assert v2.status_code == 200, v2.text
        assert vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]["volume_hl"] == 30

        # suppression de la 2e : décrément
        assert vigneron.delete(f"{API}/vendanges/{v2.json()['id']}").status_code == 200
        c = vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]
        assert c["volume_hl"] == 20
        assert c["statut"] == "fa"

        # suppression de la dernière : cuve réinitialisée
        assert vigneron.delete(f"{API}/vendanges/{v1.json()['id']}").status_code == 200
        c = vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]
        assert (c.get("volume_hl") or 0) == 0
        assert c["statut"] == "vide"
        assert c.get("vinification_id") in (None, "")

    def test_autre_domaine_ne_peut_pas_supprimer_vendange(self, vigneron, amay, cuve, parcelle):
        v = vigneron.post(f"{API}/vendanges", json={"parcelle_id": parcelle["id"], "cuve_id": cuve["id"],
                                                    "date": _d(-1), "volume_hl": 15, "densite_initiale": 1085})
        assert v.status_code == 200, v.text
        vid = v.json()["id"]

        r = amay.delete(f"{API}/vendanges/{vid}")
        assert r.status_code == 404, r.text

        # cuve et vendange intactes côté pourra.fr
        c = vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]
        assert c["volume_hl"] == 15
        assert c["statut"] == "fa"
        assert any(x["id"] == vid for x in vigneron.get(f"{API}/vendanges").json())
        # amay ne voit rien
        assert amay.get(f"{API}/vendanges").json() == []
        assert amay.get(f"{API}/cuves/{cuve['id']}").status_code == 404

        assert vigneron.delete(f"{API}/vendanges/{vid}").status_code == 200

    def test_delete_vendange_inexistante_404(self, vigneron):
        assert vigneron.delete(f"{API}/vendanges/ven_inexistante").status_code == 404


# ---------------- Non-régression ciblée ----------------
class TestNonRegression:
    def test_domaines_autorises(self, vigneron, amay):
        a = vigneron.get(f"{API}/auth/me").json()
        b = amay.get(f"{API}/auth/me").json()
        assert a["tenant_id"] == "pourra.fr" and a["tenant_nom"] == "Domaine Pourra"
        assert b["tenant_id"] == "amayconsulting.fr" and b["tenant_nom"] == "AMay Consulting"

    def test_domaine_refuse_403(self):
        r = session(TOK_INTRUS).get(f"{API}/auth/me")
        assert r.status_code == 403
        assert "autredomaine.com" in r.json()["detail"]

    def test_bornes_validation(self, vigneron, cuve):
        assert vigneron.post(f"{API}/cuves", json={"nom": "TEST7-cap", "capacite_hl": 0}).status_code == 422
        assert vigneron.post(f"{API}/releves", json={"cuve_id": cuve["id"], "date": _d(0),
                                                     "densite": 850, "temperature": 20}).status_code == 422
        assert vigneron.post(f"{API}/releves", json={"cuve_id": cuve["id"], "date": _d(0),
                                                     "densite": 1050, "temperature": 99}).status_code == 422
        assert vigneron.post(f"{API}/millesimes", json={"annee": 1899}).status_code == 400
        assert vigneron.post(f"{API}/millesimes", json={"annee": TODAY.year + 3}).status_code == 400

    def test_date_future_refusee(self, vigneron, cuve, parcelle):
        r = vigneron.post(f"{API}/vendanges", json={"parcelle_id": parcelle["id"], "cuve_id": cuve["id"],
                                                    "date": _d(3), "volume_hl": 5})
        assert r.status_code == 400, r.text

    def test_cuve_pleine_refusee(self, vigneron, cuve, parcelle):
        r = vigneron.post(f"{API}/vendanges", json={"parcelle_id": parcelle["id"], "cuve_id": cuve["id"],
                                                    "date": _d(-1), "volume_hl": 60})
        assert r.status_code == 400, r.text
        assert "Volume trop important" in r.json()["detail"] or "pleine" in r.json()["detail"]

    def test_delete_404_autres_entites(self, vigneron):
        for path in ["cuves/cuv_x", "parcelles/par_x", "releves/rel_x",
                     "analyses/ana_x", "operations/ope_x", "maturites/mat_x"]:
            assert vigneron.delete(f"{API}/{path}").status_code == 404, path

    def test_assistant_history_cloisonnee(self, vigneron, amay):
        h1 = vigneron.get(f"{API}/assistant/history")
        h2 = amay.get(f"{API}/assistant/history")
        assert h1.status_code == 200 and h2.status_code == 200
        for m in h1.json():
            assert m["tenant_id"] == "pourra.fr"
        for m in h2.json():
            assert m["tenant_id"] == "amayconsulting.fr"

    def test_assistant_cuve_cross_domaine_404(self, amay, cuve):
        r = amay.post(f"{API}/assistant", json={"message": "Diagnostic ?", "cuve_id": cuve["id"]})
        assert r.status_code == 404, r.text

    def test_pas_de_objectid_dans_reponses(self, vigneron, cuve):
        for path in ["cuves", "parcelles", "vendanges", "millesimes", "vinifications"]:
            r = vigneron.get(f"{API}/{path}")
            assert r.status_code == 200, path
            assert '"_id"' not in r.text, path
        assert '"_id"' not in vigneron.get(f"{API}/cuves/{cuve['id']}").text
