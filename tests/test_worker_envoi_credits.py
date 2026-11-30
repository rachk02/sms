"""Le worker d'envoi solde le crédit de chaque message qu'il soumet.

Message réel au journal, connecteur simulé : la soumission consomme sur la
réservation de la campagne ; une relivraison ne consomme pas une seconde fois ;
un message refusé avant le réseau ne consomme rien.
"""

import uuid
from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import creer_client
from apps.core.etats import Etat
from apps.core.models import EvenementSortant
from apps.credits import services as credits
from apps.credits.models import Ecriture, Reservation
from apps.journal.services import MOTIF_SORT_INCONNU, enregistrer_message, mettre_en_file
from apps.telecom import correlation
from apps.telecom.jasmin import Jasmin
from apps.telecom.models import Connecteur
from workers.envoi import WorkerEnvoi
from workers.ordonnanceur import RATTRAPAGE_SORTS_INCONNUS, liberer_sorts_inconnus

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])


@pytest.fixture
def client(en_tant_que_worker):
    client = creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    credits.acheter(client.id, 10_000, reference="OM-0001")
    Connecteur.objects.create(
        nom=f"simule-{timezone.now().timestamp()}",
        operateur="ORANGE",
        type=Connecteur.Type.SIMULE,
        etat_liaison=Connecteur.EtatLiaison.CONNECTE,
    )
    return client


def _message(client, campagne_id, expediteur):
    return enregistrer_message(
        client=client,
        numero_normalise="+22670123456",
        operateur="ORANGE",
        expediteur_libelle=expediteur,
        texte="Promotion",
        cout_unitaire=20,
        campagne_id=campagne_id,
    )


def _envoyer(worker, message):
    donnees = {"message_id": str(message.id), "date_reception": message.date_reception.isoformat()}
    worker._soumettre(donnees)
    message.refresh_from_db()
    if message.reference_smsc:
        correlation._redis().delete(
            correlation.cle_redis(message.connecteur_id, message.reference_smsc)
        )
    return message


def test_la_soumission_consomme_une_fois_sur_la_reservation_de_la_campagne(client):
    campagne_id = uuid.uuid7()
    reservation = credits.reserver(client.id, 1_000, campagne_id=campagne_id)
    worker = WorkerEnvoi()
    envoye = _envoyer(worker, _message(client, campagne_id, settings.SMS_NUMERO_COURT))
    _envoyer(worker, envoye)  # relivré par le courtier
    refuse = _envoyer(worker, _message(client, campagne_id, "INCONNU"))
    assert (envoye.etat, refuse.etat) == (Etat.SOUMIS, Etat.REJETE)
    consommations = Ecriture.objects.filter(client_id=client.id, type="CONSOMMATION")
    assert list(consommations.values_list("montant", "reference")) == [
        (-20, credits.reference_message(envoye.id))
    ]
    reservation.refresh_from_db()
    assert reservation.montant_restant == 980


class Coupure(BaseException):
    """La mort du processus : rien après elle ne s'exécute."""


def test_un_envoi_unitaire_au_sort_inconnu_garde_sa_reservation(client):
    # Relecture de sécurité E : la soumission interrompue, Jasmin ne sait pas en
    # dire le sort ; le message est peut-être chez l'opérateur. Sa réservation
    # était rendue au disponible, et le message jamais facturé.
    message = _message(client, None, settings.SMS_NUMERO_COURT)
    reservation = credits.reserver(
        client.id, 20, message_id=message.id, message_date_reception=message.date_reception
    )
    disponible = credits.solde(client.id).disponible
    connecteur = Connecteur.objects.get(operateur="ORANGE")
    passerelle = Jasmin(connecteur, url="http://127.0.0.1:9")

    def soumettre_puis_mourir(soumission):
        raise Coupure

    passerelle.soumettre = soumettre_puis_mourir
    worker = WorkerEnvoi()
    worker._passerelle = lambda _connecteur: passerelle
    with pytest.raises(Coupure):
        _envoyer(worker, message)
    repris = _envoyer(worker, message)  # relivré par le courtier
    assert (repris.etat, repris.motif_echec) == (Etat.EN_FILE, MOTIF_SORT_INCONNU)
    reservation.refresh_from_db()
    assert reservation.etat == Reservation.Etat.ACTIVE and reservation.montant_restant == 20
    assert credits.solde(client.id).disponible == disponible

    # Passé la validité de la corrélation, aucun accusé ne peut plus arriver :
    # l'ordonnanceur rend la réservation, une seule fois ; le message reste en file.
    assert liberer_sorts_inconnus() == 0
    # Au-delà de la profondeur de rattrapage, le message n'est plus lu.
    trop_tard = (
        timezone.now() + correlation.validite() + RATTRAPAGE_SORTS_INCONNUS + timedelta(days=1)
    )
    assert liberer_sorts_inconnus(trop_tard) == 0
    plus_tard = timezone.now() + correlation.validite() + timedelta(hours=1)
    assert liberer_sorts_inconnus(plus_tard) == 1
    assert liberer_sorts_inconnus(plus_tard) == 0
    reservation.refresh_from_db()
    assert reservation.etat == Reservation.Etat.LIBEREE and reservation.montant_restant == 0
    assert credits.solde(client.id).disponible == disponible + 20
    repris.refresh_from_db()
    assert (repris.etat, repris.motif_echec) == (Etat.EN_FILE, MOTIF_SORT_INCONNU)


def test_un_message_se_depose_dans_la_file_de_son_reseau(client):
    message = _message(client, None, settings.SMS_NUMERO_COURT)
    mettre_en_file(message, prioritaire=True)
    evenement = EvenementSortant.objects.get(cle_idempotence=f"envoi:{message.id}")
    assert evenement.nom.endswith("envoi.prioritaire.orange") and evenement.echange == "sms"
    assert evenement.donnees["message_id"] == str(message.id)
