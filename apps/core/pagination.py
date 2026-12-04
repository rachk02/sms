"""Taille de page choisie dans une liste : 10, 20, 50, 100 ou tous.

« Tous » n'ouvre jamais une lecture sans borne : il vaut le plafond
d'affichage, 10 000 lignes ; au-delà, l'export prend le relais (décision de
l'utilisateur du 4 décembre 2026). La pagination reste par curseur, jamais par
OFFSET : la taille ne change que le nombre de lignes lues après le curseur.
"""

import base64
import binascii
import uuid
from dataclasses import dataclass
from datetime import datetime

TAILLES = (10, 20, 50, 100)
TOUS = "tous"
PLAFOND = 10_000
CHOIX = (*((str(taille), str(taille)) for taille in TAILLES), (TOUS, "Tous"))


@dataclass(frozen=True)
class Taille:
    code: str
    lignes: int

    @property
    def tous(self) -> bool:
        return self.code == TOUS


def taille_page(valeur: str | None, defaut: int) -> Taille:
    """La taille demandée, ou celle par défaut si la valeur n'est pas proposée."""
    if valeur == TOUS:
        return Taille(TOUS, PLAFOND)
    if valeur in {str(taille) for taille in TAILLES}:
        return Taille(valeur, int(valeur))
    return Taille(str(defaut), defaut)


class CurseurInvalide(ValueError):
    pass


def coder(instant: datetime, identifiant) -> str:
    """Le curseur d'une ligne : son instant et son identifiant, lisibles dans une adresse."""
    brut = f"{instant.isoformat()}|{identifiant}".encode()
    return base64.urlsafe_b64encode(brut).decode().rstrip("=")


def decoder(curseur: str) -> tuple[datetime, uuid.UUID]:
    try:
        brut = base64.urlsafe_b64decode(curseur + "=" * (-len(curseur) % 4)).decode()
        instant, identifiant = brut.split("|")
        return datetime.fromisoformat(instant), uuid.UUID(identifiant)
    except binascii.Error, UnicodeDecodeError, ValueError:
        raise CurseurInvalide("Curseur de pagination invalide.") from None
