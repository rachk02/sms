"""Conditions générales : publiques, avec le contact de Sira, liées depuis le
pied des pages d'accès et de l'espace client, et cohérentes avec les règles du
registre (crédits sans expiration, remboursement de la seule part payée)."""

import pytest
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import creer_client, creer_utilisateur

pytestmark = pytest.mark.django_db


def test_la_page_est_publique_et_donne_le_contact(client, settings):
    page = client.get("/conditions")
    assert page.status_code == 200
    contenu = page.content.decode()
    assert contenu.count("<h1") == 1
    assert f'href="mailto:{settings.CONTACT_COURRIEL}"' in contenu
    assert f'href="tel:{settings.CONTACT_TELEPHONE}"' in contenu
    assert 'href="/confidentialite"' in contenu
    assert "Les crédits n'expirent pas." in contenu.replace("&#x27;", "'")
    assert "\N{EM DASH}" not in contenu and "<em>" not in contenu


def test_le_pied_des_pages_mene_aux_conditions(client):
    assert 'href="/conditions"' in client.get("/connexion").content.decode()
    compte = creer_client(raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE)
    membre = creer_utilisateur(
        courriel="awa@exemple.bf",
        mot_de_passe="une-phrase-de-passe-solide",
        nom="Awa",
        client=compte,
        courriel_verifie_le=timezone.now(),
    )
    client.force_login(membre)
    assert 'href="/conditions"' in client.get("/").content.decode()
