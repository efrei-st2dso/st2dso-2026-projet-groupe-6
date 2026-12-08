"""API du coffre de documents de Portelune.

Agent    : crée une demande de dossier -> obtient un lien de dépôt pour le candidat.
Candidat : dépose ses documents par ce lien, sans compte.
Agent    : consulte les documents de SES dossiers, puis décide (retenu / non retenu).
Après la décision, les documents passent sous le préfixe « decides/ », supprimé
automatiquement 30 jours plus tard par la règle de cycle de vie du stockage (Terraform).

Chaque refus de sécurité est journalisé en JSON (stdout) : ces journaux alimentent
la règle d'alerte de production (exigence E6).
"""
import datetime as dt
import hashlib
import hmac
import json
import logging
import re
import secrets
import uuid

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import config
from .stockage import creer_stockage

app = FastAPI(title="Coffre de documents Portelune", docs_url=None, redoc_url=None, openapi_url=None)
stockage = creer_stockage()

journal = logging.getLogger("coffre.securite")
logging.basicConfig(level=logging.INFO, format="%(message)s")

ID_VALIDE = re.compile(r"^[0-9a-f]{32}$")
TYPES_AUTORISES = {  # signature (premiers octets) -> (extension, type MIME)
    b"%PDF-": ("pdf", "application/pdf"),
    b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
    b"\xff\xd8\xff": ("jpg", "image/jpeg"),
}


def evenement(nom: str, request: Request | None = None, **details) -> None:
    """Journal de sécurité, une ligne JSON par événement (lu par Azure Monitor)."""
    ligne = {"evenement": nom, "date": maintenant().isoformat(), **details}
    if request is not None:
        ligne["chemin"] = request.url.path
        ligne["ip"] = request.headers.get("x-forwarded-for", request.client.host if request.client else "")
    journal.warning(json.dumps(ligne, ensure_ascii=False))


def maintenant() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def empreinte(valeur: str) -> str:
    return hashlib.sha256(valeur.encode()).hexdigest()


@app.middleware("http")
async def entetes_securite(request: Request, call_next):
    reponse = await call_next(request)
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Cache-Control"] = "no-store"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    reponse.headers["Strict-Transport-Security"] = "max-age=31536000"
    return reponse


# --- Authentification des agents -------------------------------------------------------


def agent_connecte(request: Request, authorization: str = Header(default="")) -> str:
    """Retourne l'identifiant de l'agent, ou 401. Le jeton n'est comparé que par empreinte."""
    jeton = authorization.removeprefix("Bearer ").strip()
    if jeton:
        recu = empreinte(jeton)
        for agent, attendu in config.AGENTS.items():
            if hmac.compare_digest(recu, attendu):
                return agent
    evenement("authentification_refusee", request)
    raise HTTPException(status_code=401, detail="Authentification requise")


# --- Accès aux dossiers ----------------------------------------------------------------


def lire_dossier(id_dossier: str) -> tuple[str, dict] | None:
    """Retourne (préfixe, dossier) ou None. Préfixe : actifs/<id> ou decides/<id>."""
    if not ID_VALIDE.fullmatch(id_dossier):
        return None
    for etat in ("actifs", "decides"):
        prefixe = f"{etat}/{id_dossier}"
        brut = stockage.lire(f"{prefixe}/dossier.json")
        if brut is not None:
            return prefixe, json.loads(brut)
    return None


def dossier_de_l_agent(request: Request, id_dossier: str, agent: str) -> tuple[str, dict]:
    """Seul l'agent en charge accède au dossier (menace M1). Sinon : 404, sans dire s'il existe."""
    trouve = lire_dossier(id_dossier)
    if trouve is None or trouve[1]["agent"] != agent:
        evenement("acces_dossier_refuse", request, agent=agent, dossier=id_dossier[:32])
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    return trouve


# --- Routes ----------------------------------------------------------------------------


@app.get("/health")
def health():
    return {"status": "ok"}


class NouvelleDemande(BaseModel):
    candidat: str = Field(min_length=1, max_length=120)


@app.post("/dossiers", status_code=201)
def creer_dossier(demande: NouvelleDemande, request: Request, agent: str = Depends(agent_connecte)):
    id_dossier = uuid.uuid4().hex
    jeton = secrets.token_urlsafe(32)  # 256 bits d'aléa (menace M2)
    expire = maintenant() + dt.timedelta(days=config.VALIDITE_LIEN_JOURS)
    dossier = {
        "id": id_dossier,
        "agent": agent,
        "candidat": demande.candidat,
        "cree_le": maintenant().isoformat(),
        "lien_expire_le": expire.isoformat(),
        "jeton_sha256": empreinte(jeton),  # le jeton lui-même n'est jamais stocké
        "decision": None,
        "decide_le": None,
    }
    stockage.ecrire(f"actifs/{id_dossier}/dossier.json", json.dumps(dossier).encode(), "application/json")
    stockage.ecrire(f"jetons/{empreinte(jeton)}", id_dossier.encode(), "text/plain")
    return {
        "id": id_dossier,
        "candidat": demande.candidat,
        "lien_depot": f"{config.URL_PUBLIQUE or str(request.base_url).rstrip('/')}/depot/{jeton}",
        "lien_expire_le": expire.isoformat(),
    }


@app.get("/dossiers")
def mes_dossiers(agent: str = Depends(agent_connecte)):
    resultat = []
    for nom in stockage.lister("actifs/") + stockage.lister("decides/"):
        if nom.endswith("/dossier.json"):
            dossier = json.loads(stockage.lire(nom))
            if dossier["agent"] == agent:
                resultat.append({k: dossier[k] for k in ("id", "candidat", "cree_le", "decision", "decide_le")})
    return resultat


@app.post("/depot/{jeton}", status_code=201)
async def deposer(jeton: str, request: Request, fichier: UploadFile = File(...)):
    """Dépôt par le candidat, sans compte : le jeton du lien est la seule autorisation."""
    brut = stockage.lire(f"jetons/{empreinte(jeton)}") if len(jeton) <= 128 else None
    trouve = lire_dossier(brut.decode()) if brut else None
    if trouve is None or trouve[0].startswith("decides/"):
        evenement("lien_depot_invalide", request)
        raise HTTPException(status_code=404, detail="Lien de dépôt invalide")
    prefixe, dossier = trouve
    if maintenant() > dt.datetime.fromisoformat(dossier["lien_expire_le"]):
        evenement("lien_depot_expire", request, dossier=dossier["id"])
        raise HTTPException(status_code=410, detail="Lien de dépôt expiré")
    if len(stockage.lister(f"{prefixe}/documents/")) >= config.DOCUMENTS_MAX:
        raise HTTPException(status_code=409, detail="Nombre maximal de documents atteint")

    contenu = await fichier.read(config.TAILLE_MAX + 1)
    if len(contenu) > config.TAILLE_MAX:
        evenement("depot_refuse", request, dossier=dossier["id"], raison="taille")
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (10 Mo maximum)")
    type_trouve = next((t for sig, t in TYPES_AUTORISES.items() if contenu.startswith(sig)), None)
    if type_trouve is None:  # on lit le contenu, on ne croit ni le nom ni le Content-Type envoyés
        evenement("depot_refuse", request, dossier=dossier["id"], raison="type")
        raise HTTPException(status_code=415, detail="Types acceptés : PDF, PNG, JPEG")

    extension, type_mime = type_trouve
    nom = f"{uuid.uuid4().hex}.{extension}"
    stockage.ecrire(f"{prefixe}/documents/{nom}", contenu, type_mime)
    return {"document": nom}


@app.get("/dossiers/{id_dossier}/documents")
def lister_documents(id_dossier: str, request: Request, agent: str = Depends(agent_connecte)):
    prefixe, _ = dossier_de_l_agent(request, id_dossier, agent)
    return [nom.rsplit("/", 1)[1] for nom in stockage.lister(f"{prefixe}/documents/")]


@app.get("/dossiers/{id_dossier}/documents/{nom}")
def telecharger(id_dossier: str, nom: str, request: Request, agent: str = Depends(agent_connecte)):
    prefixe, _ = dossier_de_l_agent(request, id_dossier, agent)
    if not re.fullmatch(r"[0-9a-f]{32}\.(pdf|png|jpg)", nom):
        raise HTTPException(status_code=404, detail="Document introuvable")
    contenu = stockage.lire(f"{prefixe}/documents/{nom}")
    if contenu is None:
        raise HTTPException(status_code=404, detail="Document introuvable")
    type_mime = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}[nom.rsplit(".", 1)[1]]
    return Response(contenu, media_type=type_mime, headers={"Content-Disposition": f'attachment; filename="{nom}"'})


class Decision(BaseModel):
    decision: str = Field(pattern="^(retenu|non_retenu)$")


@app.post("/dossiers/{id_dossier}/decision")
def decider(id_dossier: str, decision: Decision, request: Request, agent: str = Depends(agent_connecte)):
    prefixe, dossier = dossier_de_l_agent(request, id_dossier, agent)
    if dossier["decision"] is not None:
        raise HTTPException(status_code=409, detail="Décision déjà rendue")
    dossier["decision"] = decision.decision
    dossier["decide_le"] = maintenant().isoformat()

    # Le lien de dépôt ne sert plus : on le révoque.
    stockage.supprimer(f"jetons/{dossier['jeton_sha256']}")
    # Tout le dossier passe sous « decides/ » : la règle de cycle de vie du stockage
    # supprime ce préfixe 30 jours après (date de dernière modification = date de décision).
    nouveau = f"decides/{id_dossier}"
    for nom in stockage.lister(f"{prefixe}/documents/"):
        stockage.ecrire(f"{nouveau}/documents/{nom.rsplit('/', 1)[1]}", stockage.lire(nom))
        stockage.supprimer(nom)
    stockage.ecrire(f"{nouveau}/dossier.json", json.dumps(dossier).encode(), "application/json")
    stockage.supprimer(f"{prefixe}/dossier.json")
    return {"id": id_dossier, "decision": dossier["decision"], "suppression_prevue": "30 jours après la décision"}
