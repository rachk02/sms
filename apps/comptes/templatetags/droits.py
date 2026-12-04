"""Droits lisibles dans un gabarit, pour masquer ce qu'un membre ne peut pas ouvrir.

Masquer un lien ne protège rien : la vue visée refuse d'elle-même (voir
`apps.comptes.permissions`). Le filtre évite seulement de montrer un onglet
qui mènerait à un refus.
"""

from django import template

from apps.comptes.permissions import autorise

register = template.Library()


@register.filter
def peut(utilisateur, permission: str) -> bool:
    return autorise(utilisateur, permission)
