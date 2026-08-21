"""Restriction d'accès par domaine (multi-tenant) — itération 5."""
import os
import subprocess
import uuid

import pytest
import requests

BASE = os.environ.get("APP_URL", "https://wine-production-2.preview.emergentagent.com")
API = f"{BASE}/api"
TOKEN = "test_session_vigneron_2026"


def mongo(script):
    subprocess.run(["mongosh", "--quiet", "--eval", f"use('test_database');{script}"],
                   check=True, capture_output=True)


def session(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def equipe():
    return session(TOKEN)


@pytest.fixture
def utilisateur():
    """Crée un utilisateur + session pour un e-mail donné, avec nettoyage."""
    crees = []

    def _make(email, tenant=None):
        uid = f"test-user-{uuid.uuid4().hex[:8]}"
        tok = f"test_session_{uuid.uuid4().hex[:8]}"
        crees.append(uid)
        champ_tenant = f"tenant_id:'{tenant}'," if tenant else ""
        mongo(f"db.users.insertOne({{user_id:'{uid}',email:'{email}',name:'T',"
              f"{champ_tenant}created_at:new Date()}});"
              f"db.user_sessions.insertOne({{user_id:'{uid}',session_token:'{tok}',"
              f"expires_at:new Date(Date.now()+86400000),created_at:new Date()}});")
        return session(tok)

    yield _make
    for uid in crees:
        mongo(f"db.users.deleteOne({{user_id:'{uid}'}});db.user_sessions.deleteMany({{user_id:'{uid}'}});")


class TestRestrictionDomaine:
    def test_domaine_non_autorise_refuse(self, utilisateur):
        s = utilisateur("intrus@domaine-inconnu.com")
        for route in ["/auth/me", "/cuves", "/dashboard", "/parcelles", "/vinifications"]:
            r = s.get(f"{API}{route}")
            assert r.status_code == 403, f"{route} -> {r.status_code}"
            assert "n'est pas autorisé" in r.json()["detail"]

    def test_domaine_non_autorise_ne_peut_pas_ecrire(self, utilisateur):
        s = utilisateur("intrus@domaine-inconnu.com")
        r = s.post(f"{API}/cuves", json={"nom": "PIRATE", "capacite_hl": 10, "materiau": "inox"})
        assert r.status_code == 403

    def test_domaine_autorise_accede(self, equipe):
        r = equipe.get(f"{API}/auth/me")
        assert r.status_code == 200
        assert r.json()["tenant_id"] == "pourra.fr"
        assert r.json()["tenant_nom"] == "Domaine Pourra"

    def test_domaine_desactive_refuse(self, utilisateur):
        mongo("db.domaines.updateOne({domaine:'inactif-test.fr'},"
              "{$set:{actif:false,nom:'Inactif'}},{upsert:true});")
        s = utilisateur("chef@inactif-test.fr", tenant="inactif-test.fr")
        assert s.get(f"{API}/auth/me").status_code == 403
        mongo("db.domaines.deleteOne({domaine:'inactif-test.fr'});")

    def test_tenant_toujours_derive_de_l_email(self, utilisateur):
        """Un tenant_id falsifié en base ne donne pas accès aux données d'un autre domaine."""
        s = utilisateur("pirate@domaine-inconnu.com", tenant="pourra.fr")
        assert s.get(f"{API}/cuves").status_code == 403


class TestEquipePartagee:
    def test_deux_membres_meme_domaine_memes_donnees(self, equipe, utilisateur):
        collegue = utilisateur("collegue@pourra.fr", tenant="pourra.fr")
        c = equipe.post(f"{API}/cuves", json={"nom": f"TEST5_{uuid.uuid4().hex[:4]}",
                                             "capacite_hl": 12, "materiau": "inox"}).json()
        try:
            noms = [x["id"] for x in collegue.get(f"{API}/cuves").json()]
            assert c["id"] in noms
            assert collegue.get(f"{API}/cuves/{c['id']}").status_code == 200
            # le collègue peut aussi modifier et saisir
            assert collegue.put(f"{API}/cuves/{c['id']}", json={"capacite_hl": 14}).status_code == 200
            assert collegue.get(f"{API}/domaines").status_code == 200
        finally:
            equipe.delete(f"{API}/cuves/{c['id']}")


class TestIsolationEntreDomaines:
    def test_autre_domaine_ne_voit_rien(self, equipe, utilisateur):
        mongo("db.domaines.updateOne({domaine:'autre-domaine-test.fr'},"
              "{$set:{actif:true,nom:'Autre Domaine'}},{upsert:true});")
        autre = utilisateur("chef@autre-domaine-test.fr", tenant="autre-domaine-test.fr")
        c = equipe.post(f"{API}/cuves", json={"nom": f"TEST5B_{uuid.uuid4().hex[:4]}",
                                             "capacite_hl": 12, "materiau": "inox"}).json()
        try:
            assert all(x["id"] != c["id"] for x in autre.get(f"{API}/cuves").json())
            assert autre.get(f"{API}/cuves/{c['id']}").status_code == 404
            assert autre.delete(f"{API}/cuves/{c['id']}").status_code in (200, 404)
            # la cuve existe toujours pour l'équipe propriétaire
            assert equipe.get(f"{API}/cuves/{c['id']}").status_code == 200
            # son propre chai est vide
            assert autre.get(f"{API}/dashboard").json()["nb_cuves"] == 0
        finally:
            equipe.delete(f"{API}/cuves/{c['id']}")
            mongo("db.domaines.deleteOne({domaine:'autre-domaine-test.fr'});")
