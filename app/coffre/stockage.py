"""Stockage des dossiers : disque local (tests) ou Azure Blob (production).

En production, l'accès se fait par l'identité managée de l'application : aucune clé
de compte de stockage n'existe dans la configuration (exigence E2).
"""
import os
import pathlib

from . import config


class StockageLocal:
    def __init__(self, racine: str):
        self.racine = pathlib.Path(racine)

    def _chemin(self, nom: str) -> pathlib.Path:
        chemin = (self.racine / nom).resolve()
        if self.racine.resolve() not in chemin.parents:
            raise ValueError("chemin hors du stockage")
        return chemin

    def ecrire(self, nom: str, donnees: bytes, type_contenu: str = "application/octet-stream") -> None:
        chemin = self._chemin(nom)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(donnees)

    def lire(self, nom: str) -> bytes | None:
        chemin = self._chemin(nom)
        return chemin.read_bytes() if chemin.is_file() else None

    def lister(self, prefixe: str) -> list[str]:
        base = self.racine.resolve()
        if not base.exists():
            return []
        return sorted(
            str(p.relative_to(base)).replace(os.sep, "/")
            for p in base.rglob("*")
            if p.is_file() and str(p.relative_to(base)).replace(os.sep, "/").startswith(prefixe)
        )

    def supprimer(self, nom: str) -> None:
        chemin = self._chemin(nom)
        if chemin.is_file():
            chemin.unlink()


class StockageAzure:
    def __init__(self, url_compte: str, conteneur: str):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        service = BlobServiceClient(url_compte, credential=DefaultAzureCredential())
        self.conteneur = service.get_container_client(conteneur)

    def ecrire(self, nom: str, donnees: bytes, type_contenu: str = "application/octet-stream") -> None:
        from azure.storage.blob import ContentSettings

        self.conteneur.upload_blob(
            nom, donnees, overwrite=True, content_settings=ContentSettings(content_type=type_contenu)
        )

    def lire(self, nom: str) -> bytes | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self.conteneur.download_blob(nom).readall()
        except ResourceNotFoundError:
            return None

    def lister(self, prefixe: str) -> list[str]:
        return sorted(b.name for b in self.conteneur.list_blobs(name_starts_with=prefixe))

    def supprimer(self, nom: str) -> None:
        self.conteneur.delete_blob(nom, delete_snapshots="include")


def creer_stockage():
    if config.STOCKAGE == "azure":
        return StockageAzure(config.STORAGE_ACCOUNT_URL, config.CONTENEUR)
    return StockageLocal(config.DOSSIER_LOCAL)
