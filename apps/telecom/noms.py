"""Nom d'un réseau tel qu'il s'écrit à l'écran : Orange, Moov, Telecel.

Le code reste en capitales en base et dans les échanges ; seuls les textes lus
par le client prennent le nom propre (décision de l'utilisateur du 4 décembre 2026).
"""

from .models import Operateur


def nom_reseau(code: str) -> str:
    try:
        return Operateur(code).label
    except ValueError:
        return code
