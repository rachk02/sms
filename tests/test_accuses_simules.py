"""Accusés des liaisons simulées relevés par le worker d'envoi.

Une liaison simulée garde ses accusés en mémoire : sans relevé, un message
soumis par elle restait SOUMIS. Le worker d'envoi les dépose dans la file des
accusés par la boîte d'envoi, avec la clé du point d'entrée des rappels de
Jasmin. Contre le vrai RabbitMQ, avec une topologie propre au test.
"""

import asyncio
import json
import logging
import uuid

import aio_pika
import pytest
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import connections

from apps.comptes.models import Client
from apps.comptes.services import creer_client
from apps.core import bus
from apps.core.etats import Etat
from apps.core.files import Topologie
from apps.core.models import EvenementSortant
from apps.journal.models import Evenement, Message
from apps.journal.services import enregistrer_message
from apps.telecom import accuses, correlation
from apps.telecom.jasmin import Jasmin
from apps.telecom.models import Connecteur, Operateur
from apps.telecom.passerelles import Simulateur, SortSoumission, Soumission
from workers.accuses import WorkerAccuses
from workers.envoi import RELEVE_S, WorkerEnvoi

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

DEMARRAGE_MAX_S = 60


def _topologie():
    return Topologie(prefixe=f"test-{uuid.uuid4().hex[:8]}.", paliers_ms=(200,) * 5)


async def _nettoyer(topologie):
    connexion = await bus.connecter()
    async with connexion:
        canal = await connexion.channel()
        for base in topologie.files:
            await canal.queue_delete(topologie.nom(base))
        for palier in range(1, len(topologie.paliers_ms) + 1):
            await canal.queue_delete(topologie.file_palier(palier))
        await canal.exchange_delete(topologie.echange)
        await canal.exchange_delete(topologie.echange_reessai)


@pytest.fixture
def client(en_tant_que_worker):
    return creer_client(
        raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )


def _connecteur(**parametres):
    return Connecteur.objects.create(
        nom=f"simule-{uuid.uuid4().hex[:6]}",
        operateur=Operateur.ORANGE,
        type=Connecteur.Type.SIMULE,
        etat_liaison=Connecteur.EtatLiaison.CONNECTE,
        parametres=parametres,
    )


def _message(client):
    return enregistrer_message(
        client=client,
        numero_normalise="+22670123456",
        operateur="ORANGE",
        expediteur_libelle=settings.SMS_NUMERO_COURT,
        texte="Bonjour",
        cout_unitaire=10,
    )


def _soumission():
    return Soumission(numero="+22670123456", texte="Bonjour", expediteur="36000")


def _accuses_publies(topologie) -> list[EvenementSortant]:
    return list(EvenementSortant.objects.filter(nom=topologie.nom(accuses.FILE)))


def test_un_message_soumis_par_une_liaison_simulee_passe_livre_par_le_worker_des_accuses(
    client,
):
    topologie = _topologie()
    _connecteur(delai_accuse_s=0, taux_echec=0)
    message = _message(client)
    envoi = WorkerEnvoi(topologie, files=["envoi.prioritaire.orange"])
    accuses_worker = WorkerAccuses(topologie)
    corps = json.dumps(
        {
            "donnees": {
                "message_id": str(message.id),
                "date_reception": message.date_reception.isoformat(),
            }
        }
    ).encode()

    def etat():
        return Message.objects.get(id=message.id).etat

    etats_vus = []

    async def scenario():
        executions = [
            asyncio.create_task(envoi.executer(installer_signaux=False)),
            asyncio.create_task(accuses_worker.executer(installer_signaux=False)),
        ]
        await asyncio.wait_for(envoi.pret.wait(), DEMARRAGE_MAX_S)
        await asyncio.wait_for(accuses_worker.pret.wait(), DEMARRAGE_MAX_S)
        connexion = await bus.connecter()
        async with connexion:
            canal = await connexion.channel()
            echange = await canal.get_exchange(topologie.echange)
            await echange.publish(
                aio_pika.Message(corps), routing_key=topologie.nom("envoi.prioritaire.orange")
            )
            for _ in range(150):
                # Le relais de l'ordonnanceur : l'accusé arrive dans la boîte
                # d'envoi après la soumission, il faut relayer à chaque tour.
                await bus.relayer(canal)
                courant = await sync_to_async(etat)()
                if not etats_vus or etats_vus[-1] != courant:
                    etats_vus.append(courant)
                if courant == Etat.LIVRE:
                    break
                await asyncio.sleep(0.2)
        envoi.arret.set()
        accuses_worker.arret.set()
        await asyncio.wait_for(asyncio.gather(*executions), 20)

    try:
        asyncio.run(scenario())
    finally:
        asyncio.run(_nettoyer(topologie))
        message.refresh_from_db()
        if message.reference_smsc:
            correlation._redis().delete(
                correlation.cle_redis(message.connecteur_id, message.reference_smsc)
            )

    assert message.etat == Etat.LIVRE, etats_vus
    historique = set(Evenement.objects.filter(message_id=message.id).values_list("etat", flat=True))
    assert {Etat.SOUMIS, Etat.LIVRE} <= historique
    (publie,) = _accuses_publies(topologie)
    assert publie.echange == topologie.echange
    assert publie.cle_idempotence == (
        f"accuse:{message.connecteur_id}:{message.reference_smsc}:{Etat.LIVRE}"
    )


def test_un_accuse_releve_deux_fois_n_est_depose_qu_une_fois(client):
    topologie = _topologie()
    worker = WorkerEnvoi(topologie, files=[])
    passerelle = worker._passerelle(_connecteur(delai_accuse_s=0))
    assert isinstance(passerelle, Simulateur)
    reference = passerelle.soumettre(_soumission())
    dus = passerelle.accuses_dus()
    passerelle.remettre(dus)

    assert worker.relever_accuses() == 1
    passerelle.remettre(dus)  # le même accusé, relevé une seconde fois
    assert worker.relever_accuses() == 1

    (publie,) = _accuses_publies(topologie)
    assert publie.cle_idempotence == f"accuse:{passerelle.connecteur.id}:{reference}:{Etat.LIVRE}"
    relu = accuses.depuis_json(json.dumps(publie.donnees).encode())
    assert (relu.reference_smsc, relu.libelle_operateur, relu.etat) == (
        reference,
        "DELIVRD",
        Etat.LIVRE,
    )
    # L'application au journal, une seule fois pour un accusé rejoué, est
    # prouvée par les tests d'`appliquer_accuse` (test_transitions, test_correlation).


def test_une_liaison_jasmin_n_est_pas_relevee(client):
    topologie = _topologie()
    worker = WorkerEnvoi(topologie, files=[])
    connecteur = Connecteur.objects.create(
        nom=f"jasmin-{uuid.uuid4().hex[:6]}",
        operateur=Operateur.ORANGE,
        type=Connecteur.Type.SMPP,
        etat_liaison=Connecteur.EtatLiaison.CONNECTE,
    )
    passerelle = Jasmin(connecteur, url="http://127.0.0.1:9")

    def interdit(maintenant=None):
        raise AssertionError("le relevé ne touche pas une liaison Jasmin")

    passerelle.accuses_dus = interdit
    worker.passerelles[connecteur.id] = passerelle
    assert worker.relever_accuses() == 0
    assert not _accuses_publies(topologie)


def test_une_passerelle_simulee_refaite_garde_ses_accuses_jusqu_au_releve(client):
    topologie = _topologie()
    worker = WorkerEnvoi(topologie, files=[])
    connecteur = _connecteur(delai_accuse_s=0)
    ancienne = worker._passerelle(connecteur)
    reference = ancienne.soumettre(_soumission())

    # Le connecteur modifié au back-office : la passerelle est refaite.
    connecteur.debit_max += 1
    connecteur.save()
    nouvelle = worker._passerelle(connecteur)
    assert nouvelle is not ancienne and worker.retirees == [ancienne]

    assert worker.relever_accuses() == 1
    (publie,) = _accuses_publies(topologie)
    assert publie.donnees["reference_smsc"] == reference
    assert worker.retirees == []


def test_un_releve_qui_echoue_remet_les_accuses_en_attente(client, monkeypatch):
    topologie = _topologie()
    worker = WorkerEnvoi(topologie, files=[])
    passerelle = worker._passerelle(_connecteur(delai_accuse_s=0))
    soumission = _soumission()
    reference = passerelle.soumettre(soumission)

    def boite_indisponible(*args, **kwargs):
        raise RuntimeError("boîte d'envoi indisponible")

    monkeypatch.setattr("apps.core.evenements.publier", boite_indisponible)
    with pytest.raises(RuntimeError):
        worker.relever_accuses()
    assert passerelle.accuses_en_attente() == 1
    assert passerelle.statut(soumission, reference).sort == SortSoumission.ACCEPTEE
    assert not _accuses_publies(topologie)

    monkeypatch.undo()
    assert worker.relever_accuses() == 1
    assert passerelle.accuses_en_attente() == 0
    assert passerelle.statut(soumission, reference).sort == SortSoumission.TERMINEE


def test_a_l_arret_les_accuses_dus_partent_et_les_autres_sont_comptes_perdus(client, caplog):
    topologie = _topologie()
    worker = WorkerEnvoi(topologie, files=[])
    immediat = worker._passerelle(_connecteur(delai_accuse_s=0))
    lent = worker._passerelle(_connecteur(delai_accuse_s=3600))
    immediat.soumettre(_soumission())
    lent.soumettre(_soumission())

    async def arreter():
        await worker.avant_fermeture()
        await sync_to_async(connections.close_all)()

    with caplog.at_level(logging.WARNING, logger="workers"):
        asyncio.run(arreter())

    assert len(_accuses_publies(topologie)) == 1
    assert lent.accuses_en_attente() == 1
    assert "1 accusé(s) simulé(s) pas encore dû(s), perdu(s) à l'arrêt" in caplog.text


def test_le_releve_tourne_chaque_seconde_a_cote_de_la_consommation():
    worker = WorkerEnvoi(_topologie(), files=[])
    taches = worker.taches_annexes()
    try:
        assert [t.cr_code.co_name for t in taches] == ["_relever_en_boucle"]
    finally:
        for tache in taches:
            tache.close()
    assert RELEVE_S == 1.0
