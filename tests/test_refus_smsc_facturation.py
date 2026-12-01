"""Un refus du SMSC au niveau 1, de bout en bout jusqu'aux crédits.

Client réglé à la livraison, envoi hors campagne soumis par le worker d'envoi
(connecteur simulé), rappel de Jasmin lu par son adaptateur, accusé appliqué,
puis passage de l'ordonnanceur. Un refus final ne coûte rien. Un refus pour un
temps (débit dépassé) remet le message en file, différé : la plateforme le
resoumet, garde l'accusé de la nouvelle soumission et ne facture que son sort
réel ; après RESOUMISSIONS_MAX refus, il est rejeté sans frais. En règlement à
la soumission, le message consomme une fois, à sa première soumission.
"""

import pytest
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import changer_mode_reglement, creer_client, creer_utilisateur
from apps.core.etats import Etat
from apps.core.files import TOPOLOGIE
from apps.core.models import EvenementSortant
from apps.credits import services as credits
from apps.credits.models import Ecriture, Reservation
from apps.journal.models import HORS_CAMPAGNE, Compteur, Evenement, Message
from apps.journal.services import (
    MOTIF_REFUS_REPETES,
    MOTIF_REFUS_TEMPORAIRE,
    MOTIF_SORT_INCONNU,
    RESOUMISSIONS_MAX,
    TransitionInterdite,
    appliquer_accuse,
    changer_etat,
    enregistrer_message,
)
from apps.telecom import correlation
from apps.telecom.jasmin import Jasmin
from apps.telecom.models import Connecteur
from apps.telecom.passerelles import Accuse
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


def _client(mode=Client.Reglement.LIVRAISON):
    agent = creer_utilisateur(courriel="agent@el-immeka.test", mot_de_passe="x-1234-abcd", nom="A")
    client = creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    if client.mode_reglement != mode:
        changer_mode_reglement(client, mode, auteur=agent, motif="Contrat")
    credits.acheter(client.id, 10_000, reference="OM-0001")
    return client


def _resoumettre(message):
    """Ce que fait le worker d'envoi quand le message lui revient de la file."""
    WorkerEnvoi()._soumettre(
        {"message_id": str(message.id), "date_reception": message.date_reception.isoformat()}
    )
    return Message.objects.get(id=message.id)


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
    return _resoumettre(message)


def _rappel(connecteur, reference, niveau, statut):
    """Le rappel tel que Jasmin le poste, lu par l'adaptateur Jasmin."""
    return Jasmin(connecteur, url="http://inutile").interpreter_rappel(
        {"id": reference, "level": niveau, "message_status": statut}
    )


def _nettoyer(connecteur, *references):
    for reference in references:
        correlation._redis().delete(correlation.cle_redis(connecteur.id, reference))


def _consommations(client):
    return Ecriture.objects.filter(client_id=client.id, type=Ecriture.Type.CONSOMMATION).count()


def test_un_refus_final_au_niveau_1_ne_coute_rien_a_un_client_regle_a_la_livraison(connecteur):
    client = _client()
    message = _soumis(client)
    try:
        assert message.etat == Etat.SOUMIS
        accuse = _rappel(connecteur, message.reference_smsc, "1", "ESME_RINVDSTADR")
        assert appliquer_accuse(accuse) is True
        assert Message.objects.get(id=message.id).etat == Etat.REJETE

        assert solder_envois_unitaires() == 1
        reservation = Reservation.objects.get(message_id=message.id)
        assert reservation.etat == Reservation.Etat.LIBEREE
        assert _consommations(client) == 0
        assert credits.solde(client.id) == credits.Solde(10_000, 0)
    finally:
        _nettoyer(connecteur, message.reference_smsc)


def test_un_refus_temporaire_remet_en_file_puis_la_livraison_seule_est_facturee(connecteur):
    client = _client()
    message = _soumis(client)
    references = [message.reference_smsc]
    try:
        refus = _rappel(connecteur, message.reference_smsc, "1", "ESME_RTHROTTLED")
        assert appliquer_accuse(refus) is True
        refuse = Message.objects.get(id=message.id)
        assert (refuse.etat, refuse.motif_echec, refuse.reference_smsc) == (
            Etat.EN_FILE,
            MOTIF_REFUS_TEMPORAIRE,
            "",
        )
        assert refuse.soumission_debutee_le is None
        assert refuse.date_soumission is None
        # Différé : déposé dans la file différée de sa file d'envoi.
        assert EvenementSortant.objects.filter(
            nom=TOPOLOGIE.file_differee("envoi.prioritaire.orange"), objet_id=message.id
        ).exists()
        assert solder_envois_unitaires() == 0
        assert Reservation.objects.get(message_id=message.id).etat == Reservation.Etat.ACTIVE

        resoumis = _resoumettre(message)
        references.append(resoumis.reference_smsc)
        assert resoumis.etat == Etat.SOUMIS
        assert resoumis.reference_smsc not in ("", message.reference_smsc)
        assert resoumis.motif_echec == ""

        livre = _rappel(connecteur, resoumis.reference_smsc, "2", "DELIVRD")
        assert appliquer_accuse(livre) is True
        assert Message.objects.get(id=message.id).etat == Etat.LIVRE
        assert solder_envois_unitaires() == 1
        assert _consommations(client) == 1
        assert credits.solde(client.id) == credits.Solde(10_000 - message.cout_total, 0)
        # Émis une seule fois au compteur, coût compté une fois.
        compteurs = Compteur.objects.filter(client_id=client.id, campagne_id=HORS_CAMPAGNE)
        assert sum(c.emis for c in compteurs) == 1
        assert sum(c.cout for c in compteurs) == message.cout_total
    finally:
        _nettoyer(connecteur, *references)


def test_un_refus_temporaire_rejoue_ne_remet_pas_en_file_deux_fois(connecteur):
    client = _client()
    message = _soumis(client)
    references = [message.reference_smsc]
    try:
        refus = _rappel(connecteur, message.reference_smsc, "1", "ESME_RTHROTTLED")
        assert appliquer_accuse(refus) is True
        assert appliquer_accuse(refus) is False
        resoumis = _resoumettre(message)
        references.append(resoumis.reference_smsc)
        # L'ancien refus rejoué après la resoumission ne touche pas la
        # soumission en cours.
        assert appliquer_accuse(refus) is False
        assert Message.objects.get(id=message.id).etat == Etat.SOUMIS
        remises = Evenement.objects.filter(
            message_id=message.id, etat=Etat.EN_FILE, details__motif=MOTIF_REFUS_TEMPORAIRE
        )
        assert remises.count() == 1
    finally:
        _nettoyer(connecteur, *references)


def test_un_refus_temporaire_range_orphelin_garde_son_caractere(connecteur):
    """Arrivé avant l'écriture de la soumission, il est rangé orphelin, puis
    relu quand elle s'écrit : relu, il doit rester temporaire, sinon le
    message serait rejeté au lieu d'être resoumis."""
    client = _client()
    message = _soumis(client)
    references = [message.reference_smsc]
    try:
        refus = _rappel(connecteur, message.reference_smsc, "1", "ESME_RTHROTTLED")
        correlation.ranger_orphelin(refus)
        (relu,) = correlation.orphelins_depuis(
            connecteur.id, message.reference_smsc, message.date_soumission
        )
        assert relu.temporaire is True
        assert appliquer_accuse(relu) is True
        assert Message.objects.get(id=message.id).etat == Etat.EN_FILE
    finally:
        _nettoyer(connecteur, *references)


def test_des_refus_temporaires_repetes_rejettent_sans_frais(connecteur):
    client = _client()
    message = _soumis(client)
    references = [message.reference_smsc]
    try:
        for _ in range(RESOUMISSIONS_MAX):
            refus = _rappel(connecteur, message.reference_smsc, "1", "ESME_RTHROTTLED")
            assert appliquer_accuse(refus) is True
            message = _resoumettre(message)
            references.append(message.reference_smsc)
            assert message.etat == Etat.SOUMIS
        dernier = _rappel(connecteur, message.reference_smsc, "1", "ESME_RTHROTTLED")
        assert appliquer_accuse(dernier) is True
        rejete = Message.objects.get(id=message.id)
        assert rejete.etat == Etat.REJETE
        assert rejete.motif_echec == f"{MOTIF_REFUS_REPETES} ESME_RTHROTTLED"

        assert solder_envois_unitaires() == 1
        assert Reservation.objects.get(message_id=message.id).etat == Reservation.Etat.LIBEREE
        assert _consommations(client) == 0
        assert credits.solde(client.id) == credits.Solde(10_000, 0)
    finally:
        _nettoyer(connecteur, *references)


def test_en_reglement_a_la_soumission_un_message_resoumis_ne_consomme_qu_une_fois(connecteur):
    client = _client(Client.Reglement.SOUMISSION)
    message = _soumis(client)
    references = [message.reference_smsc]
    try:
        assert _consommations(client) == 1
        refus = _rappel(connecteur, message.reference_smsc, "1", "ESME_RTHROTTLED")
        assert appliquer_accuse(refus) is True
        resoumis = _resoumettre(message)
        references.append(resoumis.reference_smsc)
        assert resoumis.etat == Etat.SOUMIS
        assert _consommations(client) == 1
    finally:
        _nettoyer(connecteur, *references)


def test_un_accuse_d_une_autre_soumission_du_meme_message_est_garde_orphelin(connecteur):
    client = _client()
    message = _soumis(client)
    try:
        correlation.enregistrer(
            connecteur.id, "ancienne-reference", message.id, message.date_reception
        )
        ancien = Accuse(
            connecteur_id=connecteur.id,
            reference_smsc="ancienne-reference",
            libelle_operateur="DELIVRD",
            etat=Etat.LIVRE,
            horodatage=timezone.now(),
        )
        assert appliquer_accuse(ancien) is False
        assert Message.objects.get(id=message.id).etat == Etat.SOUMIS
        assert correlation.orphelins_depuis(
            connecteur.id, "ancienne-reference", message.date_reception
        )
    finally:
        _nettoyer(connecteur, message.reference_smsc, "ancienne-reference")


def test_un_message_soumis_ne_revient_en_file_que_sur_un_refus_temporaire(connecteur):
    """Le sort inconnu d'une copie concurrente ne doit pas ramener EN_FILE un
    message bien soumis : son accusé serait ensuite refusé, et le message
    resterait en file pour toujours."""
    client = _client()
    message = _soumis(client)
    try:
        courant = Message.objects.get(id=message.id)
        with pytest.raises(TransitionInterdite):
            changer_etat(
                courant,
                Etat.EN_FILE,
                source=Evenement.Source.WORKER,
                details={"motif": MOTIF_SORT_INCONNU},
                motif_echec=MOTIF_SORT_INCONNU,
            )
        assert Message.objects.get(id=message.id).etat == Etat.SOUMIS
    finally:
        _nettoyer(connecteur, message.reference_smsc)
