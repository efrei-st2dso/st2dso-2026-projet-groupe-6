"""Tests fonctionnels et de sécurité du coffre. Ils bloquent le pipeline s'ils échouent."""
import datetime as dt
import json

from conftest import JETON_ALICE, JETON_BRUNO, entete

PDF = b"%PDF-1.7\n% document de test, aucune donnee reelle\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def creer(client, jeton=JETON_ALICE, candidat="Candidat de test"):
    r = client.post("/dossiers", json={"candidat": candidat}, headers=entete(jeton))
    assert r.status_code == 201
    corps = r.json()
    return corps["id"], corps["lien_depot"].rsplit("/depot/", 1)[1]


def deposer(client, jeton_lien, contenu=PDF, nom="piece.pdf"):
    return client.post(f"/depot/{jeton_lien}", files={"fichier": (nom, contenu, "application/pdf")})


# --- Parcours nominal ---

def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_parcours_complet(client):
    id_dossier, lien = creer(client)
    assert deposer(client, lien).status_code == 201
    assert deposer(client, lien, PNG, "photo.png").status_code == 201
    docs = client.get(f"/dossiers/{id_dossier}/documents", headers=entete(JETON_ALICE)).json()
    assert len(docs) == 2
    r = client.get(f"/dossiers/{id_dossier}/documents/{docs[0]}", headers=entete(JETON_ALICE))
    assert r.status_code == 200 and r.headers["content-disposition"].startswith("attachment")
    r = client.post(f"/dossiers/{id_dossier}/decision", json={"decision": "retenu"}, headers=entete(JETON_ALICE))
    assert r.status_code == 200
    # Après décision : documents toujours lisibles par l'agent (30 jours), sous decides/
    assert len(client.get(f"/dossiers/{id_dossier}/documents", headers=entete(JETON_ALICE)).json()) == 2


# --- M1 : seul l'agent en charge lit les documents ---

def test_un_agent_ne_lit_pas_le_dossier_d_un_autre(client):
    id_dossier, lien = creer(client, JETON_ALICE)
    deposer(client, lien)
    nom = client.get(f"/dossiers/{id_dossier}/documents", headers=entete(JETON_ALICE)).json()[0]
    for url in (f"/dossiers/{id_dossier}/documents", f"/dossiers/{id_dossier}/documents/{nom}"):
        assert client.get(url, headers=entete(JETON_BRUNO)).status_code == 404
    r = client.post(f"/dossiers/{id_dossier}/decision", json={"decision": "retenu"}, headers=entete(JETON_BRUNO))
    assert r.status_code == 404


def test_un_agent_ne_voit_que_ses_dossiers(client):
    creer(client, JETON_ALICE, "Dossier d'Alice")
    creer(client, JETON_BRUNO, "Dossier de Bruno")
    noms = [d["candidat"] for d in client.get("/dossiers", headers=entete(JETON_BRUNO)).json()]
    assert noms == ["Dossier de Bruno"]


def test_sans_jeton_ou_mauvais_jeton_refuse(client):
    id_dossier, _ = creer(client)
    assert client.get("/dossiers").status_code == 401
    assert client.get(f"/dossiers/{id_dossier}/documents", headers=entete("faux")).status_code == 401


# --- M2 : le lien de dépôt ---

def test_lien_inconnu_refuse(client):
    assert deposer(client, "lien-invente").status_code == 404


def test_le_jeton_du_lien_n_est_jamais_stocke(client, tmp_path):
    _, lien = creer(client)
    for fichier in tmp_path.rglob("*"):
        if fichier.is_file():
            assert lien.encode() not in fichier.read_bytes()


def test_lien_expire_refuse(client, monkeypatch):
    from coffre import api

    _, lien = creer(client)
    plus_tard = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=15)
    monkeypatch.setattr(api, "maintenant", lambda: plus_tard)
    assert deposer(client, lien).status_code == 410


def test_lien_revoque_apres_decision(client):
    id_dossier, lien = creer(client)
    client.post(f"/dossiers/{id_dossier}/decision", json={"decision": "non_retenu"}, headers=entete(JETON_ALICE))
    assert deposer(client, lien).status_code == 404


# --- M3 : fichiers déposés ---

def test_type_refuse_meme_avec_une_extension_pdf(client):
    _, lien = creer(client)
    assert deposer(client, lien, b"<html><script>alert(1)</script>", "piege.pdf").status_code == 415


def test_fichier_trop_gros_refuse(client, monkeypatch):
    from coffre import config

    monkeypatch.setattr(config, "TAILLE_MAX", 100)
    _, lien = creer(client)
    assert deposer(client, lien, PDF + b"x" * 200).status_code == 413


# --- M4 : suppression à 30 jours ---

def test_apres_decision_tout_passe_sous_decides(client, tmp_path):
    id_dossier, lien = creer(client)
    deposer(client, lien)
    client.post(f"/dossiers/{id_dossier}/decision", json={"decision": "retenu"}, headers=entete(JETON_ALICE))
    fichiers = [str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_file()]
    assert fichiers and all(f.startswith(f"decides/{id_dossier}/") for f in fichiers)
