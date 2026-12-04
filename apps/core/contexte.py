"""Variables offertes à tous les gabarits."""

from django.conf import settings


def site_public(request):
    """Adresse de la page d'accueil du site public, pour le logo des pages d'accès."""
    return {"site_public_url": settings.SITE_PUBLIC_URL}
