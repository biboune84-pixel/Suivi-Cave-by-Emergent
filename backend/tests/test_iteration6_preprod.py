"""Itération 6 — vérification des 4 correctifs pré-production + purge base.
BUG1 fuite assistant inter-domaines / BUG2 domaines autorisés / BUG3 validation entrées /
BUG4 DELETE 404 (inexistant ou hors domaine) + non-régression.
Les tests provisionnent leurs propres données (base purgée) et les suppriment ensuite.
"""
import json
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
def chef():
    return session(TOK_CHEF)


@pytest.fixture(scope="module")
def amay():
    """Utilisateur réel du 2e domaine autorisé amayconsulting.fr (créé puis nettoyé)."""
    uid = f"TEST6-user-{uuid.uuid4().hex[:8]}"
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
    """Cuve pourra.fr éphémère."""
    r = vigneron.post(f"{API}/cuves", json={"nom": f"TEST6-C-{uuid.uuid4().hex[:5]}",
                                            "capacite_hl": 50, "materiau": "inox"})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    yield r.json()
    vigneron.delete(f"{API}/cuves/{cid}")


@pytest.fixture
def parcelle(vigneron):
    r = vigneron.post(f"{API}/parcelles", json={"nom": f"TEST6-P-{uuid.uuid4().hex[:5]}",
                                                "cepage": "Syrah", "surface_ha": 1.2,
                                                "millesime": TODAY.year})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    yield r.json()
    vigneron.delete(f"{API}/parcelles/{pid}")


# ---------------- BUG 2 : domaines autorisés ----------------
class TestDomainesAutorises:
    def test_pourra_ok(self, vigneron):
        r = vigneron.get(f"{API}/auth/me")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["tenant_id"] == "pourra.fr"
        assert d["tenant_nom"] == "Domaine Pourra"
        assert d["email"] == "vigneron.test@pourra.fr"

    def test_amayconsulting_ok(self, amay):
        r = amay.get(f"{API}/auth/me")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["tenant_id"] == "amayconsulting.fr"
        assert d["tenant_nom"] == "AMay Consulting"

    def test_domaine_non_autorise_403(self):
        r = session(TOK_INTRUS).get(f"{API}/auth/me")
        assert r.status_code == 403
        assert "autredomaine.com" in r.json()["detail"]

    def test_sans_token_401(self):
        r = requests.get(f"{API}/cuves")
        assert r.status_code == 401

    def test_liste_domaines(self, vigneron):
        doms = vigneron.get(f"{API}/domaines").json()
        noms = {d["domaine"] for d in doms}
        assert {"pourra.fr", "amayconsulting.fr"} <= noms
        assert all("_id" not in d for d in doms)

    def test_isolation_donnees_entre_domaines(self, vigneron, amay, cuve):
        """Les cuves de pourra.fr sont invisibles depuis amayconsulting.fr."""
        ids_amay = {c["id"] for c in amay.get(f"{API}/cuves").json()}
        assert cuve["id"] not in ids_amay
        assert amay.get(f"{API}/cuves/{cuve['id']}").status_code == 404

    def test_equipe_partage_meme_jeu(self, vigneron, chef, cuve):
        ids = {c["id"] for c in chef.get(f"{API}/cuves").json()}
        assert cuve["id"] in ids


# ---------------- BUG 1 : fuite assistant ----------------
class TestAssistantIsolation:
    def _stream(self, s, payload, timeout=120):
        with s.post(f"{API}/assistant", json=payload, stream=True, timeout=timeout) as r:
            assert r.status_code == 200, r.text
            out = ""
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data: "):
                    continue
                chunk = line[6:]
                if chunk == "[DONE]":
                    break
                d = json.loads(chunk)
                assert "error" not in d, f"Erreur LLM: {d}"
                out += d.get("delta", "")
            return out

    def test_session_id_falsifie_nepollue_pas_autre_domaine(self, vigneron, amay):
        marqueur = f"MARQUEUR-AMAY-{uuid.uuid4().hex[:6]}"
        avant = vigneron.get(f"{API}/assistant/history").json()
        rep = self._stream(amay, {"message": f"Dis simplement OK. {marqueur}",
                                  "session_id": "assist_pourra.fr"})
        assert rep.strip(), "réponse LLM vide"
        # le fil pourra.fr ne doit contenir aucun message du domaine amay
        apres = vigneron.get(f"{API}/assistant/history").json()
        assert len(apres) == len(avant), "le fil pourra.fr a été pollué"
        assert all(marqueur not in m["content"] for m in apres)
        assert all(m.get("tenant_id") in (None, "pourra.fr") for m in apres)
        # le fil amay contient bien le message
        h_amay = amay.get(f"{API}/assistant/history").json()
        assert any(marqueur in m["content"] for m in h_amay)
        assert all(m["session_id"] == "assist_amayconsulting.fr" for m in h_amay)
        assert all(m["tenant_id"] == "amayconsulting.fr" for m in h_amay)

    def test_contexte_cuve_autre_domaine_refuse(self, vigneron, amay, cuve):
        """Un cuve_id d'un autre domaine ne doit pas alimenter le contexte LLM (404)."""
        r = amay.post(f"{API}/assistant", json={"message": "Analyse", "cuve_id": cuve["id"]},
                      stream=True, timeout=60)
        assert r.status_code == 404
        r.close()

    def test_history_scopee_par_tenant(self, vigneron, amay):
        marqueur = f"MARQUEUR-POURRA-{uuid.uuid4().hex[:6]}"
        self._stream(vigneron, {"message": f"Réponds OK. {marqueur}"})
        h_p = vigneron.get(f"{API}/assistant/history").json()
        assert any(marqueur in m["content"] for m in h_p)
        assert all(m["session_id"] == "assist_pourra.fr" for m in h_p)
        h_a = amay.get(f"{API}/assistant/history").json()
        assert all(marqueur not in m["content"] for m in h_a)
        # chef de cave (même équipe) voit le fil partagé
        h_c = session(TOK_CHEF).get(f"{API}/assistant/history").json()
        assert any(marqueur in m["content"] for m in h_c)

    def test_cleanup_chat(self, vigneron):
        mongo("db.chat_messages.deleteMany({content:/MARQUEUR-/});")
        assert all("MARQUEUR-" not in m["content"]
                   for m in vigneron.get(f"{API}/assistant/history").json())


# ---------------- BUG 3 : validation des entrées ----------------
class TestValidation:
    def test_millesime_hors_plage(self, vigneron):
        maxi = TODAY.year + 2
        for annee in [1899, maxi + 1, 3000, 0]:
            r = vigneron.post(f"{API}/millesimes", json={"annee": annee})
            assert r.status_code == 400, f"{annee} -> {r.status_code}"
            assert "hors plage" in r.json()["detail"]

    def test_millesime_invalide(self, vigneron):
        for body in [{}, {"annee": "abc"}, {"annee": None}]:
            r = vigneron.post(f"{API}/millesimes", json=body)
            assert r.status_code == 400, f"{body} -> {r.status_code}"

    def test_millesime_annee_suivante_acceptee(self, vigneron):
        an = TODAY.year + 1
        r = vigneron.post(f"{API}/millesimes", json={"annee": an})
        assert r.status_code == 200, r.text
        assert an in r.json()
        assert an in vigneron.get(f"{API}/millesimes").json()
        assert vigneron.delete(f"{API}/millesimes/{an}").status_code == 200
        assert an not in vigneron.get(f"{API}/millesimes").json()

    def test_strip_nom_cuve_creation_et_maj(self, vigneron):
        nom = f"TEST6-STRIP-{uuid.uuid4().hex[:5]}"
        r = vigneron.post(f"{API}/cuves", json={"nom": f"   {nom}   ", "capacite_hl": 30})
        assert r.status_code == 200, r.text
        cid = r.json()["id"]
        assert r.json()["nom"] == nom
        r2 = vigneron.put(f"{API}/cuves/{cid}", json={"nom": f"  {nom}-MAJ \n"})
        assert r2.status_code == 200, r2.text
        assert r2.json()["nom"] == f"{nom}-MAJ"
        assert vigneron.get(f"{API}/cuves/{cid}").json()["cuve"]["nom"] == f"{nom}-MAJ"
        vigneron.delete(f"{API}/cuves/{cid}")

    def test_strip_parcelle_creation_et_maj(self, vigneron):
        nom = f"TEST6-PSTRIP-{uuid.uuid4().hex[:5]}"
        r = vigneron.post(f"{API}/parcelles", json={"nom": f"  {nom} ", "cepage": "  Grenache  ",
                                                    "millesime": TODAY.year})
        assert r.status_code == 200, r.text
        pid = r.json()["id"]
        assert r.json()["nom"] == nom and r.json()["cepage"] == "Grenache"
        r2 = vigneron.put(f"{API}/parcelles/{pid}", json={"nom": f" {nom}-B ", "cepage": " Merlot ",
                                                          "millesime": TODAY.year})
        assert r2.status_code == 200, r2.text
        assert r2.json()["nom"] == f"{nom}-B" and r2.json()["cepage"] == "Merlot"
        persist = [p for p in vigneron.get(f"{API}/parcelles").json() if p["id"] == pid][0]
        assert persist["nom"] == f"{nom}-B" and persist["cepage"] == "Merlot"
        vigneron.delete(f"{API}/parcelles/{pid}")

    @pytest.mark.parametrize("payload", [
        {"nom": "TEST6-X", "capacite_hl": 0},
        {"nom": "TEST6-X", "capacite_hl": -5},
        {"nom": "", "capacite_hl": 10},
        {"nom": "   ", "capacite_hl": 10},
        {"nom": "TEST6-X", "capacite_hl": 20000},
    ])
    def test_cuve_invalide_422(self, vigneron, payload):
        r = vigneron.post(f"{API}/cuves", json=payload)
        assert r.status_code == 422, f"{payload} -> {r.status_code} {r.text[:200]}"

    @pytest.mark.parametrize("densite,temperature", [
        (899, 20), (1201, 20), (1050, -6), (1050, 61),
    ])
    def test_releve_bornes_422(self, vigneron, cuve, densite, temperature):
        r = vigneron.post(f"{API}/releves", json={"cuve_id": cuve["id"], "date": _d(0),
                                                  "densite": densite, "temperature": temperature})
        assert r.status_code == 422, f"{densite}/{temperature} -> {r.status_code}"

    def test_releve_bornes_valides(self, vigneron, cuve):
        r = vigneron.post(f"{API}/releves", json={"cuve_id": cuve["id"], "date": _d(0),
                                                  "densite": 900, "temperature": -5})
        assert r.status_code == 200, r.text
        rid = r.json()["id"]
        assert vigneron.delete(f"{API}/releves/{rid}").status_code == 200

    @pytest.mark.parametrize("champ,valeur", [
        ("volume_hl", 0), ("volume_hl", -3), ("poids_kg", 0), ("poids_kg", -10),
        ("densite_initiale", 899), ("densite_initiale", 1201),
    ])
    def test_vendange_bornes_422(self, vigneron, cuve, parcelle, champ, valeur):
        body = {"parcelle_id": parcelle["id"], "cuve_id": cuve["id"], "date": _d(0),
                "volume_hl": 10, "poids_kg": 800, "densite_initiale": 1090}
        body[champ] = valeur
        r = vigneron.post(f"{API}/vendanges", json=body)
        assert r.status_code == 422, f"{champ}={valeur} -> {r.status_code}"

    @pytest.mark.parametrize("champ,valeur", [("nb_bouteilles", 0), ("nb_bouteilles", -2),
                                              ("format_l", 0), ("format_l", 25)])
    def test_embouteillage_bornes_422(self, vigneron, cuve, champ, valeur):
        body = {"cuve_id": cuve["id"], "date": _d(0), "nb_bouteilles": 100, "format_l": 0.75}
        body[champ] = valeur
        r = vigneron.post(f"{API}/embouteillages", json=body)
        assert r.status_code == 422, f"{champ}={valeur} -> {r.status_code}"


# ---------------- BUG 4 : DELETE 404 ----------------
class TestDelete404:
    ROUTES = ["cuves", "releves", "analyses", "operations", "maturites", "parcelles", "vendanges"]

    @pytest.mark.parametrize("route", ROUTES)
    def test_delete_inexistant_404(self, vigneron, route):
        r = vigneron.delete(f"{API}/{route}/inexistant_{uuid.uuid4().hex[:8]}")
        assert r.status_code == 404, f"{route} -> {r.status_code} {r.text[:200]}"

    def test_delete_millesime_inexistant(self, vigneron):
        r = vigneron.delete(f"{API}/millesimes/1975")
        assert r.status_code == 404, f"millesime inexistant -> {r.status_code} {r.text[:200]}"

    def test_delete_cuve_autre_domaine_404(self, vigneron, amay, cuve):
        r = amay.delete(f"{API}/cuves/{cuve['id']}")
        assert r.status_code == 404, r.text
        # rien n'a été supprimé chez pourra.fr
        assert vigneron.get(f"{API}/cuves/{cuve['id']}").status_code == 200

    def test_delete_parcelle_autre_domaine_404(self, vigneron, amay, parcelle):
        assert amay.delete(f"{API}/parcelles/{parcelle['id']}").status_code == 404
        assert parcelle["id"] in {p["id"] for p in vigneron.get(f"{API}/parcelles").json()}

    def test_delete_enfants_autre_domaine_404(self, vigneron, amay, cuve, parcelle):
        rel = vigneron.post(f"{API}/releves", json={"cuve_id": cuve["id"], "date": _d(0),
                                                    "densite": 1080, "temperature": 22}).json()
        ana = vigneron.post(f"{API}/analyses", json={"cuve_id": cuve["id"], "date": _d(0),
                                                     "tav": 12.5, "ph": 3.4}).json()
        ope = vigneron.post(f"{API}/operations", json={"cuve_id": cuve["id"], "date": _d(0),
                                                       "type": "remontage", "duree_min": 30}).json()
        mat = vigneron.post(f"{API}/maturites", json={"parcelle_id": parcelle["id"], "date": _d(0),
                                                      "sucre_gl": 210}).json()
        for route, obj in [("releves", rel), ("analyses", ana), ("operations", ope), ("maturites", mat)]:
            assert "id" in obj, f"{route}: {obj}"
            assert amay.delete(f"{API}/{route}/{obj['id']}").status_code == 404, route
        # toujours présents chez pourra.fr, puis suppression légitime = 200
        for route, obj in [("releves", rel), ("analyses", ana), ("operations", ope), ("maturites", mat)]:
            assert vigneron.delete(f"{API}/{route}/{obj['id']}").status_code == 200, route
            assert vigneron.delete(f"{API}/{route}/{obj['id']}").status_code == 404, route

    def test_delete_vendange_autre_domaine_404(self, vigneron, amay, cuve, parcelle):
        v = vigneron.post(f"{API}/vendanges", json={"parcelle_id": parcelle["id"], "cuve_id": cuve["id"],
                                                    "date": _d(0), "volume_hl": 12, "poids_kg": 900,
                                                    "densite_initiale": 1090})
        assert v.status_code == 200, v.text
        vid = v.json()["id"]
        assert amay.delete(f"{API}/vendanges/{vid}").status_code == 404
        assert vid in {x["id"] for x in vigneron.get(f"{API}/vendanges").json()}
        assert vigneron.delete(f"{API}/vendanges/{vid}").status_code == 200
        assert vigneron.delete(f"{API}/vendanges/{vid}").status_code == 404
        # la cuve est revenue à vide
        c = vigneron.get(f"{API}/cuves/{cuve['id']}").json()["cuve"]
        assert c["volume_hl"] == 0 and c["statut"] == "vide"

    def test_delete_millesime_autre_domaine(self, vigneron, amay):
        an = TODAY.year + 2
        assert vigneron.post(f"{API}/millesimes", json={"annee": an}).status_code == 200
        r = amay.delete(f"{API}/millesimes/{an}")
        assert r.status_code == 404, f"suppression cross-domaine -> {r.status_code}"
        assert an in vigneron.get(f"{API}/millesimes").json()
        vigneron.delete(f"{API}/millesimes/{an}")


# ---------------- Non-régression parcours complet ----------------
class TestParcoursComplet:
    def test_cycle_complet_depuis_zero(self, vigneron):
        suffix = uuid.uuid4().hex[:5]
        p = vigneron.post(f"{API}/parcelles", json={"nom": f"TEST6-FULL-P-{suffix}",
                                                    "cepage": "Cinsault", "surface_ha": 2,
                                                    "millesime": TODAY.year}).json()
        c = vigneron.post(f"{API}/cuves", json={"nom": f"TEST6-FULL-C-{suffix}",
                                                "capacite_hl": 40, "materiau": "beton"}).json()
        # maturité
        m = vigneron.post(f"{API}/maturites", json={"parcelle_id": p["id"], "date": _d(-3),
                                                    "sucre_gl": 202})
        assert m.status_code == 200, m.text
        assert m.json()["tav_potentiel"] == round(202 / 16.83, 1)
        # vendange
        v = vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                    "date": _d(-2), "volume_hl": 30, "poids_kg": 4000,
                                                    "densite_initiale": 1092})
        assert v.status_code == 200, v.text
        det = vigneron.get(f"{API}/cuves/{c['id']}").json()
        assert det["cuve"]["volume_hl"] == 30 and det["cuve"]["statut"] == "fa"
        vinif_id = det["vinification"]["id"]
        # verrous temporels
        assert vigneron.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(2),
                                                     "densite": 1050, "temperature": 24}).status_code == 400
        assert vigneron.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(-10),
                                                     "densite": 1050, "temperature": 24}).status_code == 400
        # relevés + alertes
        for j, d0, t in [(-2, 1092, 24), (-1, 1040, 31), (0, 992, 22)]:
            r = vigneron.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(j),
                                                      "densite": d0, "temperature": t})
            assert r.status_code == 200, r.text
        det = vigneron.get(f"{API}/cuves/{c['id']}").json()
        assert det["tav_estime"] is not None
        assert len(det["releves"]) == 3
        # analyse + opération
        assert vigneron.post(f"{API}/analyses", json={"cuve_id": c["id"], "date": _d(0),
                                                      "tav": 13.1, "ph": 3.6}).status_code == 200
        assert vigneron.post(f"{API}/operations", json={"cuve_id": c["id"], "date": _d(0),
                                                        "type": "remontage",
                                                        "duree_min": 45}).status_code == 200
        # page vinification
        vd = vigneron.get(f"{API}/vinifications/{vinif_id}")
        assert vd.status_code == 200
        assert vd.json()["vinification"]["cuve_id"] == c["id"]
        assert len(vd.json()["releves"]) == 3
        # cuve pleine
        assert vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                       "date": _d(0), "volume_hl": 20}).status_code == 400
        # embouteillage : vide la cuve et clôture le cycle
        e = vigneron.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(0),
                                                         "nb_bouteilles": 4000, "format_l": 0.75})
        assert e.status_code == 200, e.text
        assert e.json()["volume_hl"] == 30.0
        det = vigneron.get(f"{API}/cuves/{c['id']}").json()
        assert det["cuve"]["volume_hl"] == 0 and det["cuve"]["statut"] == "vide"
        assert det["cuve"]["vinification_id"] is None
        vd = vigneron.get(f"{API}/vinifications/{vinif_id}").json()["vinification"]
        assert vd["cloturee"] is True and vd["statut"] == "embouteille"
        # cycle clôturé : plus de saisie
        assert vigneron.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(-1),
                                                     "densite": 1000, "temperature": 20}).status_code == 400
        # nettoyage
        assert vigneron.delete(f"{API}/cuves/{c['id']}").status_code == 200
        assert vigneron.delete(f"{API}/parcelles/{p['id']}").status_code == 200
        assert vigneron.delete(f"{API}/maturites/{m.json()['id']}").status_code in (200, 404)


# ---------------- Purge finale ----------------
class TestPurgeFinale:
    def test_aucune_donnee_metier_residuelle(self, vigneron):
        """Doit être exécuté en dernier : aucune donnée TEST6 ne subsiste."""
        for route in ["cuves", "parcelles", "vendanges", "vinifications", "embouteillages",
                      "maturites", "releves", "analyses", "operations"]:
            data = vigneron.get(f"{API}/{route}").json()
            restes = [x for x in data if "TEST6" in json.dumps(x, ensure_ascii=False)]
            assert not restes, f"{route}: résidus TEST6 {restes[:2]}"
