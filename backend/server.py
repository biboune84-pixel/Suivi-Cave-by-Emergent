from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse, JSONResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
import os
import uuid
import json
import logging
from pathlib import Path
from pydantic import BaseModel, Field, BeforeValidator
from typing import List, Optional, Literal, Annotated
from datetime import datetime, timezone, timedelta

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Variable d'environnement obligatoire manquante : {name}. "
            "Définissez-la (fichier backend/.env en local, secret/variable d'environnement en production).")
    return value


GOOGLE_CLIENT_ID = _required_env("GOOGLE_CLIENT_ID")
client = AsyncIOMotorClient(_required_env('MONGO_URL'))
db = client[_required_env('DB_NAME')]
google_auth_request = google_requests.Request()

app = FastAPI()
api_router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)

CHAMPS_FR = {
    "nom": "Nom", "cepage": "Cépage", "capacite_hl": "Capacité (hL)", "volume_hl": "Volume (hL)",
    "densite": "Densité", "densite_initiale": "Densité initiale", "temperature": "Température (°C)",
    "poids_kg": "Poids (kg)", "surface_ha": "Surface (ha)", "millesime": "Millésime",
    "nb_bouteilles": "Nombre de bouteilles", "format_l": "Format (L)", "date": "Date",
    "tav": "TAV", "sucre_gl": "Sucres (g/L)", "ph": "pH", "type": "Type d'opération",
}


def message_fr(err: dict) -> str:
    champ = CHAMPS_FR.get(err["loc"][-1], str(err["loc"][-1]))
    t, ctx = err.get("type", ""), err.get("ctx") or {}
    if t in ("string_too_short", "missing"):
        return f"{champ} : champ obligatoire"
    if t == "string_too_long":
        return f"{champ} : {ctx.get('max_length')} caractères maximum"
    if t in ("greater_than", "greater_than_equal"):
        return f"{champ} : doit être supérieur ou égal à {ctx.get('gt', ctx.get('ge'))}"
    if t in ("less_than", "less_than_equal"):
        return f"{champ} : doit être inférieur ou égal à {ctx.get('lt', ctx.get('le'))}"
    if t.endswith("_parsing") or t.endswith("_type"):
        return f"{champ} : valeur invalide"
    return f"{champ} : {err.get('msg', 'valeur invalide')}"

NOW = lambda: datetime.now(timezone.utc)
def iso(dt): return dt.isoformat()


# ---------- Models ----------

NomNettoye = Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)]


class User(BaseModel):
    user_id: str
    email: str
    name: str
    picture: Optional[str] = None
    tenant_id: str  # domaine viticole (domaine de l'adresse e-mail) — périmètre des données
    tenant_nom: Optional[str] = None


class Parcelle(BaseModel):
    id: str = Field(default_factory=lambda: f"par_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    nom: str
    cepage: str
    surface_ha: Optional[float] = None
    millesime: int
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class ParcelleCreate(BaseModel):
    nom: NomNettoye = Field(min_length=1, max_length=80)
    cepage: NomNettoye = Field(min_length=1, max_length=60)
    surface_ha: Optional[float] = Field(default=None, ge=0, le=10000)
    millesime: int = Field(default=2026, ge=1900, le=2100)


class Maturite(BaseModel):
    id: str = Field(default_factory=lambda: f"mat_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    parcelle_id: str
    date: str
    sucre_gl: Optional[float] = None
    tav_potentiel: Optional[float] = None
    acidite_totale: Optional[float] = None
    ph: Optional[float] = None
    acide_malique: Optional[float] = None
    azote_assimilable: Optional[float] = None
    laboratoire: Optional[str] = None
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class MaturiteCreate(BaseModel):
    parcelle_id: str
    date: str
    sucre_gl: Optional[float] = None
    tav_potentiel: Optional[float] = None
    acidite_totale: Optional[float] = None
    ph: Optional[float] = None
    acide_malique: Optional[float] = None
    azote_assimilable: Optional[float] = None
    laboratoire: Optional[str] = None
    notes: Optional[str] = None


class Cuve(BaseModel):
    id: str = Field(default_factory=lambda: f"cuv_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    nom: str
    capacite_hl: float
    materiau: Literal["inox", "beton", "bois", "resine"] = "inox"
    statut: Literal["vide", "remplissage", "fa", "fa_terminee", "fml", "fml_terminee", "elevage", "embouteille"] = "vide"
    volume_hl: float = 0
    cepage: Optional[str] = None
    millesime: Optional[int] = None
    date_remplissage: Optional[str] = None
    densite_initiale: Optional[float] = None
    vinification_id: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class Vinification(BaseModel):
    """Un cycle de vinification (lot) : de la mise en cuve à la mise en bouteille."""
    id: str = Field(default_factory=lambda: f"vin_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    nom: str
    millesime: int
    cuve_id: str
    cepage: Optional[str] = None
    volume_hl: float = 0
    densite_initiale: Optional[float] = None
    statut: str = "fa"
    date_debut: str
    date_fin: Optional[str] = None
    cloturee: bool = False
    parcours: List[dict] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class CuveCreate(BaseModel):
    nom: NomNettoye = Field(min_length=1, max_length=60)
    capacite_hl: float = Field(gt=0, le=10000)
    materiau: Literal["inox", "beton", "bois", "resine"] = "inox"


class CuveUpdate(BaseModel):
    nom: Optional[NomNettoye] = Field(default=None, min_length=1, max_length=60)
    capacite_hl: Optional[float] = Field(default=None, gt=0, le=10000)
    materiau: Optional[str] = None
    statut: Optional[str] = None
    volume_hl: Optional[float] = None
    cepage: Optional[str] = None
    millesime: Optional[int] = None
    densite_initiale: Optional[float] = None
    date_remplissage: Optional[str] = None


class Vendange(BaseModel):
    id: str = Field(default_factory=lambda: f"ven_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    parcelle_id: str
    cuve_id: str
    vinification_id: Optional[str] = None
    millesime: int = 2026
    date: str
    poids_kg: Optional[float] = None
    volume_hl: float
    densite_initiale: Optional[float] = None
    sucre_gl: Optional[float] = None
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class VendangeCreate(BaseModel):
    parcelle_id: str
    cuve_id: str
    date: str
    millesime: Optional[int] = Field(default=None, ge=1900, le=2100)
    poids_kg: Optional[float] = Field(default=None, gt=0, le=1000000)
    volume_hl: float = Field(gt=0, le=10000)
    densite_initiale: Optional[float] = Field(default=None, ge=900, le=1200)
    sucre_gl: Optional[float] = None
    notes: Optional[str] = None


class Releve(BaseModel):
    id: str = Field(default_factory=lambda: f"rel_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    cuve_id: str
    vinification_id: Optional[str] = None
    date: str
    densite: float
    temperature: float
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class ReleveCreate(BaseModel):
    cuve_id: str
    date: str
    densite: float = Field(ge=900, le=1200)
    temperature: float = Field(ge=-5, le=60)
    notes: Optional[str] = None


class Analyse(BaseModel):
    id: str = Field(default_factory=lambda: f"ana_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    cuve_id: str
    vinification_id: Optional[str] = None
    date: str
    tav: Optional[float] = None
    sucres_residuels: Optional[float] = None
    acidite_totale: Optional[float] = None
    acidite_volatile: Optional[float] = None
    ph: Optional[float] = None
    acide_malique: Optional[float] = None
    so2_libre: Optional[float] = None
    so2_total: Optional[float] = None
    laboratoire: Optional[str] = None
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class AnalyseCreate(BaseModel):
    cuve_id: str
    date: str
    tav: Optional[float] = None
    sucres_residuels: Optional[float] = None
    acidite_totale: Optional[float] = None
    acidite_volatile: Optional[float] = None
    ph: Optional[float] = None
    acide_malique: Optional[float] = None
    so2_libre: Optional[float] = None
    so2_total: Optional[float] = None
    laboratoire: Optional[str] = None
    notes: Optional[str] = None


OP_TYPES = ["remontage", "delestage", "pigeage", "ajout_levures", "ajout_nutriment", "ajout_so2",
            "ajout_bacteries", "chaptalisation", "refroidissement", "rechauffage", "decuvage",
            "pressurage", "soutirage", "collage", "filtration", "assemblage", "autre"]

OP_LABELS_FR = {"soutirage": "soutirage", "decuvage": "décuvage", "pressurage": "pressurage",
                "assemblage": "assemblage", "filtration": "filtration"}


class Operation(BaseModel):
    id: str = Field(default_factory=lambda: f"ope_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    cuve_id: str
    vinification_id: Optional[str] = None
    date: str
    type: str
    duree_min: Optional[float] = None
    produit: Optional[str] = None
    dose: Optional[str] = None
    volume_hl: Optional[float] = None
    perte_lies_hl: Optional[float] = None
    cuve_destination_id: Optional[str] = None
    volume_transfere_hl: Optional[float] = None
    operateur: Optional[str] = None
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class OperationCreate(BaseModel):
    cuve_id: str
    date: str
    type: str
    duree_min: Optional[float] = None
    produit: Optional[str] = None
    dose: Optional[str] = None
    volume_hl: Optional[float] = None
    perte_lies_hl: Optional[float] = None
    cuve_destination_id: Optional[str] = None
    operateur: Optional[str] = None
    notes: Optional[str] = None


class Embouteillage(BaseModel):
    id: str = Field(default_factory=lambda: f"emb_{uuid.uuid4().hex[:10]}")
    tenant_id: Optional[str] = None
    user_id: Optional[str] = None
    cuve_id: str
    vinification_id: Optional[str] = None
    date: str
    nb_bouteilles: int
    format_l: float = 0.75
    volume_hl: Optional[float] = None
    lot: Optional[str] = None
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: iso(NOW()))


class EmbouteillageCreate(BaseModel):
    cuve_id: str
    date: str
    nb_bouteilles: int = Field(gt=0, le=10000000)
    format_l: float = Field(default=0.75, gt=0, le=20)
    lot: Optional[str] = None
    notes: Optional[str] = None


class ChatIn(BaseModel):
    message: str
    cuve_id: Optional[str] = None
    session_id: Optional[str] = None


# ---------- Domaines viticoles (tenants) ----------
async def domaine_autorise(email: str) -> dict:
    """Un tenant = le domaine de l'adresse e-mail Google. Seuls les domaines
    enregistrés et actifs peuvent se connecter ; toute l'équipe d'un domaine
    partage le même jeu de données."""
    dom = (email or "").split("@")[-1].strip().lower()
    if not dom:
        raise HTTPException(status_code=403, detail="Adresse e-mail invalide")
    d = await db.domaines.find_one({"domaine": dom, "actif": True}, {"_id": 0})
    if not d:
        raise HTTPException(
            status_code=403,
            detail=f"Accès refusé : le domaine « {dom} » n'est pas autorisé. "
                   "Connectez-vous avec l'adresse Google de votre domaine viticole.")
    return d


# ---------- Auth ----------
async def get_current_user(request: Request) -> User:
    token = request.cookies.get("session_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Non authentifié")
    sess = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not sess:
        raise HTTPException(status_code=401, detail="Session invalide")
    expires_at = sess["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < NOW():
        raise HTTPException(status_code=401, detail="Session expirée")
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable")
    # Le périmètre (tenant) est toujours re-dérivé de l'e-mail, jamais du token
    domaine = await domaine_autorise(user["email"])
    return User(user_id=user["user_id"], email=user["email"], name=user.get("name", ""),
                picture=user.get("picture"), tenant_id=domaine["domaine"],
                tenant_nom=domaine.get("nom"))


class GoogleAuthIn(BaseModel):
    credential: str  # ID token JWT renvoyé par Google Identity Services


@api_router.post("/auth/google")
async def auth_google(body: GoogleAuthIn, response: Response):
    try:
        claims = google_id_token.verify_oauth2_token(
            body.credential, google_auth_request, GOOGLE_CLIENT_ID)
    except ValueError:
        raise HTTPException(status_code=401, detail="Jeton Google invalide ou expiré")
    if not claims.get("email_verified", False):
        raise HTTPException(status_code=401, detail="Adresse e-mail Google non vérifiée")

    email = claims["email"]
    name = claims.get("name", "")
    picture = claims.get("picture")
    domaine = await domaine_autorise(email)
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        await db.users.update_one({"user_id": user_id},
                                 {"$set": {"name": name, "picture": picture,
                                           "tenant_id": domaine["domaine"]}})
    else:
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        await db.users.insert_one({"user_id": user_id, "email": email, "name": name,
                                   "picture": picture, "tenant_id": domaine["domaine"],
                                   "created_at": iso(NOW())})
    st = uuid.uuid4().hex
    await db.user_sessions.insert_one({"user_id": user_id, "session_token": st,
                                       "expires_at": NOW() + timedelta(days=7), "created_at": NOW()})
    response.set_cookie("session_token", st, httponly=True, secure=True, samesite="none",
                        path="/", max_age=7 * 24 * 3600)
    return {"user": {"user_id": user_id, "email": email, "name": name,
                     "picture": picture, "tenant_id": domaine["domaine"],
                     "tenant_nom": domaine.get("nom")}}


@api_router.get("/auth/me", response_model=User)
async def auth_me(user: User = Depends(get_current_user)):
    return user


@api_router.get("/domaines")
async def list_domaines(user: User = Depends(get_current_user)):
    """Domaines viticoles enregistrés (multi-domaine)."""
    return await db.domaines.find({}, {"_id": 0}).sort("domaine", 1).to_list(200)


@api_router.post("/auth/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get("session_token")
    if token:
        await db.user_sessions.delete_many({"session_token": token})
    response.delete_cookie("session_token", path="/", samesite="none", secure=True)
    return {"ok": True}


# ---------- Helpers ----------
async def cuve_or_404(cuve_id, tenant_id):
    c = await db.cuves.find_one({"id": cuve_id, "tenant_id": tenant_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Cuve introuvable")
    return c


def update_statut_vinif(cid, statut, tenant_id=None):
    q = {"cuve_id": cid, "cloturee": False}
    if tenant_id:
        q["tenant_id"] = tenant_id
    return db.vinifications.update_one(q, {"$set": {"statut": statut}})


def analyse_fermentation(releves, cuve):
    """Règles simples: vitesse, stagnation, température."""
    alerts = []
    rs = sorted(releves, key=lambda r: r["date"])
    if rs:
        last = rs[-1]
        if last["temperature"] > 30:
            alerts.append({"niveau": "danger", "titre": "Température élevée",
                           "message": f"{last['temperature']:.1f} °C — risque d'arrêt de fermentation. Refroidir la cuve."})
        elif last["temperature"] < 14 and cuve.get("statut") == "fa":
            alerts.append({"niveau": "warning", "titre": "Température basse",
                           "message": f"{last['temperature']:.1f} °C — fermentation ralentie."})
    if len(rs) >= 2:
        last, prev = rs[-1], rs[-2]
        delta = prev["densite"] - last["densite"]
        if cuve.get("statut") in ("fa", "remplissage"):
            if last["densite"] > 1005 and delta < 1:
                alerts.append({"niveau": "danger", "titre": "Fermentation possiblement bloquée",
                               "message": f"Densité stable ({last['densite']:.0f}) depuis le dernier relevé. Envisager un remontage aéré et un apport de nutriment azoté."})
            if delta > 15:
                alerts.append({"niveau": "warning", "titre": "Fermentation très rapide",
                               "message": f"Chute de {delta:.0f} points de densité. Surveiller la température et envisager un refroidissement."})
    if rs and rs[-1]["densite"] <= 995 and cuve.get("statut") == "fa":
        alerts.append({"niveau": "info", "titre": "Fin de fermentation alcoolique probable",
                       "message": "Densité sous 995. Confirmer par une analyse de sucres résiduels (< 2 g/L)."})
    return alerts


def tav_estime(cuve, releves):
    di = cuve.get("densite_initiale")
    rs = sorted(releves, key=lambda r: r["date"])
    if not di or not rs:
        return None
    return round((di - rs[-1]["densite"]) / 7.6, 1)


def check_date(date: str, vinif=None, label="cette saisie", dernier_fin=None):
    """Verrouillages temporels : pas de saisie dans le futur ni avant le début du cycle."""
    auj = iso(NOW())[:10]
    if date > auj:
        raise HTTPException(status_code=400, detail=f"Date dans le futur : impossible d'enregistrer {label} après aujourd'hui ({auj})")
    if vinif:
        if vinif.get("cloturee"):
            raise HTTPException(status_code=400,
                                detail=f"Cycle clôturé le {vinif.get('date_fin')} : plus aucune saisie possible sur ce lot")
        debut = vinif.get("date_debut")
        if debut and date < debut:
            raise HTTPException(status_code=400,
                                detail=f"Date antérieure à la mise en cuve ({debut}) : impossible d'enregistrer {label} le {date}")
        fin = vinif.get("date_fin")
        if fin and date > fin:
            raise HTTPException(status_code=400,
                                detail=f"Date postérieure à la fin du cycle ({fin})")
    if dernier_fin and date <= dernier_fin:
        raise HTTPException(status_code=400,
                            detail=f"Le lot précédent de cette cuve a été mis en bouteille le {dernier_fin} : "
                                   f"impossible d'enregistrer {label} à cette date")


async def dernier_lot_clos(cuve_id, tenant_id):
    """Date de mise en bouteille du dernier lot clôturé de la cuve."""
    last = await db.vinifications.find(
        {"cuve_id": cuve_id, "tenant_id": tenant_id, "cloturee": True}, {"_id": 0}
    ).sort("date_fin", -1).to_list(1)
    return last[0].get("date_fin") if last else None


async def vinif_courante(cuve, date=None):
    """Cycle de vinification en cours dans la cuve, créé à la volée si besoin."""
    vid = cuve.get("vinification_id")
    if vid:
        v = await db.vinifications.find_one({"id": vid}, {"_id": 0})
        if v:
            return v
    debut = cuve.get("date_remplissage") or date or iso(NOW())[:10]
    v = Vinification(
        user_id=cuve.get("user_id"), tenant_id=cuve.get("tenant_id"),
        nom=f"{cuve['nom']} · {cuve.get('cepage') or 'lot'} {cuve.get('millesime') or NOW().year}",
        millesime=cuve.get("millesime") or NOW().year,
        cuve_id=cuve["id"], cepage=cuve.get("cepage"),
        volume_hl=cuve.get("volume_hl") or 0,
        densite_initiale=cuve.get("densite_initiale"),
        statut=cuve.get("statut") if cuve.get("statut") != "vide" else "fa",
        date_debut=debut,
        parcours=[{"cuve_id": cuve["id"], "cuve_nom": cuve["nom"],
                   "date": debut,
                   "motif": "début de suivi"}],
    ).model_dump()
    await db.vinifications.insert_one(v)
    await db.cuves.update_one({"id": cuve["id"]}, {"$set": {"vinification_id": v["id"]}})
    cuve["vinification_id"] = v["id"]
    return v


def vider_cuve():
    return {"statut": "vide", "volume_hl": 0, "cepage": None, "millesime": None,
            "densite_initiale": None, "date_remplissage": None, "vinification_id": None}


# ---------- Parcelles / Maturité ----------
@api_router.post("/parcelles", response_model=Parcelle)
async def create_parcelle(body: ParcelleCreate, user: User = Depends(get_current_user)):
    data = body.model_dump()
    data["nom"] = data["nom"].strip()
    data["cepage"] = data["cepage"].strip()
    p = Parcelle(**data, user_id=user.user_id, tenant_id=user.tenant_id)
    await db.parcelles.insert_one(p.model_dump())
    return p


@api_router.get("/parcelles", response_model=List[Parcelle])
async def list_parcelles(millesime: Optional[int] = None, user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if millesime:
        q["millesime"] = millesime
    return await db.parcelles.find(q, {"_id": 0}).sort("nom", 1).to_list(500)


@api_router.get("/millesimes")
async def list_millesimes(user: User = Depends(get_current_user)):
    vals = set(await db.millesimes.distinct("annee", {"tenant_id": user.tenant_id}))
    for col, field in [(db.parcelles, "millesime"), (db.vendanges, "millesime"), (db.cuves, "millesime")]:
        vals.update(v for v in await col.distinct(field, {"tenant_id": user.tenant_id}) if v)
    vals.add(2026)
    return sorted(vals, reverse=True)


@api_router.post("/millesimes")
async def add_millesime(body: dict, user: User = Depends(get_current_user)):
    try:
        annee = int(body["annee"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Millésime invalide")
    maxi = NOW().year + 2
    if not 1900 <= annee <= maxi:
        raise HTTPException(status_code=400,
                            detail=f"Millésime hors plage : indiquez une année entre 1900 et {maxi}")
    await db.millesimes.update_one({"tenant_id": user.tenant_id, "annee": annee},
                                  {"$setOnInsert": {"created_at": iso(NOW())}}, upsert=True)
    return await list_millesimes(user)


@api_router.delete("/millesimes/{annee}")
async def delete_millesime(annee: int, user: User = Depends(get_current_user)):
    for col, field in [(db.parcelles, "millesime"), (db.vendanges, "millesime"), (db.cuves, "millesime")]:
        if await col.count_documents({"tenant_id": user.tenant_id, field: annee}):
            raise HTTPException(status_code=400, detail=f"Le millésime {annee} contient des données")
    r = await db.millesimes.delete_one({"tenant_id": user.tenant_id, "annee": annee})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail=f"Millésime {annee} introuvable")
    return await list_millesimes(user)


@api_router.put("/parcelles/{pid}", response_model=Parcelle)
async def update_parcelle(pid: str, body: ParcelleCreate, user: User = Depends(get_current_user)):
    p = await db.parcelles.find_one({"id": pid, "tenant_id": user.tenant_id}, {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Parcelle introuvable")
    data = body.model_dump()
    data["nom"] = data["nom"].strip()
    data["cepage"] = data["cepage"].strip()
    await db.parcelles.update_one({"id": pid, "tenant_id": user.tenant_id}, {"$set": data})
    return Parcelle(**{**p, **data})


@api_router.delete("/parcelles/{pid}")
async def delete_parcelle(pid: str, user: User = Depends(get_current_user)):
    r = await db.parcelles.delete_one({"id": pid, "tenant_id": user.tenant_id})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Parcelle introuvable")
    await db.maturites.delete_many({"parcelle_id": pid, "tenant_id": user.tenant_id})
    return {"ok": True}


@api_router.post("/maturites", response_model=Maturite)
async def create_maturite(body: MaturiteCreate, user: User = Depends(get_current_user)):
    check_date(body.date, None, "cette analyse de maturité")
    m = Maturite(**body.model_dump(), user_id=user.user_id, tenant_id=user.tenant_id)
    if m.tav_potentiel is None and m.sucre_gl:
        m.tav_potentiel = round(m.sucre_gl / 16.83, 1)
    await db.maturites.insert_one(m.model_dump())
    return m


@api_router.get("/maturites", response_model=List[Maturite])
async def list_maturites(parcelle_id: Optional[str] = None, millesime: Optional[int] = None,
                         user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if parcelle_id:
        q["parcelle_id"] = parcelle_id
    if millesime:
        ids = await db.parcelles.distinct("id", {"tenant_id": user.tenant_id, "millesime": millesime})
        q["parcelle_id"] = {"$in": ids} if not parcelle_id else parcelle_id
    return await db.maturites.find(q, {"_id": 0}).sort("date", 1).to_list(1000)


@api_router.put("/maturites/{mid}", response_model=Maturite)
async def update_maturite(mid: str, body: MaturiteCreate, user: User = Depends(get_current_user)):
    m0 = await db.maturites.find_one({"id": mid, "tenant_id": user.tenant_id}, {"_id": 0})
    if not m0:
        raise HTTPException(status_code=404, detail="Résultat introuvable")
    upd = body.model_dump()
    upd["tav_potentiel"] = round(upd["sucre_gl"] / 16.83, 1) if upd.get("sucre_gl") else None
    await db.maturites.update_one({"id": mid}, {"$set": upd})
    return Maturite(**{**m0, **upd})


@api_router.delete("/maturites/{mid}")
async def delete_maturite(mid: str, user: User = Depends(get_current_user)):
    r = await db.maturites.delete_one({"id": mid, "tenant_id": user.tenant_id})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Résultat de maturité introuvable")
    return {"ok": True}


# ---------- Cuves ----------
@api_router.post("/cuves", response_model=Cuve)
async def create_cuve(body: CuveCreate, user: User = Depends(get_current_user)):
    data = body.model_dump()
    data["nom"] = data["nom"].strip()
    c = Cuve(**data, user_id=user.user_id, tenant_id=user.tenant_id)
    await db.cuves.insert_one(c.model_dump())
    return c


@api_router.get("/cuves")
async def list_cuves(millesime: Optional[int] = None, user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if millesime:
        q["$or"] = [{"millesime": millesime}, {"millesime": None}]
    cuves = await db.cuves.find(q, {"_id": 0}).sort("nom", 1).to_list(500)
    out = []
    for c in cuves:
        vid = c.get("vinification_id")
        releves = await db.releves.find({"vinification_id": vid, "tenant_id": user.tenant_id}, {"_id": 0}).sort("date", 1).to_list(1000) if vid else []
        last = releves[-1] if releves else None
        out.append({**c, "dernier_releve": last, "nb_releves": len(releves),
                    "tav_estime": tav_estime(c, releves),
                    "alertes": analyse_fermentation(releves, c) if vid else []})
    return out


@api_router.get("/cuves/{cid}")
async def get_cuve(cid: str, user: User = Depends(get_current_user)):
    c = await cuve_or_404(cid, user.tenant_id)
    vid = c.get("vinification_id")
    vinif = await db.vinifications.find_one({"id": vid}, {"_id": 0}) if vid else None
    f = {"vinification_id": vid, "tenant_id": user.tenant_id} if vid else {"id": "__none__"}
    releves = await db.releves.find(f, {"_id": 0}).sort("date", 1).to_list(2000) if vid else []
    analyses = await db.analyses.find(f, {"_id": 0}).sort("date", -1).to_list(500) if vid else []
    operations = await db.operations.find(f, {"_id": 0}).sort("date", -1).to_list(1000) if vid else []
    vendanges = await db.vendanges.find(f, {"_id": 0}).sort("date", 1).to_list(200) if vid else []
    historique = await db.vinifications.find(
        {"tenant_id": user.tenant_id, "parcours.cuve_id": cid}, {"_id": 0}
    ).sort("date_debut", -1).to_list(200)
    historique = [h for h in historique if h["id"] != vid]
    embouteillages = await db.embouteillages.find({"cuve_id": cid, "tenant_id": user.tenant_id}, {"_id": 0}).sort("date", -1).to_list(100)
    pertes = sum((o.get("perte_lies_hl") or 0) for o in operations)
    return {"cuve": c, "vinification": vinif, "releves": releves, "analyses": analyses,
            "operations": operations, "vendanges": vendanges, "embouteillages": embouteillages,
            "historique_vinifications": historique,
            "pertes_lies_hl": round(pertes, 2), "tav_estime": tav_estime(c, releves),
            "alertes": analyse_fermentation(releves, c) if vid else []}


@api_router.get("/vinifications")
async def list_vinifications(millesime: Optional[int] = None, user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if millesime:
        q["millesime"] = millesime
    return await db.vinifications.find(q, {"_id": 0}).sort("date_debut", -1).to_list(500)


@api_router.get("/vinifications/{vid}")
async def get_vinification(vid: str, user: User = Depends(get_current_user)):
    v = await db.vinifications.find_one({"id": vid, "tenant_id": user.tenant_id}, {"_id": 0})
    if not v:
        raise HTTPException(status_code=404, detail="Vinification introuvable")
    f = {"vinification_id": vid, "tenant_id": user.tenant_id}
    return {"vinification": v,
            "releves": await db.releves.find(f, {"_id": 0}).sort("date", 1).to_list(2000),
            "analyses": await db.analyses.find(f, {"_id": 0}).sort("date", -1).to_list(500),
            "operations": await db.operations.find(f, {"_id": 0}).sort("date", -1).to_list(1000),
            "vendanges": await db.vendanges.find(f, {"_id": 0}).sort("date", 1).to_list(200),
            "embouteillages": await db.embouteillages.find(f, {"_id": 0}).sort("date", -1).to_list(100)}


@api_router.put("/cuves/{cid}", response_model=Cuve)
async def update_cuve(cid: str, body: CuveUpdate, user: User = Depends(get_current_user)):
    await cuve_or_404(cid, user.tenant_id)
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "nom" in upd:
        upd["nom"] = upd["nom"].strip()
    if upd:
        await db.cuves.update_one({"id": cid, "tenant_id": user.tenant_id}, {"$set": upd})
    if upd.get("statut"):
        await update_statut_vinif(cid, upd["statut"], user.tenant_id)
    c = await cuve_or_404(cid, user.tenant_id)
    return Cuve(**c)


@api_router.delete("/cuves/{cid}")
async def delete_cuve(cid: str, user: User = Depends(get_current_user)):
    await cuve_or_404(cid, user.tenant_id)
    vinifs = await db.vinifications.find({"cuve_id": cid, "tenant_id": user.tenant_id}, {"_id": 0}).to_list(500)
    vids = [v["id"] for v in vinifs]
    await db.cuves.delete_one({"id": cid, "tenant_id": user.tenant_id})
    await db.vinifications.delete_many({"cuve_id": cid, "tenant_id": user.tenant_id})
    for col in [db.releves, db.analyses, db.operations, db.vendanges, db.embouteillages]:
        await col.delete_many({"$or": [{"cuve_id": cid}, {"vinification_id": {"$in": vids}}],
                               "tenant_id": user.tenant_id})
    return {"ok": True}


# ---------- Vendanges ----------
@api_router.post("/vendanges", response_model=Vendange)
async def create_vendange(body: VendangeCreate, user: User = Depends(get_current_user)):
    cuve = await cuve_or_404(body.cuve_id, user.tenant_id)
    parcelle = await db.parcelles.find_one({"id": body.parcelle_id, "tenant_id": user.tenant_id}, {"_id": 0})
    if not parcelle:
        raise HTTPException(status_code=404, detail="Parcelle introuvable")
    if cuve.get("statut") == "embouteille":
        raise HTTPException(status_code=400, detail="Cuve embouteillée : déclarez-la vide avant de l'utiliser")
    dispo = round(cuve["capacite_hl"] - (cuve.get("volume_hl") or 0), 2)
    if dispo <= 0:
        raise HTTPException(status_code=400, detail=f"Cuve {cuve['nom']} pleine ({cuve['capacite_hl']} hL)")
    if body.volume_hl > dispo:
        raise HTTPException(status_code=400,
                            detail=f"Volume trop important : {dispo} hL disponibles dans {cuve['nom']}")
    data = body.model_dump()
    data["millesime"] = body.millesime or parcelle["millesime"]
    check_date(body.date, None, "cette vendange",
               await dernier_lot_clos(cuve["id"], user.tenant_id) if not cuve.get("vinification_id") else None)
    vinif = None
    if cuve.get("vinification_id"):
        vinif = await db.vinifications.find_one({"id": cuve["vinification_id"]}, {"_id": 0})
    if vinif and vinif["millesime"] != data["millesime"]:
        raise HTTPException(status_code=400,
                            detail=f"{cuve['nom']} contient déjà du millésime {vinif['millesime']}")
    if vinif:
        check_date(body.date, vinif, "cette vendange")
    if vinif is None:
        vinif = Vinification(
            user_id=user.user_id, tenant_id=user.tenant_id,
            nom=f"{cuve['nom']} · {parcelle['cepage']} {data['millesime']}",
            millesime=data["millesime"], cuve_id=cuve["id"], cepage=parcelle["cepage"],
            densite_initiale=body.densite_initiale, date_debut=body.date,
            parcours=[{"cuve_id": cuve["id"], "cuve_nom": cuve["nom"], "date": body.date, "motif": "mise en cuve"}],
        ).model_dump()
        await db.vinifications.insert_one(vinif)
    data["vinification_id"] = vinif["id"]
    v = Vendange(**data, user_id=user.user_id, tenant_id=user.tenant_id)
    await db.vendanges.insert_one(v.model_dump())
    nouveau_volume = round((cuve.get("volume_hl") or 0) + v.volume_hl, 2)
    upd = {"volume_hl": nouveau_volume,
           "date_remplissage": cuve.get("date_remplissage") or v.date,
           "cepage": cuve.get("cepage") or parcelle["cepage"],
           "millesime": v.millesime, "vinification_id": vinif["id"]}
    if cuve.get("statut") in ("vide", "remplissage"):
        upd["statut"] = "fa"
    if v.densite_initiale and not cuve.get("densite_initiale"):
        upd["densite_initiale"] = v.densite_initiale
    await db.cuves.update_one({"id": v.cuve_id}, {"$set": upd})
    vupd = {"volume_hl": nouveau_volume, "statut": upd.get("statut", cuve.get("statut"))}
    if v.densite_initiale and not vinif.get("densite_initiale"):
        vupd["densite_initiale"] = v.densite_initiale
    await db.vinifications.update_one({"id": vinif["id"]}, {"$set": vupd})
    return v


@api_router.get("/vendanges", response_model=List[Vendange])
async def list_vendanges(millesime: Optional[int] = None, user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if millesime:
        q["millesime"] = millesime
    return await db.vendanges.find(q, {"_id": 0}).sort("date", -1).to_list(1000)


@api_router.delete("/vendanges/{vid}")
async def delete_vendange(vid: str, user: User = Depends(get_current_user)):
    v = await db.vendanges.find_one({"id": vid, "tenant_id": user.tenant_id}, {"_id": 0})
    if not v:
        raise HTTPException(status_code=404, detail="Vendange introuvable")
    cuve = await db.cuves.find_one({"id": v["cuve_id"], "tenant_id": user.tenant_id}, {"_id": 0})
    r = await db.vendanges.delete_one({"id": vid, "tenant_id": user.tenant_id})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Vendange introuvable")
    if cuve:
        vol = round(max(0, (cuve.get("volume_hl") or 0) - v["volume_hl"]), 2)
        if vol == 0:
            await db.cuves.update_one({"id": cuve["id"]}, {"$set": vider_cuve()})
            if cuve.get("vinification_id"):
                await db.vinifications.delete_one({"id": cuve["vinification_id"], "cloturee": False})
        else:
            await db.cuves.update_one({"id": cuve["id"]}, {"$set": {"volume_hl": vol}})
            await db.vinifications.update_one({"id": cuve.get("vinification_id")}, {"$set": {"volume_hl": vol}})
    return {"ok": True}


# ---------- Relevés ----------
@api_router.post("/releves", response_model=Releve)
async def create_releve(body: ReleveCreate, user: User = Depends(get_current_user)):
    cuve = await cuve_or_404(body.cuve_id, user.tenant_id)
    check_date(body.date, None, "ce relevé",
               await dernier_lot_clos(cuve["id"], user.tenant_id) if not cuve.get("vinification_id") else None)
    vinif = await vinif_courante(cuve, body.date)
    check_date(body.date, vinif, "ce relevé")
    r = Releve(**body.model_dump(), user_id=user.user_id, tenant_id=user.tenant_id, vinification_id=vinif["id"])
    await db.releves.insert_one(r.model_dump())
    return r


@api_router.get("/releves", response_model=List[Releve])
async def list_releves(cuve_id: Optional[str] = None, vinification_id: Optional[str] = None,
                       user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if cuve_id:
        q["cuve_id"] = cuve_id
    if vinification_id:
        q["vinification_id"] = vinification_id
    return await db.releves.find(q, {"_id": 0}).sort("date", 1).to_list(2000)


@api_router.delete("/releves/{rid}")
async def delete_releve(rid: str, user: User = Depends(get_current_user)):
    r = await db.releves.delete_one({"id": rid, "tenant_id": user.tenant_id})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Relevé introuvable")
    return {"ok": True}


# ---------- Analyses ----------
@api_router.post("/analyses", response_model=Analyse)
async def create_analyse(body: AnalyseCreate, user: User = Depends(get_current_user)):
    cuve = await cuve_or_404(body.cuve_id, user.tenant_id)
    check_date(body.date, None, "cette analyse",
               await dernier_lot_clos(cuve["id"], user.tenant_id) if not cuve.get("vinification_id") else None)
    vinif = await vinif_courante(cuve, body.date)
    check_date(body.date, vinif, "cette analyse")
    a = Analyse(**body.model_dump(), user_id=user.user_id, tenant_id=user.tenant_id, vinification_id=vinif["id"])
    await db.analyses.insert_one(a.model_dump())
    return a


@api_router.get("/analyses", response_model=List[Analyse])
async def list_analyses(cuve_id: Optional[str] = None, vinification_id: Optional[str] = None,
                        user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if cuve_id:
        q["cuve_id"] = cuve_id
    if vinification_id:
        q["vinification_id"] = vinification_id
    return await db.analyses.find(q, {"_id": 0}).sort("date", -1).to_list(1000)


@api_router.put("/analyses/{aid}", response_model=Analyse)
async def update_analyse(aid: str, body: AnalyseCreate, user: User = Depends(get_current_user)):
    a = await db.analyses.find_one({"id": aid, "tenant_id": user.tenant_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Analyse introuvable")
    upd = body.model_dump()
    upd.pop("cuve_id", None)
    await db.analyses.update_one({"id": aid}, {"$set": upd})
    return Analyse(**{**a, **upd})


@api_router.delete("/analyses/{aid}")
async def delete_analyse(aid: str, user: User = Depends(get_current_user)):
    r = await db.analyses.delete_one({"id": aid, "tenant_id": user.tenant_id})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Analyse introuvable")
    return {"ok": True}


# ---------- Opérations ----------
@api_router.get("/operations/types")
async def op_types():
    return OP_TYPES


@api_router.post("/operations", response_model=Operation)
async def create_operation(body: OperationCreate, user: User = Depends(get_current_user)):
    cuve = await cuve_or_404(body.cuve_id, user.tenant_id)
    check_date(body.date, None, "cette opération",
               await dernier_lot_clos(cuve["id"], user.tenant_id) if not cuve.get("vinification_id") else None)
    vinif = await vinif_courante(cuve, body.date)
    check_date(body.date, vinif, "cette opération")
    volume_source = cuve.get("volume_hl") or 0
    perte = body.perte_lies_hl or 0
    if perte > volume_source:
        raise HTTPException(status_code=400,
                            detail=f"Perte de lies ({perte} hL) supérieure au volume de {cuve['nom']} ({volume_source} hL)")

    o = Operation(**body.model_dump(), user_id=user.user_id, tenant_id=user.tenant_id, vinification_id=vinif["id"])

    if body.cuve_destination_id:
        if body.cuve_destination_id == cuve["id"]:
            raise HTTPException(status_code=400, detail="La cuve de destination doit être différente")
        dest = await cuve_or_404(body.cuve_destination_id, user.tenant_id)
        transfere = round(volume_source - perte, 2)
        if transfere <= 0:
            raise HTTPException(status_code=400, detail="Volume à transférer nul")
        dispo_dest = round(dest["capacite_hl"] - (dest.get("volume_hl") or 0), 2)
        if transfere > dispo_dest:
            raise HTTPException(status_code=400,
                                detail=f"{dest['nom']} ne peut recevoir que {dispo_dest} hL (transfert de {transfere} hL)")
        if dest.get("vinification_id") and dest["vinification_id"] != vinif["id"]:
            raise HTTPException(status_code=400, detail=f"{dest['nom']} contient déjà un autre vin")
        o.volume_transfere_hl = transfere
        await db.operations.insert_one(o.model_dump())
        # la cuve source est vidée, le cycle de vinification suit le vin
        await db.cuves.update_one({"id": cuve["id"]}, {"$set": vider_cuve()})
        await db.cuves.update_one({"id": dest["id"]}, {"$set": {
            "volume_hl": round((dest.get("volume_hl") or 0) + transfere, 2),
            "statut": cuve.get("statut"), "cepage": cuve.get("cepage"),
            "millesime": cuve.get("millesime"), "densite_initiale": cuve.get("densite_initiale"),
            "date_remplissage": dest.get("date_remplissage") or body.date,
            "vinification_id": vinif["id"]}})
        await db.vinifications.update_one({"id": vinif["id"]}, {
            "$set": {"cuve_id": dest["id"], "volume_hl": round((dest.get("volume_hl") or 0) + transfere, 2)},
            "$push": {"parcours": {"cuve_id": dest["id"], "cuve_nom": dest["nom"], "date": body.date,
                                   "motif": OP_LABELS_FR.get(body.type, body.type),
                                   "volume_hl": transfere, "perte_lies_hl": perte}}})
        return o

    await db.operations.insert_one(o.model_dump())
    if perte:
        nouveau = round(max(0, volume_source - perte), 2)
        await db.cuves.update_one({"id": cuve["id"]}, {"$set": {"volume_hl": nouveau}})
        await db.vinifications.update_one({"id": vinif["id"]}, {"$set": {"volume_hl": nouveau}})
    return o


@api_router.get("/operations", response_model=List[Operation])
async def list_operations(cuve_id: Optional[str] = None, vinification_id: Optional[str] = None,
                          user: User = Depends(get_current_user)):
    q = {"tenant_id": user.tenant_id}
    if cuve_id:
        q["cuve_id"] = cuve_id
    if vinification_id:
        q["vinification_id"] = vinification_id
    return await db.operations.find(q, {"_id": 0}).sort("date", -1).to_list(2000)


@api_router.delete("/operations/{oid}")
async def delete_operation(oid: str, user: User = Depends(get_current_user)):
    r = await db.operations.delete_one({"id": oid, "tenant_id": user.tenant_id})
    if not r.deleted_count:
        raise HTTPException(status_code=404, detail="Opération introuvable")
    return {"ok": True}


# ---------- Embouteillage ----------
@api_router.post("/embouteillages", response_model=Embouteillage)
async def create_embouteillage(body: EmbouteillageCreate, user: User = Depends(get_current_user)):
    cuve = await cuve_or_404(body.cuve_id, user.tenant_id)
    if not cuve.get("vinification_id") and not (cuve.get("volume_hl") or 0):
        raise HTTPException(status_code=400,
                            detail=f"{cuve['nom']} est vide : rien à mettre en bouteille")
    check_date(body.date, None, "cette mise en bouteille")
    vinif = await vinif_courante(cuve)
    check_date(body.date, vinif, "cette mise en bouteille")
    e = Embouteillage(**body.model_dump(), user_id=user.user_id, tenant_id=user.tenant_id, vinification_id=vinif["id"])
    e.volume_hl = round(e.nb_bouteilles * e.format_l / 100, 2)
    await db.embouteillages.insert_one(e.model_dump())
    # Le cycle est clôturé, la cuve est vidée et redevient disponible
    await db.vinifications.update_one({"id": vinif["id"]}, {
        "$set": {"cloturee": True, "date_fin": e.date, "statut": "embouteille", "volume_hl": 0},
        "$push": {"parcours": {"cuve_id": cuve["id"], "cuve_nom": cuve["nom"], "date": e.date,
                               "motif": "mise en bouteille", "nb_bouteilles": e.nb_bouteilles}}})
    await db.cuves.update_one({"id": e.cuve_id}, {"$set": vider_cuve()})
    return e


@api_router.get("/embouteillages", response_model=List[Embouteillage])
async def list_embouteillages(user: User = Depends(get_current_user)):
    return await db.embouteillages.find({"tenant_id": user.tenant_id}, {"_id": 0}).sort("date", -1).to_list(500)


# ---------- Dashboard ----------
@api_router.get("/dashboard")
async def dashboard(millesime: Optional[int] = None, user: User = Depends(get_current_user)):
    cuves = await list_cuves(millesime, user)
    total_alertes = sum(len(c["alertes"]) for c in cuves)
    en_fa = len([c for c in cuves if c["statut"] == "fa"])
    en_fml = len([c for c in cuves if c["statut"] == "fml"])
    volume = round(sum(c.get("volume_hl") or 0 for c in cuves), 2)
    q = {"tenant_id": user.tenant_id}
    if millesime:
        q["millesime"] = millesime
    vendanges = await db.vendanges.find(q, {"_id": 0}).to_list(2000)
    vinifs = await db.vinifications.find(q, {"_id": 0}).to_list(500)
    return {"nb_cuves": len(cuves), "en_fa": en_fa, "en_fml": en_fml, "volume_total_hl": volume,
            "total_alertes": total_alertes,
            "nb_vinifications": len(vinifs),
            "nb_vinifications_cloturees": len([v for v in vinifs if v.get("cloturee")]),
            "poids_vendange_kg": round(sum(v.get("poids_kg") or 0 for v in vendanges), 1),
            "cuves": cuves}


# ---------- Assistant IA ----------
@api_router.post("/assistant")
async def assistant(body: ChatIn, user: User = Depends(get_current_user)):
    from emergentintegrations.llm.chat import LlmChat, UserMessage, TextDelta, StreamDone

    contexte = ""
    if body.cuve_id:
        data = await get_cuve(body.cuve_id, user)
        c = data["cuve"]
        rs = data["releves"][-12:]
        contexte = (f"\n\nContexte cuve {c['nom']} ({c['materiau']}, {c['capacite_hl']} hL) — "
                    f"statut: {c['statut']}, volume: {c['volume_hl']} hL, cépage: {c.get('cepage')}, "
                    f"densité initiale: {c.get('densite_initiale')}, TAV estimé: {data['tav_estime']}.\n"
                    f"Relevés récents: {json.dumps(rs, ensure_ascii=False)}\n"
                    f"Analyses: {json.dumps(data['analyses'][:5], ensure_ascii=False)}\n"
                    f"Opérations: {json.dumps(data['operations'][:10], ensure_ascii=False)}")

    # Le fil est toujours celui du domaine : un session_id fourni par le client est ignoré
    session_id = f"assist_{user.tenant_id}"
    chat = LlmChat(
        api_key=os.environ['EMERGENT_LLM_KEY'],
        session_id=session_id,
        system_message=("Tu es un œnologue conseil expert, assistant d'un vigneron pendant les vendanges. "
                        "Tu réponds en français, de façon concise et opérationnelle (puces courtes). "
                        "IMPORTANT : réponds en texte brut, SANS markdown (pas de #, ##, **, ---, ni tableaux). "
                        "Utilise des tirets simples pour les listes et des majuscules pour les titres de section. "
                        "Tu t'appuies sur les données de cuve fournies (densité, température, analyses, opérations) "
                        "pour détecter fermentations lentes/bloquées, risques thermiques, déviations d'acidité volatile, "
                        "et proposer des actions concrètes (remontage, nutriments, ensemencement, SO2, soutirage). "
                        "Tu rappelles que tes conseils ne remplacent pas une analyse de laboratoire.")
    ).with_model("anthropic", "claude-sonnet-4-6")

    history = await db.chat_messages.find(
        {"session_id": session_id, "tenant_id": user.tenant_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(20)
    hist_txt = "\n".join(f"{m['role']}: {m['content']}" for m in history[-8:])
    prompt = (f"Historique récent:\n{hist_txt}\n\n" if hist_txt else "") + body.message + contexte

    await db.chat_messages.insert_one({"session_id": session_id, "tenant_id": user.tenant_id,
                                       "user_id": user.user_id, "role": "user",
                                       "content": body.message, "created_at": iso(NOW())})

    async def gen():
        full = ""
        try:
            async for ev in chat.stream_message(UserMessage(text=prompt)):
                if isinstance(ev, TextDelta):
                    full += ev.content
                    yield f"data: {json.dumps({'delta': ev.content})}\n\n"
                elif isinstance(ev, StreamDone):
                    break
        except Exception as e:
            logger.exception("assistant error")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        await db.chat_messages.insert_one({"session_id": session_id, "tenant_id": user.tenant_id,
                                          "user_id": user.user_id, "role": "assistant",
                                          "content": full, "created_at": iso(NOW())})
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@api_router.get("/assistant/history")
async def assistant_history(user: User = Depends(get_current_user)):
    sid = f"assist_{user.tenant_id}"
    return await db.chat_messages.find(
        {"session_id": sid, "tenant_id": user.tenant_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(100)


@api_router.get("/")
async def root():
    return {"message": "Vendange API"}


app.include_router(api_router)


@app.exception_handler(RequestValidationError)
async def validation_fr(request: Request, exc: RequestValidationError):
    """Messages de validation lisibles en français (contrat d'erreur homogène : detail = str)."""
    msgs = [message_fr(e) for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": " · ".join(dict.fromkeys(msgs))})
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)
logging.basicConfig(level=logging.INFO)


@app.on_event("startup")
async def seed_domaines():
    """Domaines autorisés (multi-tenant). Un domaine = un domaine viticole."""
    for entree in os.environ.get("ALLOWED_DOMAINS", "").split(","):
        entree = entree.strip()
        if not entree:
            continue
        dom, _, nom = entree.partition("|")
        dom = dom.strip().lower()
        await db.domaines.update_one(
            {"domaine": dom},
            {"$set": {"actif": True, "nom": nom.strip() or dom},
             "$setOnInsert": {"created_at": iso(NOW())}}, upsert=True)
    await db.domaines.create_index("domaine", unique=True)
    for col in [db.parcelles, db.cuves, db.vinifications, db.vendanges,
                db.releves, db.analyses, db.operations, db.embouteillages, db.maturites]:
        await col.create_index("tenant_id")


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
