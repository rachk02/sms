"""Réglages de production. Ce fichier ne lit que des variables d'environnement."""

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

from .base import *

# Jamais de paiement simulé en production, quoi que dise l'environnement.
PAIEMENTS_SIMULATEUR = False
# Jamais de webhook vers une adresse interne en production (T-111).
WEBHOOKS_ADRESSES_PRIVEES = False
# Un point de réception ne vise que le 443 ou le 8443 (A5), jamais un port libre.
WEBHOOKS_PORTS_AUTORISES = (443, 8443)

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
# Deux appels internes arrivent en http sur le réseau interne et ne suivent pas
# les redirections : le rappel de Jasmin (un accusé redirigé serait perdu) et le
# relevé des métriques. Chacun s'authentifie par un jeton (403 ou 401 sans lui).
# Django cherche ces motifs dans le chemin sans son premier slash, avec search :
# les motifs sont ancrés, pour qu'aucun autre chemin ne passe en clair.
SECURE_REDIRECT_EXEMPT = [
    r"^rappels/jasmin/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z",
    r"^metriques\Z",
]
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Politique de sécurité du contenu, en mode rapport seulement (A8) : le
# navigateur signale ce qu'elle bloquerait, sans rien bloquer. C'est la
# politique visée, stricte ; elle devient bloquante à la refonte du frontend,
# une fois levés les écarts listés dans docs/a-confirmer.md (gestionnaire
# onchange, attributs style, Alpine hors version CSP, redirection vers le
# fournisseur de paiement). Toutes les ressources sont servies par le site.
SECURE_CSP_REPORT_ONLY = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

# Courriels et liens : aucune valeur du poste de développement par défaut. Sans
# moteur d'envoi, les courriels partiraient vers la console, donc au journal,
# avec les liens d'invitation et de vérification et leurs jetons ; sans adresse
# du portail, ces liens mèneraient au poste de développement. Le service refuse
# de démarrer plutôt que de servir ainsi.
MOTEURS_DE_DEVELOPPEMENT = {
    "django.core.mail.backends.console.EmailBackend",
    "django.core.mail.backends.locmem.EmailBackend",
    "django.core.mail.backends.filebased.EmailBackend",
    "django.core.mail.backends.dummy.EmailBackend",
}
MAILERS = {"default": {"BACKEND": env("SMS_MOTEUR_COURRIEL")}}
if MAILERS["default"]["BACKEND"] in MOTEURS_DE_DEVELOPPEMENT:
    raise ImproperlyConfigured(
        "SMS_MOTEUR_COURRIEL désigne un moteur de développement : interdit en production."
    )
PORTAIL_URL = env("PORTAIL_URL").rstrip("/")
if not PORTAIL_URL.startswith("https://"):
    raise ImproperlyConfigured("PORTAIL_URL doit être une adresse en https en production.")

# Les mentions de facturation du poste de développement sont marquées FICTIF
# (.env.example) : elles ne passent jamais sur une facture réelle. Vides, aucune
# facture n'est émise, ce qui reste permis.
if any("FICTIF" in valeur.upper() for valeur in FACTURATION_EMETTEUR.values()):
    raise ImproperlyConfigured(
        "Une mention FACTURATION_* est une valeur fictive de développement :"
        " interdite en production."
    )
