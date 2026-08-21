"""Itération 5 — revue QA approfondie : restriction par domaine, isolation multi-tenant,
équipe partagée, écriture scopée serveur, non-régression verrous temporels."""
import os
import subprocess
import uuid
from datetime import date, timedelta

import pytest
import requests

BASE = os.environ.get("APP_URL", "https://wine-production-2.preview.emergentagent.com")
API = f"{BASE}/api"
TOK_VIGNERON = "test_session_vigneron_2026"
TOK_CHEF = "test_session_chefcave"
TOK_INTRUS = "test_session_intrus"

TODAY = date.today()


def _d(n=0):
    """Date relative ISO (n jours par rapport à aujourd'hui)."""
    return (TODAY + timedelta(days=n)).isoformat()


def mongo(script):
    subprocess.run(["mongosh", "--quiet", "--eval", f"use('test_database');{script}"],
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
def intrus():
    return session(TOK_INTRUS)


@pytest.fixture(scope="module")
def autre_domaine():
    """Second domaine viticole autorisé + son utilisateur (nettoyé en fin de module)."""
    uid = f"TEST5-user-{uuid.uuid4().hex[:8]}"
    tok = f"test_session_{uuid.uuid4().hex[:8]}"
    dom = f"autre-{uuid.uuid4().hex[:6]}-test.fr"  # unique: évite les collisions inter-workers
    mongo(f"db.domaines.updateOne({{domaine:'{dom}'}},"
          f"{{$set:{{actif:true,nom:'Autre Domaine Test'}}}},{{upsert:true}});"
          f"db.users.insertOne({{user_id:'{uid}',email:'chef@{dom}',"
          f"name:'Autre',tenant_id:'{dom}',created_at:new Date()}});"
          f"db.user_sessions.insertOne({{user_id:'{uid}',session_token:'{tok}',"
          f"expires_at:new Date(Date.now()+86400000),created_at:new Date()}});")
    s = session(tok)
    s.tenant = dom
    yield s
    mongo(f"db.users.deleteOne({{user_id:'{uid}'}});"
          f"db.user_sessions.deleteMany({{user_id:'{uid}'}});"
          f"db.domaines.deleteOne({{domaine:'{dom}'}});"
          f"db.millesimes.deleteMany({{tenant_id:'{dom}'}});"
          f"db.cuves.deleteMany({{tenant_id:'{dom}'}});"
          f"db.parcelles.deleteMany({{tenant_id:'{dom}'}});"
          f"db.chat_messages.deleteMany({{tenant_id:'{dom}'}});")


@pytest.fixture
def cuve_test(vigneron):
    """Cuve jetable du tenant pourra.fr."""
    ids = []

    def _make(cap=50.0, nom=None):
        r = vigneron.post(f"{API}/cuves", json={"nom": nom or f"TEST5_{uuid.uuid4().hex[:5]}",
                                                "capacite_hl": cap, "materiau": "inox"})
        assert r.status_code == 200, r.text
        c = r.json()
        ids.append(c["id"])
        return c

    yield _make
    for cid in ids:
        vigneron.delete(f"{API}/cuves/{cid}")


@pytest.fixture
def parcelle_test(vigneron):
    ids = []

    def _make(millesime=2026):
        r = vigneron.post(f"{API}/parcelles", json={"nom": f"TEST5_P_{uuid.uuid4().hex[:5]}",
                                                    "cepage": "Merlot", "surface_ha": 1.0,
                                                    "millesime": millesime})
        assert r.status_code == 200, r.text
        p = r.json()
        ids.append(p["id"])
        return p

    yield _make
    for pid in ids:
        vigneron.delete(f"{API}/parcelles/{pid}")


# ---------- Module: restriction par domaine sur toutes les routes protégées ----------
ROUTES_GET = ["/auth/me", "/cuves", "/dashboard", "/parcelles", "/vinifications",
              "/millesimes", "/domaines", "/maturites", "/releves", "/analyses",
              "/operations", "/embouteillages", "/vendanges", "/assistant/history"]


class TestDomaineRefuse:
    @pytest.mark.parametrize("route", ROUTES_GET)
    def test_lecture_403(self, intrus, route):
        r = intrus.get(f"{API}{route}")
        assert r.status_code == 403, f"{route} -> {r.status_code} {r.text[:200]}"
        assert "n'est pas autorisé" in r.json()["detail"]

    @pytest.mark.parametrize("route,payload", [
        ("/cuves", {"nom": "PIRATE", "capacite_hl": 10, "materiau": "inox"}),
        ("/parcelles", {"nom": "PIRATE", "cepage": "Merlot", "millesime": 2026}),
        ("/releves", {"cuve_id": "x", "date": _d(0), "densite": 1050, "temperature": 25}),
        ("/analyses", {"cuve_id": "x", "date": _d(0), "tav": 12}),
        ("/operations", {"cuve_id": "x", "date": _d(0), "type": "remontage"}),
        ("/maturites", {"parcelle_id": "x", "date": _d(0), "sucre_gl": 200}),
        ("/vendanges", {"parcelle_id": "x", "cuve_id": "x", "date": _d(0), "volume_hl": 10}),
        ("/embouteillages", {"cuve_id": "x", "date": _d(0), "nb_bouteilles": 100}),
        ("/millesimes", {"annee": 2028}),
        ("/assistant", {"message": "bonjour"}),
    ])
    def test_ecriture_403(self, intrus, route, payload):
        r = intrus.post(f"{API}{route}", json=payload)
        assert r.status_code == 403, f"POST {route} -> {r.status_code} {r.text[:200]}"

    def test_suppression_403(self, intrus, vigneron, cuve_test):
        c = cuve_test()
        assert intrus.delete(f"{API}/cuves/{c['id']}").status_code == 403
        assert intrus.put(f"{API}/cuves/{c['id']}", json={"capacite_hl": 99}).status_code == 403
        assert vigneron.get(f"{API}/cuves/{c['id']}").status_code == 200

    def test_tenant_falsifie_en_base_refuse(self, cuve_test):
        """tenant_id 'pourra.fr' injecté en base pour un e-mail non autorisé -> 403 partout."""
        uid = f"TEST5-pirate-{uuid.uuid4().hex[:6]}"
        tok = f"test_session_{uuid.uuid4().hex[:8]}"
        mongo(f"db.users.insertOne({{user_id:'{uid}',email:'pirate@pas-autorise-test.com',"
              f"name:'P',tenant_id:'pourra.fr',created_at:new Date()}});"
              f"db.user_sessions.insertOne({{user_id:'{uid}',session_token:'{tok}',"
              f"expires_at:new Date(Date.now()+86400000),created_at:new Date()}});")
        try:
            s = session(tok)
            for route in ["/auth/me", "/cuves", "/dashboard", "/assistant/history"]:
                assert s.get(f"{API}{route}").status_code == 403
        finally:
            mongo(f"db.users.deleteOne({{user_id:'{uid}'}});"
                  f"db.user_sessions.deleteMany({{user_id:'{uid}'}});")

    def test_domaine_desactive(self):
        uid = f"TEST5-inact-{uuid.uuid4().hex[:6]}"
        tok = f"test_session_{uuid.uuid4().hex[:8]}"
        mongo("db.domaines.updateOne({domaine:'inactif-test5.fr'},"
              "{$set:{actif:false,nom:'Inactif'}},{upsert:true});"
              f"db.users.insertOne({{user_id:'{uid}',email:'chef@inactif-test5.fr',name:'I',"
              f"tenant_id:'inactif-test5.fr',created_at:new Date()}});"
              f"db.user_sessions.insertOne({{user_id:'{uid}',session_token:'{tok}',"
              f"expires_at:new Date(Date.now()+86400000),created_at:new Date()}});")
        try:
            s = session(tok)
            assert s.get(f"{API}/auth/me").status_code == 403
            assert s.get(f"{API}/cuves").status_code == 403
            # réactivation -> accès OK et chai vide
            mongo("db.domaines.updateOne({domaine:'inactif-test5.fr'},{$set:{actif:true}});")
            r = s.get(f"{API}/auth/me")
            assert r.status_code == 200 and r.json()["tenant_id"] == "inactif-test5.fr"
            assert s.get(f"{API}/cuves").json() == []
        finally:
            mongo(f"db.users.deleteOne({{user_id:'{uid}'}});"
                  f"db.user_sessions.deleteMany({{user_id:'{uid}'}});"
                  "db.domaines.deleteOne({domaine:'inactif-test5.fr'});")

    def test_sans_token_401(self):
        r = requests.get(f"{API}/cuves")
        assert r.status_code == 401


# ---------- Module: équipe partagée (même domaine) ----------
class TestEquipePartagee:
    def test_donnees_identiques_listes(self, vigneron, chef):
        for route in ["/cuves", "/parcelles", "/vinifications", "/millesimes",
                      "/releves", "/analyses", "/operations", "/embouteillages",
                      "/vendanges", "/maturites", "/assistant/history"]:
            def snap(s):
                r = s.get(f"{API}{route}")
                assert r.status_code == 200, route
                data = r.json()
                if data and isinstance(data[0], dict):
                    return sorted(x.get("id") or str(x) for x in data)
                return sorted(data)
            a, b = snap(vigneron), snap(chef)
            if a != b:  # tolérance aux écritures concurrentes d'autres tests
                a, b = snap(vigneron), snap(chef)
            assert a == b, f"divergence sur {route}"

    def test_chef_cave_voit_et_modifie_cuve_du_vigneron(self, vigneron, chef, cuve_test):
        c = cuve_test(cap=30.0)
        assert chef.get(f"{API}/cuves/{c['id']}").status_code == 200
        assert chef.put(f"{API}/cuves/{c['id']}", json={"capacite_hl": 33}).status_code == 200
        assert vigneron.get(f"{API}/cuves/{c['id']}").json()["cuve"]["capacite_hl"] == 33

    def test_saisie_du_chef_visible_par_le_vigneron(self, vigneron, chef, cuve_test, parcelle_test):
        c, p = cuve_test(cap=40.0), parcelle_test()
        r = chef.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                "date": _d(-2), "volume_hl": 20, "poids_kg": 2500,
                                                "densite_initiale": 1090, "millesime": 2026})
        assert r.status_code == 200, r.text
        rel = chef.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(-1),
                                                "densite": 1050, "temperature": 24})
        assert rel.status_code == 200, rel.text
        data = vigneron.get(f"{API}/cuves/{c['id']}").json()
        assert data["cuve"]["volume_hl"] == 20
        assert any(x["id"] == rel.json()["id"] for x in data["releves"])
        # le relevé du chef porte le tenant partagé
        assert rel.json()["tenant_id"] == "pourra.fr"


# ---------- Module: isolation entre domaines ----------
class TestIsolation:
    def test_listes_vides_et_dashboard_vide(self, autre_domaine):
        for route in ["/cuves", "/parcelles", "/vinifications", "/releves", "/analyses",
                      "/operations", "/embouteillages", "/vendanges", "/maturites",
                      "/assistant/history"]:
            r = autre_domaine.get(f"{API}{route}")
            assert r.status_code == 200, route
            assert r.json() == [], f"{route} fuit des données: {str(r.json())[:200]}"
        d = autre_domaine.get(f"{API}/dashboard").json()
        assert d["nb_cuves"] == 0 and d["volume_total_hl"] == 0 and d["cuves"] == []

    def test_detail_cuve_autre_tenant_404(self, autre_domaine, vigneron, cuve_test):
        c = cuve_test()
        assert autre_domaine.get(f"{API}/cuves/{c['id']}").status_code == 404
        assert autre_domaine.put(f"{API}/cuves/{c['id']}", json={"capacite_hl": 5}).status_code == 404
        autre_domaine.delete(f"{API}/cuves/{c['id']}")
        assert vigneron.get(f"{API}/cuves/{c['id']}").status_code == 200, "cuve supprimée par un autre domaine !"

    def test_vinification_autre_tenant_404(self, autre_domaine, vigneron):
        vinifs = vigneron.get(f"{API}/vinifications").json()
        if not vinifs:
            pytest.skip("aucune vinification existante")
        vid = vinifs[0]["id"]
        assert autre_domaine.get(f"{API}/vinifications/{vid}").status_code == 404

    def test_ecriture_sur_cuve_autre_tenant_404(self, autre_domaine, cuve_test):
        c = cuve_test()
        for route, payload in [("/releves", {"cuve_id": c["id"], "date": _d(0), "densite": 1000,
                                             "temperature": 20}),
                               ("/analyses", {"cuve_id": c["id"], "date": _d(0), "tav": 12}),
                               ("/operations", {"cuve_id": c["id"], "date": _d(0), "type": "remontage"}),
                               ("/embouteillages", {"cuve_id": c["id"], "date": _d(0),
                                                    "nb_bouteilles": 10})]:
            r = autre_domaine.post(f"{API}{route}", json=payload)
            assert r.status_code == 404, f"{route} -> {r.status_code}"

    def test_millesime_autre_tenant_isole(self, autre_domaine, vigneron):
        """Un millésime créé par pourra.fr ne doit pas apparaître pour l'autre domaine.
        (base vide : les deux listes valent [2026] par défaut, il faut donc créer une donnée)"""
        annee = date.today().year + 2
        assert vigneron.post(f"{API}/millesimes", json={"annee": annee}).status_code == 200
        try:
            assert annee in vigneron.get(f"{API}/millesimes").json()
            assert annee not in autre_domaine.get(f"{API}/millesimes").json()
        finally:
            vigneron.delete(f"{API}/millesimes/{annee}")

    def test_session_assistant_non_falsifiable(self, autre_domaine, vigneron):
        """Un autre domaine ne doit pas pouvoir écrire/lire dans la session de chat de pourra.fr
        en forçant session_id='assist_pourra.fr'."""
        marqueur = f"TEST5-LEAK-{uuid.uuid4().hex[:6]}"
        r = autre_domaine.post(f"{API}/assistant",
                               json={"message": marqueur, "session_id": "assist_pourra.fr"},
                               stream=True, timeout=90)
        r.close()
        hist = vigneron.get(f"{API}/assistant/history").json()
        mongo(f"db.chat_messages.deleteMany({{content:/{marqueur}/}});")
        assert all(marqueur not in (m.get("content") or "") for m in hist), \
            "fuite: message d'un autre domaine visible dans l'historique de pourra.fr"

    def test_historique_assistant_non_partage(self, autre_domaine, vigneron):
        """L'historique de l'assistant est propre à chaque domaine."""
        hv = vigneron.get(f"{API}/assistant/history").json()
        ha = autre_domaine.get(f"{API}/assistant/history").json()
        assert ha == []
        if hv:
            assert all(m not in ha for m in hv)


# ---------- Module: écriture scopée côté serveur (tenant_id jamais depuis le body) ----------
class TestEcritureScopee:
    def test_tenant_id_body_ignore_cuve(self, vigneron):
        r = vigneron.post(f"{API}/cuves", json={"nom": f"TEST5_SPOOF_{uuid.uuid4().hex[:4]}",
                                                "capacite_hl": 20, "materiau": "inox",
                                                "tenant_id": "spoof-tenant-test.fr",
                                                "user_id": "hacker"})
        assert r.status_code == 200, r.text
        c = r.json()
        try:
            assert c["tenant_id"] == "pourra.fr"
            assert c["user_id"] == "test-user-vigneron"
        finally:
            vigneron.delete(f"{API}/cuves/{c['id']}")

    def test_tenant_id_body_ignore_parcelle_et_maturite(self, vigneron):
        p = vigneron.post(f"{API}/parcelles", json={"nom": f"TEST5_SP_{uuid.uuid4().hex[:4]}",
                                                    "cepage": "Merlot", "millesime": 2026,
                                                    "tenant_id": "x.fr", "user_id": "hacker"}).json()
        try:
            assert p["tenant_id"] == "pourra.fr" and p["user_id"] == "test-user-vigneron"
            m = vigneron.post(f"{API}/maturites", json={"parcelle_id": p["id"], "date": _d(-1),
                                                        "sucre_gl": 210, "tenant_id": "x.fr",
                                                        "user_id": "hacker"})
            assert m.status_code == 200, m.text
            assert m.json()["tenant_id"] == "pourra.fr"
            vigneron.delete(f"{API}/maturites/{m.json()['id']}")
        finally:
            vigneron.delete(f"{API}/parcelles/{p['id']}")

    def test_tenant_id_body_ignore_flux_complet(self, vigneron, cuve_test, parcelle_test):
        c, p = cuve_test(cap=25.0), parcelle_test()
        spoof = {"tenant_id": "spoof-tenant-test.fr", "user_id": "hacker"}
        v = vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                    "date": _d(-3), "volume_hl": 15,
                                                    "densite_initiale": 1085, **spoof})
        assert v.status_code == 200, v.text
        assert v.json()["tenant_id"] == "pourra.fr"
        for route, payload in [("/releves", {"cuve_id": c["id"], "date": _d(-2), "densite": 1040,
                                             "temperature": 23}),
                               ("/analyses", {"cuve_id": c["id"], "date": _d(-2), "tav": 12.5}),
                               ("/operations", {"cuve_id": c["id"], "date": _d(-1),
                                                "type": "remontage", "duree_min": 30})]:
            r = vigneron.post(f"{API}{route}", json={**payload, **spoof})
            assert r.status_code == 200, f"{route}: {r.text}"
            assert r.json()["tenant_id"] == "pourra.fr", route
        # la vinification créée est aussi estampillée
        vin_id = vigneron.get(f"{API}/cuves/{c['id']}").json()["cuve"]["vinification_id"]
        assert vigneron.get(f"{API}/vinifications/{vin_id}").json()["vinification"]["tenant_id"] == "pourra.fr"
        # embouteillage vide la cuve
        e = vigneron.post(f"{API}/embouteillages", json={"cuve_id": c["id"], "date": _d(0),
                                                          "nb_bouteilles": 500, **spoof})
        assert e.status_code == 200, e.text
        assert e.json()["tenant_id"] == "pourra.fr"
        cuve = vigneron.get(f"{API}/cuves/{c['id']}").json()["cuve"]
        assert cuve["volume_hl"] == 0 and cuve["statut"] == "vide"


# ---------- Module: non-régression verrous temporels & règles métier ----------
class TestNonRegression:
    def test_date_future_refusee(self, vigneron, cuve_test, parcelle_test):
        c, p = cuve_test(cap=20.0), parcelle_test()
        r = vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                     "date": _d(3), "volume_hl": 5})
        assert r.status_code == 400, r.text

    def test_date_anterieure_mise_en_cuve_refusee(self, vigneron, cuve_test, parcelle_test):
        c, p = cuve_test(cap=20.0), parcelle_test()
        assert vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                        "date": _d(-2), "volume_hl": 5,
                                                        "densite_initiale": 1080}).status_code == 200
        r = vigneron.post(f"{API}/releves", json={"cuve_id": c["id"], "date": _d(-5),
                                                   "densite": 1070, "temperature": 22})
        assert r.status_code == 400, r.text

    def test_cuve_pleine_refusee(self, vigneron, cuve_test, parcelle_test):
        c, p = cuve_test(cap=10.0), parcelle_test()
        assert vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                        "date": _d(-1), "volume_hl": 9,
                                                        "densite_initiale": 1080}).status_code == 200
        r = vigneron.post(f"{API}/vendanges", json={"parcelle_id": p["id"], "cuve_id": c["id"],
                                                     "date": _d(-1), "volume_hl": 5})
        assert r.status_code == 400 and "hL" in r.json()["detail"]

    def test_millesimes_disponibles(self, vigneron):
        annees = vigneron.get(f"{API}/millesimes").json()
        assert 2026 in annees

    def test_millesime_ajout_suppression_scopes(self, vigneron, chef, autre_domaine):
        annee = date.today().year + 1
        assert vigneron.post(f"{API}/millesimes", json={"annee": annee}).status_code == 200
        try:
            assert annee in chef.get(f"{API}/millesimes").json()
            assert annee not in autre_domaine.get(f"{API}/millesimes").json()
        finally:
            assert vigneron.delete(f"{API}/millesimes/{annee}").status_code == 200
        assert annee not in vigneron.get(f"{API}/millesimes").json()

    def test_millesime_aberrant_refuse(self, vigneron):
        """Un millésime hors plage plausible doit être rejeté (400)."""
        r = vigneron.post(f"{API}/millesimes", json={"annee": 2999})
        if r.status_code == 200:
            vigneron.delete(f"{API}/millesimes/2999")
        assert r.status_code == 400, "aucune validation de plage sur POST /millesimes"

    def test_cuve_creee_visible_par_toute_l_equipe(self, vigneron, chef, cuve_test):
        """La base peut être vide (purge production) : on provisionne notre propre cuve."""
        c = cuve_test(cap=42.0)
        noms = [x["nom"].strip() for x in chef.get(f"{API}/cuves").json()]
        assert c["nom"].strip() in noms
