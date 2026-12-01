"""Réglages de production : aucune valeur du poste de développement par défaut."""

import json
import os
import subprocess
import sys

import pytest

from tests.test_separation_des_roles import ENV_WEB, PREFIXES_DU_POSTE

LIRE = (
    "import django; django.setup(); from django.conf import settings;"
    " print(settings.MAILERS['default']['BACKEND']); print(settings.PORTAIL_URL)"
)


def _demarrer(**variables):
    environnement = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(PREFIXES_DU_POSTE) and k != "PORTAIL_URL"
    }
    environnement |= ENV_WEB | variables
    environnement = {k: v for k, v in environnement.items() if v is not None}
    return subprocess.run(
        [sys.executable, "-c", LIRE], capture_output=True, text=True, env=environnement
    )


def test_la_production_demarre_avec_un_vrai_moteur_et_un_portail_en_https():
    sortie = _demarrer()
    assert sortie.returncode == 0, sortie.stderr
    assert sortie.stdout.split() == [
        "django.core.mail.backends.smtp.EmailBackend",
        "https://sms.exemple.bf",
    ]


@pytest.mark.parametrize(
    "variables",
    [
        # Sans moteur, les courriels partiraient vers la console : les liens
        # d'invitation et de vérification, jetons compris, finiraient au journal.
        {"SMS_MOTEUR_COURRIEL": None},
        {"SMS_MOTEUR_COURRIEL": "django.core.mail.backends.console.EmailBackend"},
        {"SMS_MOTEUR_COURRIEL": "django.core.mail.backends.locmem.EmailBackend"},
        {"SMS_MOTEUR_COURRIEL": "django.core.mail.backends.filebased.EmailBackend"},
        {"SMS_MOTEUR_COURRIEL": "django.core.mail.backends.dummy.EmailBackend"},
        # Sans adresse, les liens des courriels mèneraient au poste de développement.
        {"PORTAIL_URL": None},
        {"PORTAIL_URL": "http://sms.exemple.bf"},
        # Les mentions fictives du poste de développement (.env.example) ne
        # passent jamais sur une facture réelle.
        {"FACTURATION_RCCM": "FICTIF-DEVELOPPEMENT-RCCM"},
        {"FACTURATION_ADRESSE": "FICTIF, adresse de développement"},
    ],
)
def test_la_production_refuse_de_demarrer_sur_une_valeur_de_developpement(variables):
    sortie = _demarrer(**variables)
    assert sortie.returncode != 0
    assert "ImproperlyConfigured" in sortie.stderr


SONDE_REDIRECTION = """
import django; django.setup()
import json
from django.http import HttpResponse
from django.middleware.security import SecurityMiddleware
from django.test import RequestFactory

middleware = SecurityMiddleware(lambda requete: HttpResponse("passe"))
fabrique = RequestFactory(HTTP_HOST="sms.exemple.bf")
chemins = json.loads(%r)
resultats = {}
for chemin in chemins:
    requete = fabrique.post(chemin)
    reponse = middleware(requete)
    resultats[chemin] = [reponse.status_code, reponse.get("Location", "")]
print(json.dumps(resultats))
"""

UUID = "0198f2a4-7c3b-7d10-9a52-3e1f4b6c8d90"


def _statuts(chemins):
    environnement = {k: v for k, v in os.environ.items() if not k.startswith(PREFIXES_DU_POSTE)}
    environnement |= ENV_WEB
    sortie = subprocess.run(
        [sys.executable, "-c", SONDE_REDIRECTION % json.dumps(chemins)],
        capture_output=True,
        text=True,
        env=environnement,
    )
    assert sortie.returncode == 0, sortie.stderr
    return {chemin: statut for chemin, (statut, _) in json.loads(sortie.stdout).items()}


def test_les_deux_appels_internes_en_http_ne_sont_pas_rediriges_en_production():
    chemins = [f"/rappels/jasmin/{UUID}", "/metriques"]
    assert _statuts(chemins) == {chemin: 200 for chemin in chemins}


def test_aucun_autre_chemin_n_est_exempte_de_la_redirection_vers_https():
    chemins = [
        "/",
        "/connexion",
        "/v1/messages",
        "/admin/",
        "/rappels/",
        "/rappels/jasmin/",
        "/rappels/jasmin/pas-un-identifiant",
        f"/rappels/jasmin/{UUID}/suite",
        f"/rappels/jasmin/{UUID}%0A",
        f"/autre/rappels/jasmin/{UUID}",
        "/metriques/suite",
        "/metriques-autre",
        "/x/metriques",
    ]
    assert _statuts(chemins) == {chemin: 301 for chemin in chemins}


def test_la_production_limite_les_webhooks_au_443_et_au_8443():
    environnement = {k: v for k, v in os.environ.items() if not k.startswith(PREFIXES_DU_POSTE)}
    environnement |= ENV_WEB
    sortie = subprocess.run(
        [
            sys.executable,
            "-c",
            "import django, json; django.setup(); from django.conf import settings;"
            " print(json.dumps([list(settings.WEBHOOKS_PORTS_AUTORISES),"
            " settings.WEBHOOKS_ADRESSES_PRIVEES]))",
        ],
        capture_output=True,
        text=True,
        env=environnement,
    )
    assert sortie.returncode == 0, sortie.stderr
    assert json.loads(sortie.stdout) == [[443, 8443], False]


SONDE_CSP = """
import django; django.setup()
import json
from django.conf import settings
from django.http import HttpResponse
from django.middleware.csp import ContentSecurityPolicyMiddleware
from django.test import RequestFactory

middleware = ContentSecurityPolicyMiddleware(lambda requete: HttpResponse("page"))
reponse = middleware(RequestFactory(HTTP_HOST="sms.exemple.bf").get("/"))
print(json.dumps({
    "rapport": reponse.get("Content-Security-Policy-Report-Only"),
    "bloquante": reponse.get("Content-Security-Policy"),
    "middleware": list(settings.MIDDLEWARE),
}))
"""


def test_la_production_pose_une_politique_de_securite_du_contenu_en_rapport_seulement():
    """A8 : en production, le navigateur reçoit la politique visée en mode rapport ;
    aucune politique bloquante tant que le frontend n'est pas refait."""
    environnement = {k: v for k, v in os.environ.items() if not k.startswith(PREFIXES_DU_POSTE)}
    environnement |= ENV_WEB
    sortie = subprocess.run(
        [sys.executable, "-c", SONDE_CSP], capture_output=True, text=True, env=environnement
    )
    assert sortie.returncode == 0, sortie.stderr
    resultat = json.loads(sortie.stdout)
    assert resultat["bloquante"] is None
    directives = dict(
        (morceaux[0], morceaux[1:])
        for morceaux in (directive.split() for directive in resultat["rapport"].split(";"))
    )
    assert directives["default-src"] == ["'self'"]
    assert directives["script-src"] == ["'self'"]
    assert directives["object-src"] == ["'none'"]
    assert directives["frame-ancestors"] == ["'none'"]
    assert directives["form-action"] == ["'self'"]
    assert directives["base-uri"] == ["'self'"]
    middleware = resultat["middleware"]
    assert middleware.index("django.middleware.csp.ContentSecurityPolicyMiddleware") == (
        middleware.index("django.middleware.security.SecurityMiddleware") + 1
    )


def test_hors_production_aucune_politique_de_securite_du_contenu_n_est_posee():
    from django.conf import settings

    assert not settings.SECURE_CSP
    assert not settings.SECURE_CSP_REPORT_ONLY
