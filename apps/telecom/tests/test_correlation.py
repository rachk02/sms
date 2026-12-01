"""Corrélation des accusés, T-14. Contre le vrai Redis, sous le rôle worker."""

import socket
import threading
import time
import uuid

import pytest
import redis
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import creer_client
from apps.journal import services as services_journal
from apps.journal.models import Etat, Evenement, Message
from apps.journal.services import appliquer_accuse, enregistrer_message, soumettre
from apps.telecom import correlation, sante
from apps.telecom.models import AccuseOrphelin, Connecteur, Correlation, Operateur
from apps.telecom.passerelles import Accuse, passerelle_pour

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])


@pytest.fixture
def passerelle(en_tant_que_worker):
    connecteur = Connecteur.objects.create(
        nom=f"simulateur-{timezone.now().timestamp()}",
        operateur=Operateur.MOOV,
        type=Connecteur.Type.SIMULE,
        parametres={"taux_echec": 0},
    )
    return passerelle_pour(connecteur)


@pytest.fixture
def message_soumis(passerelle):
    client = creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    message = enregistrer_message(
        client=client,
        numero_normalise="+22660123456",
        operateur="MOOV",
        expediteur_libelle=settings.SMS_NUMERO_COURT,
        texte="Bonjour",
        cout_unitaire=10,
    )
    message = soumettre(message, passerelle)
    yield message
    correlation._redis().delete(
        correlation.cle_redis(passerelle.connecteur.id, message.reference_smsc)
    )


def test_la_correspondance_est_en_base_et_dans_redis_pour_72_heures(passerelle, message_soumis):
    cle = correlation.cle_redis(passerelle.connecteur.id, message_soumis.reference_smsc)
    duree = correlation._redis().ttl(cle)
    assert 71 * 3600 < duree <= 72 * 3600
    assert Correlation.objects.filter(reference_smsc=message_soumis.reference_smsc).exists()


def test_un_accuse_normal_est_rapproche_de_son_message(passerelle, message_soumis):
    accuse = passerelle.accuses_dus()[0]
    assert appliquer_accuse(accuse) is True
    assert Message.objects.get(id=message_soumis.id).etat == Etat.LIVRE


def test_un_accuse_arrive_apres_expiration_de_la_cle_redis_est_retrouve_en_base(
    passerelle, message_soumis
):
    correlation._redis().delete(
        correlation.cle_redis(passerelle.connecteur.id, message_soumis.reference_smsc)
    )
    accuse = passerelle.accuses_dus()[0]
    assert appliquer_accuse(accuse) is True
    assert Message.objects.get(id=message_soumis.id).etat == Etat.LIVRE


def test_un_accuse_sans_correspondance_est_range_parmi_les_orphelins(passerelle):
    accuse = Accuse(
        connecteur_id=passerelle.connecteur.id,
        reference_smsc="ffff0000deadbeef",
        libelle_operateur="DELIVRD",
        etat=Etat.LIVRE,
        horodatage=timezone.now(),
    )
    assert appliquer_accuse(accuse) is False
    orphelin = AccuseOrphelin.objects.get(reference_smsc="ffff0000deadbeef")
    assert orphelin.charge_utile["libelle_operateur"] == "DELIVRD"
    assert orphelin.connecteur_id == passerelle.connecteur.id


def test_un_accuse_rejoue_deux_fois_ne_produit_qu_une_transition(passerelle, message_soumis):
    accuse = passerelle.accuses_dus()[0]
    assert [appliquer_accuse(accuse) for _ in range(3)] == [True, False, False]
    assert Evenement.objects.filter(message_id=message_soumis.id, etat=Etat.LIVRE).count() == 1
    assert not AccuseOrphelin.objects.exists()


def test_deux_operateurs_peuvent_rendre_le_meme_identifiant_sans_se_meler(passerelle):
    autre = Connecteur.objects.create(
        nom="autre", operateur=Operateur.ORANGE, type=Connecteur.Type.SIMULE
    )
    premier, second, maintenant = uuid.uuid7(), uuid.uuid7(), timezone.now()
    with transaction.atomic():
        correlation.enregistrer(passerelle.connecteur.id, "00000001", premier, maintenant)
        correlation.enregistrer(autre.id, "00000001", second, maintenant)
    try:
        for connecteur_id, attendu in ((passerelle.connecteur.id, premier), (autre.id, second)):
            trouve = correlation.retrouver(connecteur_id, "00000001")
            assert str(trouve.message_id) == str(attendu)
            assert trouve.message_date_reception == maintenant
    finally:
        for connecteur_id in (passerelle.connecteur.id, autre.id):
            correlation._redis().delete(correlation.cle_redis(connecteur_id, "00000001"))


def test_une_soumission_annulee_ne_laisse_rien_dans_redis(passerelle):
    cle = correlation.cle_redis(passerelle.connecteur.id, "annulee")
    with pytest.raises(RuntimeError), transaction.atomic():
        correlation.enregistrer(passerelle.connecteur.id, "annulee", uuid.uuid7(), timezone.now())
        raise RuntimeError("panne avant validation")
    assert correlation._redis().get(cle) is None
    assert not Correlation.objects.filter(reference_smsc="annulee").exists()


def test_la_correspondance_vit_la_validite_du_sms_plus_la_marge(passerelle, settings):
    settings.VALIDITE_SMS_HEURES = 24
    maintenant, message_id = timezone.now(), uuid.uuid7()
    with transaction.atomic():
        correlation.enregistrer(passerelle.connecteur.id, "courte", message_id, maintenant)
    try:
        duree = correlation._redis().ttl(correlation.cle_redis(passerelle.connecteur.id, "courte"))
        assert 47 * 3600 < duree <= 48 * 3600  # 24 heures de validité, 24 de marge
        ligne = Correlation.objects.get(reference_smsc="courte")
        ecart = (ligne.expire_le - ligne.cree_le).total_seconds()
        assert abs(ecart - 48 * 3600) < 60
    finally:
        correlation._redis().delete(correlation.cle_redis(passerelle.connecteur.id, "courte"))


@pytest.fixture
def redis_eteint(monkeypatch):
    """Redis ne répond plus : chaque appel lève une erreur de connexion."""
    eteint = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2)
    # Levé avant le nettoyage des autres fixtures, qui parlent au vrai Redis.
    with monkeypatch.context() as remplacement:
        for module in (correlation, services_journal, sante):
            remplacement.setattr(module, "client_redis", lambda: eteint)
        yield


def _nouveau_message():
    client = creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    return enregistrer_message(
        client=client,
        numero_normalise="+22660123456",
        operateur="MOOV",
        expediteur_libelle=settings.SMS_NUMERO_COURT,
        texte="Bonjour",
        cout_unitaire=10,
    )


def test_redis_en_panne_a_la_soumission_un_seul_appel_a_la_passerelle(
    passerelle, redis_eteint, monkeypatch
):
    appels = []
    soumettre_reel = type(passerelle).soumettre

    def compter(self, soumission):
        appels.append(soumission)
        return soumettre_reel(self, soumission)

    monkeypatch.setattr(type(passerelle), "soumettre", compter)
    message = soumettre(_nouveau_message(), passerelle)
    # La panne, après la validation, ne fait ni échouer ni rejouer la soumission.
    assert message.etat == Etat.SOUMIS
    assert len(appels) == 1
    assert Correlation.objects.filter(reference_smsc=message.reference_smsc).count() == 1
    # Une relivraison du même message ne rappelle pas la passerelle.
    assert soumettre(message, passerelle).etat == Etat.SOUMIS
    assert len(appels) == 1


def test_redis_en_panne_l_accuse_est_rapproche_par_la_base(
    passerelle, message_soumis, redis_eteint
):
    accuse = passerelle.accuses_dus()[0]
    assert appliquer_accuse(accuse) is True
    assert Message.objects.get(id=message_soumis.id).etat == Etat.LIVRE
    assert not AccuseOrphelin.objects.exists()


def test_redis_en_panne_un_accuse_rejoue_n_est_applique_qu_une_fois(
    passerelle, message_soumis, redis_eteint
):
    accuse = passerelle.accuses_dus()[0]
    assert [appliquer_accuse(accuse) for _ in range(3)] == [True, False, False]
    assert Evenement.objects.filter(message_id=message_soumis.id, etat=Etat.LIVRE).count() == 1
    assert not AccuseOrphelin.objects.exists()


def test_redis_en_panne_un_accuse_sans_message_va_aux_orphelins(passerelle, redis_eteint):
    accuse = Accuse(
        connecteur_id=passerelle.connecteur.id,
        reference_smsc="ffff0000deadbeef",
        libelle_operateur="DELIVRD",
        etat=Etat.LIVRE,
        horodatage=timezone.now(),
    )
    assert appliquer_accuse(accuse) is False
    assert AccuseOrphelin.objects.filter(reference_smsc="ffff0000deadbeef").count() == 1


def _refus(passerelle, reference):
    return Accuse(
        connecteur_id=passerelle.connecteur.id,
        reference_smsc=reference,
        libelle_operateur="ESME_RINVDSTADR",
        etat=Etat.REJETE,
        horodatage=timezone.now(),
    )


def test_un_refus_arrive_avant_l_ecriture_de_la_soumission_s_applique_a_cette_ecriture(
    passerelle, monkeypatch
):
    """Le refus du SMSC peut revenir avant que le worker ait écrit la
    corrélation : rangé orphelin, il s'applique quand elle s'écrit."""

    def soumettre_puis_refus(self, soumission):
        appliquer_accuse(_refus(passerelle, "refus-rapide"))  # avant l'écriture
        return "refus-rapide"

    monkeypatch.setattr(type(passerelle), "soumettre", soumettre_puis_refus)
    try:
        message = soumettre(_nouveau_message(), passerelle)
        assert message.etat == Etat.REJETE
        assert Evenement.objects.filter(message_id=message.id, etat=Etat.REJETE).count() == 1
        # La trace de l'orphelin reste.
        assert AccuseOrphelin.objects.filter(reference_smsc="refus-rapide").count() == 1
    finally:
        correlation._redis().delete(correlation.cle_redis(passerelle.connecteur.id, "refus-rapide"))


def test_un_orphelin_d_une_autre_reference_ne_touche_pas_la_soumission(passerelle, monkeypatch):
    appliquer_accuse(_refus(passerelle, "autre-reference"))
    monkeypatch.setattr(type(passerelle), "soumettre", lambda self, soumission: "la-bonne")
    try:
        assert soumettre(_nouveau_message(), passerelle).etat == Etat.SOUMIS
    finally:
        correlation._redis().delete(correlation.cle_redis(passerelle.connecteur.id, "la-bonne"))


def test_un_refus_range_orphelin_pendant_l_ecriture_de_la_soumission_n_est_pas_perdu(
    passerelle, monkeypatch
):
    """Course : l'accusé tient le verrou de l'identifiant et n'a pas encore
    validé son orphelin quand la soumission s'écrit. Sans le verrou commun,
    la soumission ne verrait pas l'orphelin et le message resterait SOUMIS."""
    pret, fini = threading.Event(), []

    def accuse_lent():
        try:
            with transaction.atomic():
                correlation.verrouiller(passerelle.connecteur.id, "course")
                pret.set()
                time.sleep(1)
                correlation.ranger_orphelin(_refus(passerelle, "course"))
            fini.append(True)
        finally:
            connection.close()

    monkeypatch.setattr(type(passerelle), "soumettre", lambda self, soumission: "course")
    fil = threading.Thread(target=accuse_lent)
    fil.start()
    try:
        assert pret.wait(10)
        message = soumettre(_nouveau_message(), passerelle)
        fil.join(10)
        assert fini == [True]
        assert message.etat == Etat.REJETE
    finally:
        fil.join(10)
        correlation._redis().delete(correlation.cle_redis(passerelle.connecteur.id, "course"))


def test_redis_muet_n_est_interroge_qu_une_fois_pendant_la_pause(
    passerelle, message_soumis, monkeypatch
):
    appels = []

    class Muet:
        def get(self, cle):
            appels.append(cle)
            raise redis.TimeoutError("muet")

    # Levé avant le nettoyage de message_soumis, qui parle au vrai Redis.
    with monkeypatch.context() as remplacement:
        remplacement.setattr(correlation, "client_redis", lambda: Muet())
        for _ in range(3):
            trouve = correlation.retrouver(passerelle.connecteur.id, message_soumis.reference_smsc)
            assert str(trouve.message_id) == str(message_soumis.id)
    assert len(appels) == 1  # les deux lectures suivantes vont droit à la base


def test_une_soumission_non_partie_leve_le_marqueur_et_se_refait_normalement(passerelle):
    """Connexion refusée : rien n'est parti, le message n'est pas laissé au
    sort inconnu, le prochain essai le soumet."""
    from apps.telecom.jasmin import Jasmin
    from apps.telecom.passerelles import SoumissionNonPartie

    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port_libre = prise.getsockname()[1]
    message = _nouveau_message()
    with pytest.raises(SoumissionNonPartie):
        soumettre(message, Jasmin(passerelle.connecteur, url=f"http://127.0.0.1:{port_libre}"))
    courant = Message.objects.get(id=message.id)
    assert courant.soumission_debutee_le is None and courant.etat == message.etat
    refait = soumettre(courant, passerelle)
    try:
        assert refait.etat == Etat.SOUMIS
        assert refait.motif_echec != services_journal.MOTIF_SORT_INCONNU
    finally:
        correlation._redis().delete(
            correlation.cle_redis(passerelle.connecteur.id, refait.reference_smsc)
        )


def test_une_passerelle_deja_tombee_leve_le_marqueur_sans_rien_envoyer(passerelle):
    from apps.telecom.passerelles import SoumissionNonPartie

    passerelle.declarer_indisponible("délai dépassé à la soumission précédente")
    message = _nouveau_message()
    with pytest.raises(SoumissionNonPartie):
        soumettre(message, passerelle)
    assert Message.objects.get(id=message.id).soumission_debutee_le is None
