"""Palier et plafonds d'un client (décision C1) : services motivés et audités.

Les droits (finance pour le palier, exploitation pour les plafonds) se
contrôlent à l'écran : voir apps/backoffice/tests/test_roles.py.
"""

import pytest

from apps.comptes.models import Client
from apps.comptes.services import (
    PLAFOND_MAXIMUM,
    changer_palier,
    creer_client,
    creer_utilisateur,
    regler_plafonds,
)
from apps.core.audit import Audit

pytestmark = pytest.mark.django_db


@pytest.fixture
def agent():
    return creer_utilisateur(courriel="agent@el-immeka.test", mot_de_passe="x-1234-abcd", nom="A")


@pytest.fixture
def compte(en_tant_que_worker):
    # Le journal d'audit ne se lit pas sous le rôle applicatif : sous celui des workers.
    return creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )


def _limites(client):
    return Client.objects.values_list("palier", "plafond_horaire", "plafond_journalier").get(
        id=client.id
    )


def test_le_palier_passe_de_verifie_a_contractuel_avec_motif_et_trace(compte, agent):
    avant = _limites(compte)
    changer_palier(
        compte,
        Client.Palier.CONTRACTUEL,
        auteur=agent,
        motif=" Contrat signé ",
        adresse_ip="10.0.0.1",
    )
    # Les plafonds ne suivent pas le palier : ils relèvent de l'exploitation.
    assert _limites(compte) == (Client.Palier.CONTRACTUEL, avant[1], avant[2])
    trace = Audit.objects.get(action="comptes.palier")
    assert (trace.valeur_avant, trace.valeur_apres, trace.motif, trace.auteur_id) == (
        {"palier": "VERIFIE"},
        {"palier": "CONTRACTUEL"},
        "Contrat signé",
        agent.id,
    )
    assert (trace.client_id, trace.adresse_ip) == (compte.id, "10.0.0.1")
    changer_palier(compte, Client.Palier.VERIFIE, auteur=agent, motif="Fin du contrat")
    assert _limites(compte)[0] == Client.Palier.VERIFIE


@pytest.mark.parametrize(
    ("palier", "motif", "message"),
    [
        ("CONTRACTUEL", " ", "motif"),
        ("CONTRACTUEL", "", "motif"),
        ("DECOUVERTE", "Rétrograder", "entre Vérifié et Contractuel"),
        ("AU_HASARD", "x", "entre Vérifié et Contractuel"),
    ],
)
def test_un_changement_de_palier_refuse_ne_change_rien(compte, agent, palier, motif, message):
    avant = _limites(compte)
    with pytest.raises(ValueError, match=message):
        changer_palier(compte, palier, auteur=agent, motif=motif)
    assert _limites(compte) == avant
    assert not Audit.objects.filter(action="comptes.palier").exists()


def test_un_compte_decouverte_ne_change_de_palier_que_par_son_dossier(en_tant_que_worker, agent):
    compte = creer_client(raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE)
    with pytest.raises(ValueError, match="approbation de son dossier"):
        changer_palier(compte, Client.Palier.VERIFIE, auteur=agent, motif="Sans revue")
    assert _limites(compte)[0] == Client.Palier.DECOUVERTE
    assert not Audit.objects.filter(action="comptes.palier").exists()


def test_un_palier_inchange_n_ecrit_rien(compte, agent):
    changer_palier(compte, Client.Palier.VERIFIE, auteur=agent, motif="Rien")
    assert not Audit.objects.filter(action="comptes.palier").exists()


def test_les_plafonds_se_reglent_avec_motif_et_trace(compte, agent):
    avant = _limites(compte)
    regler_plafonds(compte, horaire=7, journalier=70, auteur=agent, motif="Pic de fin d'année")
    assert _limites(compte) == (Client.Palier.VERIFIE, 7, 70)
    trace = Audit.objects.get(action="comptes.plafonds")
    assert trace.valeur_avant == {"plafond_horaire": avant[1], "plafond_journalier": avant[2]}
    assert trace.valeur_apres == {"plafond_horaire": 7, "plafond_journalier": 70}
    assert (trace.motif, trace.auteur_id) == ("Pic de fin d'année", agent.id)
    # Horaire égal au journalier : admis.
    regler_plafonds(compte, horaire=70, journalier=70, auteur=agent, motif="Lissage retiré")
    assert _limites(compte)[1:] == (70, 70)


@pytest.mark.parametrize(
    ("horaire", "journalier", "motif"),
    [
        (0, 10, "x"),
        (-1, 10, "x"),
        (11, 10, "x"),
        (1, PLAFOND_MAXIMUM + 1, "x"),
        (True, 10, "x"),
        ("5", 10, "x"),
        (5.0, 10, "x"),
        (5, 10, " "),
    ],
)
def test_des_plafonds_refuses_ne_changent_rien(compte, agent, horaire, journalier, motif):
    avant = _limites(compte)
    with pytest.raises(ValueError):
        regler_plafonds(compte, horaire=horaire, journalier=journalier, auteur=agent, motif=motif)
    assert _limites(compte) == avant
    assert not Audit.objects.filter(action="comptes.plafonds").exists()


def test_des_plafonds_inchanges_n_ecrivent_rien(compte, agent):
    regler_plafonds(
        compte,
        horaire=compte.plafond_horaire,
        journalier=compte.plafond_journalier,
        auteur=agent,
        motif="Rien",
    )
    assert not Audit.objects.filter(action="comptes.plafonds").exists()
