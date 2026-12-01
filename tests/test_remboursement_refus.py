"""Remboursement d'un message que le réseau n'a jamais accepté, en règlement à
la soumission (décision de l'utilisateur du 1er décembre 2026).

Un tel message consomme à sa soumission. Rejeté ensuite par le SMSC (refus
final ou refus temporaires répétés), ou annulé, ou rejeté, pendant qu'il
attendait sa resoumission, il est remboursé une fois, du montant consommé. Le
journal publie l'événement dans la transaction du changement d'état ; le
worker des accusés le passe aux crédits. Un refus appliqué avant le règlement
de la soumission empêche la consommation au lieu de la rembourser.
"""

import json
import uuid
from types import SimpleNamespace

import pytest
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import changer_mode_reglement, creer_client, creer_utilisateur
from apps.core.etats import Etat
from apps.core.models import EvenementSortant
from apps.credits import services as credits
from apps.credits.models import Ecriture, Reservation
from apps.journal.models import Evenement, Message
from apps.journal.services import (
    MOTIF_ANNULE,
    MOTIF_REFUS_TEMPORAIRE,
    NON_ACCEPTE,
    RESOUMISSIONS_MAX,
    appliquer_accuse,
    changer_etat,
    changer_etats_campagne,
    enregistrer_message,
    soumettre,
)
from apps.telecom import correlation
from apps.telecom.jasmin import Jasmin
from apps.telecom.models import Connecteur
from apps.telecom.passerelles import passerelle_pour
from workers.accuses import _rembourser
from workers.envoi import WorkerEnvoi

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

COUT = 20
ACHAT = 10_000


@pytest.fixture
def connecteur(en_tant_que_worker):
    return Connecteur.objects.create(
        nom=f"simule-{timezone.now().timestamp()}",
        operateur="ORANGE",
        type=Connecteur.Type.SIMULE,
        etat_liaison=Connecteur.EtatLiaison.CONNECTE,
        parametres={"taux_echec": 0},
    )


def _client(mode=Client.Reglement.SOUMISSION):
    agent = creer_utilisateur(courriel="agent@el-immeka.test", mot_de_passe="x-1234-abcd", nom="A")
    client = creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    if client.mode_reglement != mode:
        changer_mode_reglement(client, mode, auteur=agent, motif="Contrat")
    credits.acheter(client.id, ACHAT, reference="OM-0001")
    return client


def _message(client, **champs):
    message = enregistrer_message(
        client=client,
        numero_normalise="+22670123456",
        operateur="ORANGE",
        expediteur_libelle="36000",
        texte="Votre code : 123456",
        cout_unitaire=COUT,
        **champs,
    )
    if not champs.get("campagne_id"):
        credits.reserver(
            client.id,
            message.cout_total,
            message_id=message.id,
            message_date_reception=message.date_reception,
        )
    return message


def _par_le_worker(message):
    WorkerEnvoi()._soumettre(
        {"message_id": str(message.id), "date_reception": message.date_reception.isoformat()}
    )
    return Message.objects.get(id=message.id)


def _rappel(connecteur, reference, statut):
    return Jasmin(connecteur, url="http://inutile").interpreter_rappel(
        {"id": reference, "level": "1", "message_status": statut}
    )


def _livrer_les_evenements_non_acceptes():
    """Ce que font le relais de la boîte d'envoi puis le worker des accusés :
    chaque événement, tel que le bus le publie, passe par le consommateur."""
    lignes = EvenementSortant.objects.filter(nom=NON_ACCEPTE).values(
        "nom", "client_id", "objet_id", "auteur_id", "donnees", "cle_idempotence"
    )
    for ligne in lignes:
        corps = json.dumps(ligne, default=str).encode()
        _rembourser(SimpleNamespace(body=corps, message_id=ligne["cle_idempotence"]))
    return len(lignes)


def _remboursements(client):
    return list(
        Ecriture.objects.filter(client_id=client.id, type=Ecriture.Type.RECREDIT).values_list(
            "reference", "montant"
        )
    )


def _nettoyer(connecteur, *references):
    for reference in references:
        correlation._redis().delete(correlation.cle_redis(connecteur.id, reference))


def test_un_refus_final_apres_consommation_est_rembourse_une_fois(connecteur):
    client = _client()
    message = _par_le_worker(_message(client))
    try:
        assert credits.solde(client.id).acquis == ACHAT - message.cout_total
        assert appliquer_accuse(_rappel(connecteur, message.reference_smsc, "ESME_RINVDSTADR"))
        assert Message.objects.get(id=message.id).motif_echec == "REFUS_DU_SMSC ESME_RINVDSTADR"

        assert _livrer_les_evenements_non_acceptes() == 1
        assert _remboursements(client) == [
            (credits.reference_remboursement(message.id), message.cout_total)
        ]
        assert credits.solde(client.id) == credits.Solde(ACHAT, 0)
        # À la clôture du compte, le remboursement annule la consommation : ni
        # consommé, ni offert, tout est remboursable.
        part = credits.part_remboursable(client.id)
        assert (part.payes, part.offerts, part.consomme, part.remboursable, part.perdu) == (
            ACHAT,
            0,
            0,
            ACHAT,
            0,
        )
        # Événement relivré, puis rejoué hors du traitement unique : rien de plus.
        assert _livrer_les_evenements_non_acceptes() == 1
        assert credits.rembourser_message(client_id=client.id, message_id=message.id) is None
        assert len(_remboursements(client)) == 1
    finally:
        _nettoyer(connecteur, message.reference_smsc)


def test_un_refus_applique_avant_le_reglement_empeche_la_consommation(connecteur):
    """Le refus arrive entre la soumission et son règlement : le worker relit
    le message sous verrou, ne consomme rien et rend la réservation."""
    client = _client()
    message = _message(client)
    soumis = soumettre(message, passerelle_pour(connecteur))
    try:
        assert appliquer_accuse(_rappel(connecteur, soumis.reference_smsc, "ESME_RINVDSTADR"))
        WorkerEnvoi._solder(soumis)  # l'objet que la soumission avait rendu, SOUMIS
        assert not Ecriture.objects.filter(
            client_id=client.id, type=Ecriture.Type.CONSOMMATION
        ).exists()
        assert Reservation.objects.get(message_id=message.id).etat == Reservation.Etat.LIBEREE
        assert _livrer_les_evenements_non_acceptes() == 1
        assert _remboursements(client) == []
        assert credits.solde(client.id) == credits.Solde(ACHAT, 0)
    finally:
        _nettoyer(connecteur, soumis.reference_smsc)


def test_des_refus_temporaires_repetes_sont_rembourses(connecteur):
    client = _client()
    message = _par_le_worker(_message(client))
    references = [message.reference_smsc]
    try:
        for _ in range(RESOUMISSIONS_MAX):
            assert appliquer_accuse(_rappel(connecteur, message.reference_smsc, "ESME_RTHROTTLED"))
            message = _par_le_worker(message)
            references.append(message.reference_smsc)
        assert appliquer_accuse(_rappel(connecteur, message.reference_smsc, "ESME_RTHROTTLED"))
        assert Message.objects.get(id=message.id).etat == Etat.REJETE
        consommations = Ecriture.objects.filter(
            client_id=client.id, type=Ecriture.Type.CONSOMMATION
        )
        assert consommations.count() == 1

        assert _livrer_les_evenements_non_acceptes() == 1
        assert _remboursements(client) == [
            (credits.reference_remboursement(message.id), message.cout_total)
        ]
        assert credits.solde(client.id) == credits.Solde(ACHAT, 0)
    finally:
        _nettoyer(connecteur, *references)


def test_un_refus_temporaire_suivi_d_une_livraison_n_est_pas_rembourse(connecteur):
    client = _client()
    message = _par_le_worker(_message(client))
    references = [message.reference_smsc]
    try:
        assert appliquer_accuse(_rappel(connecteur, message.reference_smsc, "ESME_RTHROTTLED"))
        message = _par_le_worker(message)
        references.append(message.reference_smsc)
        livre = Jasmin(connecteur, url="http://inutile").interpreter_rappel(
            {"id": message.reference_smsc, "level": "2", "message_status": "DELIVRD"}
        )
        assert appliquer_accuse(livre)
        assert _livrer_les_evenements_non_acceptes() == 0
        assert credits.solde(client.id).acquis == ACHAT - message.cout_total
    finally:
        _nettoyer(connecteur, *references)


def test_un_message_annule_pendant_sa_remise_en_file_est_rembourse(connecteur):
    client = _client()
    message = _par_le_worker(_message(client))
    try:
        assert appliquer_accuse(_rappel(connecteur, message.reference_smsc, "ESME_RTHROTTLED"))
        courant = Message.objects.get(id=message.id)
        assert courant.motif_echec == MOTIF_REFUS_TEMPORAIRE
        changer_etat(
            courant,
            Etat.ANNULE,
            source=Evenement.Source.WORKER,
            motif_echec=MOTIF_ANNULE,
        )
        assert _livrer_les_evenements_non_acceptes() == 1
        assert _remboursements(client) == [
            (credits.reference_remboursement(message.id), message.cout_total)
        ]
    finally:
        _nettoyer(connecteur, message.reference_smsc)


def test_en_reglement_a_la_livraison_rien_n_est_rembourse(connecteur):
    client = _client(Client.Reglement.LIVRAISON)
    message = _par_le_worker(_message(client))
    try:
        assert appliquer_accuse(_rappel(connecteur, message.reference_smsc, "ESME_RINVDSTADR"))
        assert _livrer_les_evenements_non_acceptes() == 1
        assert _remboursements(client) == []
        assert not Ecriture.objects.filter(
            client_id=client.id, type=Ecriture.Type.CONSOMMATION
        ).exists()
    finally:
        _nettoyer(connecteur, message.reference_smsc)


def test_l_annulation_par_lot_d_une_campagne_annonce_les_messages_en_attente_de_resoumission(
    en_tant_que_worker,
):
    """L'annulation d'une campagne passe par un lot, sans `changer_etat` : le
    lot rend l'ancien motif et annonce les messages qui attendaient leur
    resoumission. Une reprise, entre-temps, garde ce motif."""
    client = _client()
    campagne_id = uuid.uuid4()
    debut = timezone.now() - timezone.timedelta(minutes=1)
    attend, neuf = (
        _message(client, campagne_id=campagne_id, contact_id=uuid.uuid4()) for _ in range(2)
    )
    Message.objects.filter(id=attend.id).update(
        etat=Etat.EN_ATTENTE, motif_echec=MOTIF_REFUS_TEMPORAIRE
    )
    Message.objects.filter(id=neuf.id).update(etat=Etat.EN_ATTENTE)

    changer_etats_campagne(
        campagne_id,
        depuis=(Etat.EN_ATTENTE,),
        vers=Etat.EN_FILE,
        depuis_le=debut,
        source=Evenement.Source.WORKER,
    )
    assert Message.objects.get(id=attend.id).motif_echec == MOTIF_REFUS_TEMPORAIRE

    changer_etats_campagne(
        campagne_id,
        depuis=(Etat.EN_FILE,),
        vers=Etat.ANNULE,
        depuis_le=debut,
        source=Evenement.Source.WORKER,
        motif=MOTIF_ANNULE,
    )
    annonces = EvenementSortant.objects.filter(nom=NON_ACCEPTE)
    assert [a.objet_id for a in annonces] == [attend.id]
    assert annonces[0].donnees["campagne_id"] == str(campagne_id)
