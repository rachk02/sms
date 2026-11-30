"""Vérification auprès du fournisseur avant tout crédit (T-85).

Sous le rôle du worker, comme le worker paiements. Le fournisseur simulé
répond ce que le test lui a fait savoir (`fournisseurs.simuler`).
"""

import json
import logging
import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.test import override_settings
from django.utils import timezone

from apps.comptes.models import Client
from apps.comptes.services import creer_client
from apps.core.models import EvenementSortant
from apps.core.redis import client_redis
from apps.credits import services as credits
from apps.credits.models import Ecriture
from apps.paiements import fournisseurs, services
from apps.paiements.models import Transaction
from workers.paiements import _verifier

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

Etat = Transaction.Etat
CREDITS, MONTANT = 10_000, 11_800


@pytest.fixture(autouse=True)
def simulateur():
    def vider():
        redis = client_redis()
        for cle in redis.scan_iter("sms:paiements:simule:*"):
            redis.delete(cle)

    vider()
    with override_settings(PAIEMENTS_SIMULATEUR=True):
        yield
    vider()


@pytest.fixture
def client(en_tant_que_worker):
    return creer_client(raison_sociale="Faso Riz SA", forme=Client.Forme.SOCIETE)


def _transaction(client, reference="SIM-0001", etat=Etat.EN_ATTENTE, **champs):
    return Transaction.objects.create(
        client=client,
        fournisseur=Transaction.Fournisseur.SIMULE,
        reference_transaction=reference,
        montant=MONTANT,
        credits=CREDITS,
        etat=etat,
        expire_le=timezone.now() + timedelta(minutes=15),
        **champs,
    )


def _achats(client):
    return list(Ecriture.objects.filter(client_id=client.id, type=Ecriture.Type.ACHAT))


def _evenements(nom):
    return list(EvenementSortant.objects.filter(nom=nom))


def test_un_paiement_confirme_credite_les_credits_hors_taxes(client):
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME")

    services.verifier("SIMULE", "SIM-0001")

    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME and transaction_.confirme_le
    (achat,) = _achats(client)
    assert (achat.montant, achat.reference) == (CREDITS, f"paiement:{transaction_.id}")
    assert (
        credits.solde(client.id) == credits.solde_recalcule(client.id) == credits.Solde(CREDITS, 0)
    )
    (confirme,) = _evenements("paiements.transaction.confirmee")
    assert confirme.objet_id == transaction_.id


def test_un_rappel_forge_avec_une_reference_inexistante_ne_credite_rien(client, caplog):
    _transaction(client, reference="SIM-0001")
    # Le faussaire a même un paiement réel à son nom, chez le fournisseur, sous une
    # référence que la plateforme n'a jamais émise.
    fournisseurs.simuler("SIM-FORGEE", montant=MONTANT, etat="CONFIRME")

    with caplog.at_level(logging.WARNING, logger=services.__name__):
        assert services.verifier("SIMULE", "SIM-FORGEE") is None

    assert "référence inconnue" in caplog.text
    assert _achats(client) == []
    assert not Transaction.objects.filter(reference_transaction="SIM-FORGEE").exists()


def test_un_rappel_pour_une_reference_connue_mais_impayee_ne_credite_rien(client):
    transaction_ = _transaction(client)
    for statut in (None, "EN_ATTENTE"):
        if statut:
            fournisseurs.simuler("SIM-0001", montant=MONTANT, etat=statut)
        services.verifier("SIMULE", "SIM-0001")
        transaction_.refresh_from_db()
        assert transaction_.etat == Etat.EN_ATTENTE
    assert _achats(client) == []


def test_le_meme_rappel_recu_trois_fois_ne_credite_qu_une_fois(client):
    _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME")
    corps = json.dumps({"donnees": {"fournisseur": "SIMULE", "reference": "SIM-0001"}}).encode()

    for _ in range(3):
        _verifier(corps)  # tel que le worker le reçoit de la file

    assert [a.montant for a in _achats(client)] == [CREDITS]
    assert len(_evenements("paiements.transaction.confirmee")) == 1


@pytest.mark.parametrize("essai", range(3))
def test_trois_rappels_simultanes_ne_creditent_qu_une_fois(client, essai):
    """Trois fils, trois connexions, trois transactions réelles."""
    _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME")
    depart, erreurs = threading.Barrier(3), []

    def rappel():
        try:
            depart.wait(5)
            services.verifier("SIMULE", "SIM-0001")
        except Exception as erreur:  # noqa: BLE001
            erreurs.append(erreur)
        finally:
            connection.close()

    fils = [threading.Thread(target=rappel) for _ in range(3)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(30)

    assert not erreurs
    assert [a.montant for a in _achats(client)] == [CREDITS]
    assert credits.solde(client.id) == credits.solde_recalcule(client.id)


def test_un_rappel_tardif_confirme_par_l_api_credite_quand_meme(client):
    transaction_ = _transaction(client, etat=Etat.EXPIRE)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME")

    services.verifier("SIMULE", "SIM-0001")

    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME
    assert [a.montant for a in _achats(client)] == [CREDITS]


def test_un_montant_confirme_different_ne_credite_rien_et_alerte(client, caplog):
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT - 100, etat="CONFIRME")

    with caplog.at_level(logging.ERROR, logger=services.__name__):
        services.verifier("SIMULE", "SIM-0001")

    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EN_ATTENTE
    assert _achats(client) == []
    assert "montant confirmé différent" in caplog.text
    (anomalie,) = _evenements("paiements.transaction.anomalie")
    assert (anomalie.donnees["attendu"], anomalie.donnees["confirme"]) == (MONTANT, MONTANT - 100)


def test_un_paiement_refuse_echoue_et_ne_se_reprend_pas(client, caplog):
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="ECHOUE")
    services.verifier("SIMULE", "SIM-0001")
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.ECHOUE

    # Un fournisseur qui se contredit ensuite ne crédite pas en silence : il alerte.
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME")
    with caplog.at_level(logging.ERROR, logger=services.__name__):
        services.verifier("SIMULE", "SIM-0001")
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.ECHOUE
    assert _achats(client) == []
    assert "alors que ECHOUE" in caplog.text


def test_la_base_refuse_deux_transactions_sous_la_meme_reference(client):
    from django.db import IntegrityError, transaction

    _transaction(client)
    with pytest.raises(IntegrityError), transaction.atomic():
        _transaction(client)


# B2 : seul le XOF crédite.

DEVISES_REFUSEES = ["EUR", "USD", "XAF", "GNF", "", "xof", "Xof", " XOF", "XOF ", "XOF\n", "FCFA"]


def _ecritures(client):
    return list(Ecriture.objects.filter(client_id=client.id))


@pytest.mark.parametrize("devise", DEVISES_REFUSEES)
def test_une_devise_autre_que_le_xof_ne_credite_rien_et_alerte(client, caplog, devise):
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise=devise)

    with caplog.at_level(logging.ERROR, logger=services.__name__):
        services.verifier("SIMULE", "SIM-0001")

    transaction_.refresh_from_db()
    # Pas perdu : la transaction garde son état, reprise-able, et l'alerte la nomme.
    assert transaction_.etat == Etat.EN_ATTENTE and transaction_.confirme_le is None
    assert _ecritures(client) == []
    assert credits.solde(client.id) == credits.solde_recalcule(client.id)
    assert credits.solde(client.id).acquis == 0
    assert "devise confirmée autre que le XOF" in caplog.text
    (anomalie,) = _evenements("paiements.transaction.anomalie")
    assert anomalie.donnees["devise"] == devise
    assert anomalie.objet_id == transaction_.id and anomalie.client_id == client.id
    assert _evenements("paiements.transaction.confirmee") == []


def test_une_devise_absente_du_statut_ne_credite_rien(client):
    """Un adaptateur qui ne rend pas la devise ne crédite pas : fermé par défaut."""
    transaction_ = _transaction(client)
    assert fournisseurs.Statut("CONFIRME", MONTANT).devise == ""

    services.appliquer_statut("SIMULE", "SIM-0001", fournisseurs.Statut("CONFIRME", MONTANT))
    services.appliquer_statut(
        "SIMULE", "SIM-0001", fournisseurs.Statut("CONFIRME", MONTANT, devise=None)
    )

    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EN_ATTENTE
    assert _ecritures(client) == []
    assert len(_evenements("paiements.transaction.anomalie")) == 2


def test_la_devise_refusee_est_alertee_avant_le_montant(client, caplog):
    """Un montant faux dans une mauvaise devise : c'est la devise qui est dite."""
    _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT - 100, etat="CONFIRME", devise="EUR")
    with caplog.at_level(logging.ERROR, logger=services.__name__):
        services.verifier("SIMULE", "SIM-0001")
    (anomalie,) = _evenements("paiements.transaction.anomalie")
    assert anomalie.donnees["devise"] == "EUR" and "attendu" not in anomalie.donnees
    assert "montant confirmé différent" not in caplog.text


def test_une_devise_demesuree_est_tronquee_dans_l_alerte(client):
    _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="E" * 500)
    services.verifier("SIMULE", "SIM-0001")
    (anomalie,) = _evenements("paiements.transaction.anomalie")
    assert anomalie.donnees["devise"] == "E" * 10


def test_un_paiement_expire_confirme_en_euro_reste_expire_et_peut_encore_etre_credite(client):
    transaction_ = _transaction(client, etat=Etat.EXPIRE)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="EUR")
    services.verifier("SIMULE", "SIM-0001")
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EXPIRE and _ecritures(client) == []

    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="XOF")
    services.verifier("SIMULE", "SIM-0001")
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME
    assert [a.montant for a in _achats(client)] == [CREDITS]


def test_le_rappel_rejoue_en_euro_ne_credite_jamais_puis_le_xof_credite_une_seule_fois(client):
    """Le rejeu d'un rappel refusé n'écrit rien, qu'on le rejoue deux fois ou dix ;
    la même référence confirmée ensuite en XOF crédite une fois, et le rejeu de ce
    rappel-là n'ajoute rien. La contrainte B1 (un ACHAT par paiement) tient."""
    transaction_ = _transaction(client)
    corps = json.dumps({"donnees": {"fournisseur": "SIMULE", "reference": "SIM-0001"}}).encode()

    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="EUR")
    for _ in range(3):
        _verifier(corps)
    assert _ecritures(client) == []
    assert len(_evenements("paiements.transaction.anomalie")) == 1

    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="XOF")
    for _ in range(3):
        _verifier(corps)
    achats = _achats(client)
    assert [(a.montant, a.reference) for a in achats] == [
        (CREDITS, services.reference_registre(transaction_.id))
    ]
    assert len(_evenements("paiements.transaction.confirmee")) == 1
    assert credits.solde(client.id) == credits.solde_recalcule(client.id)
    assert credits.solde(client.id).acquis == CREDITS


def test_le_xof_exact_credite_en_entiers(client):
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="XOF")
    services.verifier("SIMULE", "SIM-0001")
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME
    (achat,) = _achats(client)
    assert isinstance(achat.montant, int) and achat.montant == CREDITS
    assert _evenements("paiements.transaction.anomalie") == []


def test_une_simulation_ecrite_sans_devise_avant_b2_reste_en_xof(client):
    """Les entrées du simulateur déjà dans Redis n'ont pas de devise : FCFA."""
    _transaction(client)
    client_redis().hset(
        fournisseurs.CLE_SIMULATION.format(reference="SIM-0001"),
        mapping={"etat": "CONFIRME", "montant": MONTANT},
    )
    assert fournisseurs.Simule().statut("SIM-0001").devise == "XOF"
    services.verifier("SIMULE", "SIM-0001")
    assert [a.montant for a in _achats(client)] == [CREDITS]


def test_un_statut_echoue_ne_depend_pas_de_la_devise(client):
    """La devise ne conditionne que le crédit : un refus du fournisseur reste un refus."""
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="ECHOUE", devise="EUR")
    services.verifier("SIMULE", "SIM-0001")
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.ECHOUE and _ecritures(client) == []


def test_un_statut_en_euro_sur_un_paiement_deja_confirme_ne_le_defait_pas(client):
    """Le contrôle de devise ne touche que le crédit à faire : une transaction
    CONFIRME le reste, son ACHAT aussi, et le rappel tardif ne dit rien de plus."""
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="XOF")
    services.verifier("SIMULE", "SIM-0001")
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="EUR")
    services.verifier("SIMULE", "SIM-0001")

    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME
    assert [a.montant for a in _achats(client)] == [CREDITS]
    assert _evenements("paiements.transaction.anomalie") == []


def test_la_relance_de_l_ordonnanceur_ne_credite_pas_une_devise_refusee(client):
    """La relance revérifie les paiements en attente : tant que le fournisseur annonce
    l'euro, rien n'est écrit ; passé le délai, le paiement expire sans crédit."""
    transaction_ = _transaction(client)
    fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise="EUR")
    services.relancer()
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EN_ATTENTE and _ecritures(client) == []

    services.relancer(maintenant=timezone.now() + timedelta(hours=1))
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EXPIRE and _ecritures(client) == []


def test_l_alerte_de_devise_n_est_ecrite_qu_une_fois_par_transaction_et_par_devise(client):
    """La relance revérifie chaque minute : le bruit reste borné à un événement par
    devise annoncée, et un changement de devise est signalé de nouveau."""
    transaction_ = _transaction(client)
    for devise in ("EUR", "EUR", "EUR", "USD", "USD", "EUR"):
        fournisseurs.simuler("SIM-0001", montant=MONTANT, etat="CONFIRME", devise=devise)
        services.verifier("SIMULE", "SIM-0001")
    anomalies = _evenements("paiements.transaction.anomalie")
    assert sorted(a.donnees["devise"] for a in anomalies) == ["EUR", "USD"]
    assert {a.objet_id for a in anomalies} == {transaction_.id}
    assert _ecritures(client) == []
