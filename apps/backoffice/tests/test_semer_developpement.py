"""Jeu de démonstration du poste de développement (`semer_developpement`)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction

from apps.backoffice.management.commands import semer_developpement as jeu
from apps.campagnes.services import accepter_unitaires
from apps.comptes.models import Client, Utilisateur
from apps.core.cloisonnement import poser_client
from apps.core.etats import Etat
from apps.credits import services as credits
from apps.journal.models import Message
from apps.telecom import prefixes
from apps.telecom.models import Connecteur, Prefixe
from workers.envoi import WorkerEnvoi

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker", "backoffice"])


def _semer(*options) -> str:
    sortie = StringIO()
    call_command("semer_developpement", *options, stdout=sortie)
    return sortie.getvalue()


def _table() -> set[tuple[str, str]]:
    return set(
        Prefixe.objects.using("backoffice").filter(pays="BF").values_list("prefixe", "operateur")
    )


def _compte() -> Client:
    return Client.objects.using("worker").get(raison_sociale=jeu.RAISON_SOCIALE)


@pytest.mark.parametrize("module", ["config.settings.prod", "config.settings.recette"])
def test_refuse_hors_du_poste_de_developpement(settings, module):
    settings.SETTINGS_MODULE = module
    with pytest.raises(CommandError, match="poste de développement"):
        _semer()
    assert not _table()
    assert not Connecteur.objects.using("worker").exists()
    assert not Client.objects.using("worker").filter(raison_sociale=jeu.RAISON_SOCIALE).exists()


def test_les_prefixes_sont_marques_fictifs():
    assert jeu.CONTENU_PREFIXES.startswith(
        "# FICTIF, poste de développement, ne correspond pas au plan de numérotation\n"
    )
    assert set(jeu.PREFIXES_FICTIFS.values()) == {"ORANGE", "MOOV", "TELECEL"}


def test_deux_passages_posent_les_memes_lignes_sans_changer_le_mot_de_passe():
    premiere = _semer()
    assert "affiché cette fois seulement" in premiere
    admin = Utilisateur.objects.get(courriel=jeu.COURRIEL_ADMIN)
    empreinte = admin.password
    etat = (
        _table(),
        set(
            Connecteur.objects.using("worker").values_list("nom", "operateur", "type", "debit_max")
        ),
        _compte().id,
    )

    seconde = _semer()

    assert "mot de passe inchangé" in seconde and "affiché" not in seconde
    assert Utilisateur.objects.get(courriel=jeu.COURRIEL_ADMIN).password == empreinte
    assert etat == (
        _table(),
        set(
            Connecteur.objects.using("worker").values_list("nom", "operateur", "type", "debit_max")
        ),
        _compte().id,
    )
    assert _table() == {(p, str(op)) for p, op in jeu.PREFIXES_FICTIFS.items()}
    assert Connecteur.objects.using("worker").count() == len(jeu.CONNECTEURS)
    compte = _compte()
    assert compte.palier == Client.Palier.VERIFIE
    assert admin.client_id == compte.id and admin.role == Utilisateur.Role.ADMIN
    assert admin.courriel_verifie_le is not None
    with transaction.atomic():
        poser_client(compte.id)
        # Crédité une fois, pas à chaque passage.
        assert credits.solde(compte.id).acquis == jeu.APPROVISIONNEMENT


def test_une_table_qui_n_est_pas_le_jeu_fictif_n_est_pas_ecrasee():
    prefixes.charger("prefixe,operateur\n70,ORANGE\n", pays="BF")
    with pytest.raises(CommandError, match="--remplacer"):
        _semer()
    assert _table() == {("70", "ORANGE")}
    assert not Connecteur.objects.using("worker").exists()

    _semer("--remplacer")

    assert _table() == {(p, str(op)) for p, op in jeu.PREFIXES_FICTIFS.items()}


def test_le_compte_de_demonstration_envoie_sur_chaque_reseau_fictif(espaces):
    _semer()
    compte = _compte()
    numeros = {
        f"{prefixe}{'1' * (8 - len(prefixe))}": op for prefixe, op in jeu.PREFIXES_FICTIFS.items()
    }
    with transaction.atomic():
        poser_client(compte.id)
        sorts = accepter_unitaires(
            compte, [{"numero": numero, "texte": "Démonstration"} for numero in numeros]
        )
    assert all(sort.accepte for sort in sorts), [(s.code, s.motif) for s in sorts]

    espaces("worker")
    liaisons = dict(Connecteur.objects.values_list("operateur", "nom"))
    for sort, operateur in zip(sorts, numeros.values(), strict=True):
        message = Message.objects.get(id=sort.message.id)
        assert message.operateur == operateur
        WorkerEnvoi(files=[])._soumettre(
            {"message_id": str(message.id), "date_reception": message.date_reception.isoformat()}
        )
        message.refresh_from_db()
        assert message.etat == Etat.SOUMIS, (operateur, message.etat, message.motif_echec)
        assert message.connecteur.nom == liaisons[operateur]
