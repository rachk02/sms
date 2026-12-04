"""Politique de confidentialité : publique, avec le contact de Sira, liée depuis
le pied des pages d'accès et de l'espace client."""

import pytest
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import creer_client, creer_utilisateur

pytestmark = pytest.mark.django_db


def test_la_page_est_publique_et_donne_le_contact(client, settings):
    page = client.get("/confidentialite")
    assert page.status_code == 200
    contenu = page.content.decode()
    assert contenu.count("<h1") == 1
    assert f'href="mailto:{settings.CONTACT_COURRIEL}"' in contenu
    assert f'href="tel:{settings.CONTACT_TELEPHONE}"' in contenu
    assert "\N{EM DASH}" not in contenu and "<em>" not in contenu


def test_le_pied_des_pages_mene_a_la_confidentialite(client):
    assert 'href="/confidentialite"' in client.get("/connexion").content.decode()
    compte = creer_client(raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE)
    membre = creer_utilisateur(
        courriel="awa@exemple.bf",
        mot_de_passe="une-phrase-de-passe-solide",
        nom="Awa",
        client=compte,
        courriel_verifie_le=timezone.now(),
    )
    client.force_login(membre)
    assert 'href="/confidentialite"' in client.get("/").content.decode()


def test_l_oubli_d_adresse_renvoie_au_contact(client, settings):
    page = client.get("/mot-de-passe/oubli").content.decode()
    assert f'href="mailto:{settings.CONTACT_COURRIEL}"' in page
