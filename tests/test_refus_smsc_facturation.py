"""Un refus du SMSC au niveau 1, de bout en bout jusqu'aux crédits.

Client réglé à la livraison, envoi hors campagne soumis par le worker d'envoi
(connecteur simulé), rappel de Jasmin lu par son adaptateur, accusé appliqué,
puis passage de l'ordonnanceur. Un refus final ne coûte rien ; un refus que
Jasmin resoumet laisse le message en attente de son sort, réservation gardée.
En règlement à la soumission, rien ne change : le message consomme à sa
soumission, quel que soit l'accusé.
"""

import pytest
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import changer_mode_reglement, creer_client, creer_utilisateur
from apps.core.etats import Etat
from apps.credits import services as credits
from apps.credits.models import Ecriture, Reservation
from apps.journal.models import Message
from apps.journal.services import appliquer_accuse, enregistrer_message
from apps.telecom import correlation
from apps.telecom.jasmin import Jasmin
from apps.telecom.models import Connecteur
from workers.envoi import WorkerEnvoi
from workers.ordonnanceur import solder_envois_unitaires

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

COUT = 20


@pytest.fixture
def connecteur(en_tant_que_worker):
    return Connecteur.objects.create(
        nom=f"simule-{timezone.now().timestamp()}",
        operateur="ORANGE",
        type=Connecteur.Type.SIMULE,
        etat_liaison=Connecteur.EtatLiaison.CONNECTE,
        parametres={"taux_echec": 0},
    )


def _client_a_la_livraison():
    agent = creer_utilisateur(courriel="agent@el-immeka.test", mot_de_passe="x-1234-abcd", nom="A")
    client = creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    changer_mode_reglement(client, Client.Reglement.LIVRAISON, auteur=agent, motif="Contrat")
    credits.acheter(client.id, 10_000, reference="OM-0001")
    return client


def _soumis(client):
    message = enregistrer_message(
        client=client,
        numero_normalise="+22670123456",
        operateur="ORANGE",
        expediteur_libelle="36000",
        texte="Votre code : 123456",
        cout_unitaire=COUT,
    )
    credits.reserver(
        client.id,
        message.cout_total,
        message_id=message.id,
        message_date_reception=message.date_reception,
    )
    WorkerEnvoi()._soumettre(
        {"message_id": str(message.id), "date_reception": message.date_reception.isoformat()}
    )
    return Message.objects.get(id=message.id)


def _rappel_niveau_1(connecteur, message, statut):
    """Le rappel tel que Jasmin le poste, lu par l'adaptateur Jasmin."""
    return Jasmin(connecteur, url="http://inutile").interpreter_rappel(
        {"id": message.reference_smsc, "level": "1", "message_status": statut}
    )


def _nettoyer(connecteur, message):
    correlation._redis().delete(correlation.cle_redis(connecteur.id, message.reference_smsc))


def test_un_refus_final_au_niveau_1_ne_coute_rien_a_un_client_regle_a_la_livraison(connecteur):
    client = _client_a_la_livraison()
    message = _soumis(client)
    try:
        assert message.etat == Etat.SOUMIS
        accuse = _rappel_niveau_1(connecteur, message, "ESME_RINVDSTADR")
        assert appliquer_accuse(accuse) is True
        assert Message.objects.get(id=message.id).etat == Etat.REJETE

        assert solder_envois_unitaires() == 1
        reservation = Reservation.objects.get(message_id=message.id)
        assert reservation.etat == Reservation.Etat.LIBEREE
        assert not Ecriture.objects.filter(
            client_id=client.id, type=Ecriture.Type.CONSOMMATION
        ).exists()
        assert credits.solde(client.id) == credits.Solde(10_000, 0)
    finally:
        _nettoyer(connecteur, message)


def test_un_refus_resoumis_par_jasmin_garde_la_reservation_en_attente(connecteur):
    client = _client_a_la_livraison()
    message = _soumis(client)
    try:
        assert _rappel_niveau_1(connecteur, message, "ESME_RTHROTTLED") is None
        assert Message.objects.get(id=message.id).etat == Etat.SOUMIS
        assert solder_envois_unitaires() == 0
        reservation = Reservation.objects.get(message_id=message.id)
        assert reservation.etat == Reservation.Etat.ACTIVE
    finally:
        _nettoyer(connecteur, message)
