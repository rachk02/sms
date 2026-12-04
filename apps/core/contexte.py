"""Variables offertes à tous les gabarits."""

from django.conf import settings


def site_public(request):
    """Adresse de la page d'accueil du site public, pour le logo des pages
    d'accès, et contact public de Sira."""
    return {
        "site_public_url": settings.SITE_PUBLIC_URL,
        "contact_courriel": settings.CONTACT_COURRIEL,
        "contact_telephone": settings.CONTACT_TELEPHONE,
    }
