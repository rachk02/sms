"""Fichier des annonces du site public (décisions du 2 décembre 2026).

La table des annonces est réservée au back-office et aux workers. Chaque minute,
l'ordonnanceur construit la liste des annonces en cours et la dépose, sous le
nom `annonces.json`, dans le même dépôt public que la page d'état
(`page_etat.depot()`). Le bandeau du site public ne lit que ce fichier : il fait
défiler les annonces dans l'ordre reçu. Une annonce programmée paraît, et une
annonce échue disparaît, à la publication qui suit son début ou sa fin.
"""

import json

from django.db.models import Q
from django.utils import timezone

from . import page_etat
from .models import Annonce

NOM = "annonces.json"


def en_cours(maintenant=None):
    maintenant = maintenant or timezone.now()
    return Annonce.objects.filter(
        Q(fin_le__isnull=True) | Q(fin_le__gt=maintenant), debut_le__lte=maintenant
    ).order_by("ordre", "debut_le", "id")


def construire(maintenant=None) -> dict:
    """Les annonces en cours, dans l'ordre de défilement : texte, libellé et
    adresse du lien, rien d'autre."""
    maintenant = maintenant or timezone.now()
    return {
        "version": 1,
        "genere_le": maintenant.isoformat(timespec="seconds"),
        "annonces": [
            {"texte": a.texte, "libelle_lien": a.libelle_lien, "lien": a.lien}
            for a in en_cours(maintenant)
        ],
    }


def publier(maintenant=None, cible: page_etat.Depot | None = None) -> dict:
    """Construit la liste et la dépose. Appelée chaque minute par
    l'ordonnanceur, après la page d'état."""
    cible = cible or page_etat.depot()
    contenu = construire(maintenant)
    cible.deposer(
        NOM,
        json.dumps(contenu, ensure_ascii=False).encode("utf-8"),
        "application/json; charset=utf-8",
    )
    return contenu
