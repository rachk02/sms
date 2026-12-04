"""Solde disponible dans l'en-tête de l'espace client, comme sur la maquette.

Lu dans le cache du compte, une seule fois par page, et seulement pour un rôle
qui a le droit de consulter les crédits.
"""

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.comptes.models import Client, Utilisateur
from apps.comptes.services import creer_client, creer_utilisateur
from apps.core.cloisonnement import poser_client
from apps.credits import services

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def admin():
    compte = creer_client(raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE)
    return creer_utilisateur(
        courriel="awa@exemple.bf",
        mot_de_passe="une-phrase-de-passe-solide",
        nom="Awa",
        client=compte,
        role=Utilisateur.Role.ADMIN,
        courriel_verifie_le=timezone.now(),
    )


def test_l_entete_montre_le_solde_disponible(client, admin):
    with transaction.atomic():
        poser_client(admin.client_id)
        services.acheter(admin.client_id, 41760, reference="essai:entete")
    client.force_login(admin)
    page = client.get("/paiements/factures").content.decode()
    assert "<span>41\xa0760 FCFA</span>" in page
    assert 'aria-label="Crédits disponibles : 41\xa0760 FCFA, recharger"' in page


def test_un_solde_nul_s_affiche_aussi(client, admin):
    client.force_login(admin)
    assert "<span>0 FCFA</span>" in client.get("/paiements/factures").content.decode()


def test_le_solde_n_est_lu_qu_une_fois_par_page(client, admin):
    client.force_login(admin)
    with CaptureQueriesContext(connection) as requetes:
        client.get("/paiements/factures")
    lectures = [r for r in requetes.captured_queries if "credits_compte" in r["sql"]]
    assert len(lectures) == 1
