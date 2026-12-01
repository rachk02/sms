"""Courriels par file, sans perte (décision du 1er décembre 2026).

Un courriel est enregistré dans la transaction de l'action qui le décide, et
seul son identifiant passe par la boîte d'envoi et RabbitMQ. Le worker webhook
l'envoie ; une panne du serveur de courriel le renvoie au palier suivant, puis
au rebut, d'où il reste rejouable soixante-douze heures ; son texte est effacé
dès l'envoi.
"""

import asyncio
import json
import time
import uuid
from datetime import timedelta
from smtplib import SMTPDataError, SMTPRecipientsRefused, SMTPServerDisconnected

import aio_pika
import pytest
from django.core import mail
from django.db import ProgrammingError, transaction
from django.utils import timezone

from apps.core import bus, courriels
from apps.core.evenements import traiter_une_fois
from apps.core.files import Topologie, rejouer_rebut
from apps.core.models import Courriel, EvenementSortant

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

CORPS = "Votre lien : https://portail.exemple/reinitialisation/jeton-secret"


def _courriel(courriel_id) -> Courriel:
    return Courriel.objects.using("worker").get(id=courriel_id)


@pytest.fixture
def panne(monkeypatch):
    """Le serveur de courriel refuse les `n` prochains envois."""
    vrai = courriels.send_mail
    restants = {"n": 0}

    def envoyer(*args, **kwargs):
        if restants["n"]:
            restants["n"] -= 1
            raise SMTPServerDisconnected("connexion perdue avec awa@exemple.bf")
        return vrai(*args, **kwargs)

    monkeypatch.setattr(courriels, "send_mail", envoyer)
    return restants


def test_seul_l_identifiant_passe_par_la_boite_d_envoi():
    courriel_id = courriels.envoyer("awa@exemple.bf", "Mot de passe oublié", CORPS)
    (evenement,) = EvenementSortant.objects.using("worker").filter(
        cle_idempotence=f"courriel:{courriel_id}"
    )
    assert evenement.nom.endswith("courriels.sortants") and evenement.echange == "sms"
    assert evenement.donnees == {"courriel_id": courriel_id}
    assert "jeton-secret" not in json.dumps(evenement.donnees)
    assert _courriel(courriel_id).texte == CORPS
    assert mail.outbox == []  # rien ne part avant le worker


def test_le_role_applicatif_ecrit_sans_pouvoir_relire_ni_modifier():
    courriel_id = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    # Ni lecture, ni modification, ni suppression : un refus de droit, pas
    # seulement zéro ligne (core 0048, en plus de la politique de 0047).
    for operation in (
        lambda courriels_vus: courriels_vus.filter(id=courriel_id).exists(),
        lambda courriels_vus: courriels_vus.filter(id=courriel_id).update(texte=""),
        lambda courriels_vus: courriels_vus.filter(id=courriel_id).delete(),
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            with transaction.atomic(using="default"):
                operation(Courriel.objects.using("default"))
    courriel = _courriel(courriel_id)
    assert courriel.etat == Courriel.Etat.EN_ATTENTE and courriel.texte == CORPS


def test_une_action_annulee_n_enregistre_ni_courriel_ni_evenement():
    with pytest.raises(RuntimeError), transaction.atomic():
        courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
        raise RuntimeError("action annulée")
    assert Courriel.objects.using("worker").count() == 0
    assert (
        not EvenementSortant.objects.using("worker")
        .filter(cle_idempotence__startswith="courriel:")
        .exists()
    )


def test_l_envoi_efface_le_texte_et_un_rejeu_ne_renvoie_rien():
    courriel_id = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    assert courriels.expedier(courriel_id, using="worker")
    (envoye,) = mail.outbox
    assert envoye.to == ["awa@exemple.bf"] and envoye.body == CORPS
    courriel = _courriel(courriel_id)
    assert courriel.etat == Courriel.Etat.ENVOYE and courriel.texte == ""
    assert courriel.envoye_le and courriel.efface_le
    assert not courriels.expedier(courriel_id, using="worker")
    assert len(mail.outbox) == 1


def test_une_panne_laisse_le_courriel_en_attente_et_le_palier_suivant_l_envoie(panne):
    courriel_id = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    panne["n"] = 1
    cle = f"courriel:{courriel_id}"

    def passage():
        return traiter_une_fois(
            courriels.FILE,
            cle,
            lambda: courriels.expedier(courriel_id, using="worker"),
            using="worker",
        )

    with pytest.raises(SMTPServerDisconnected):
        passage()
    courriel = _courriel(courriel_id)
    assert courriel.etat == Courriel.Etat.EN_ATTENTE and courriel.texte == CORPS
    # La clé n'est pas marquée traitée : le palier suivant n'est pas un doublon.
    assert passage()
    assert len(mail.outbox) == 1 and _courriel(courriel_id).etat == Courriel.Etat.ENVOYE


def test_un_courriel_abandonne_se_rejoue_puis_son_texte_s_efface(caplog):
    rejoue = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    perdu = courriels.envoyer("moussa@exemple.bf", "Invitation", CORPS)
    for courriel_id in (rejoue, perdu):
        courriels.abandonner(courriel_id, "SMTPServerDisconnected", using="worker")
    assert _courriel(rejoue).etat == Courriel.Etat.ABANDONNE
    assert _courriel(rejoue).derniere_erreur == "SMTPServerDisconnected"

    # Rejoué avant les soixante-douze heures, il part.
    assert courriels.expedier(rejoue, using="worker")
    assert _courriel(rejoue).etat == Courriel.Etat.ENVOYE

    # Avant le délai, le texte de l'abandonné reste ; après, il est effacé.
    assert courriels.effacer(timezone.now() + timedelta(hours=71), using="worker") == 0
    assert _courriel(perdu).texte == CORPS
    assert courriels.effacer(timezone.now() + timedelta(hours=73), using="worker") == 1
    courriel = _courriel(perdu)
    assert courriel.texte == "" and courriel.efface_le and courriel.etat == Courriel.Etat.ABANDONNE

    # Un rejeu après l'effacement ne fait rien, sans erreur, et le dit.
    assert not courriels.expedier(perdu, using="worker")
    assert "effacé avant son envoi" in caplog.text
    assert len(mail.outbox) == 1


def test_l_effacement_reprend_un_texte_reste_sur_un_courriel_envoye():
    courriel_id = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    Courriel.objects.using("worker").filter(id=courriel_id).update(
        etat=Courriel.Etat.ENVOYE, envoye_le=timezone.now()
    )
    assert courriels.effacer(using="worker") == 1
    assert _courriel(courriel_id).texte == ""


def test_la_nature_de_l_erreur_ne_cite_jamais_l_adresse():
    refus = SMTPRecipientsRefused({"awa@exemple.bf": (550, b"inconnu awa@exemple.bf")})
    assert courriels.nature_de_l_erreur(refus) == "SMTPRecipientsRefused"
    assert courriels.nature_de_l_erreur(SMTPDataError(554, b"refus")) == "SMTPDataError 554"
    assert "@" not in courriels.nature_de_l_erreur(SMTPServerDisconnected("awa@exemple.bf"))


# Le worker webhook, contre le vrai RabbitMQ, avec des paliers raccourcis.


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


async def _attendre_etat(courriel_id, etat, delai_s=15):
    from asgiref.sync import sync_to_async

    fin = time.monotonic() + delai_s
    while time.monotonic() < fin:
        if await sync_to_async(lambda: _courriel(courriel_id).etat)() == etat:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"courriel {courriel_id} jamais {etat}")


def _scenario_worker(topologie, courriel_id, suite):
    from workers.webhook import WorkerWebhook

    worker = WorkerWebhook(topologie)

    async def scenario():
        execution = asyncio.create_task(worker.executer(installer_signaux=False))
        await asyncio.wait_for(worker.pret.wait(), 60)
        connexion = await bus.connecter()
        try:
            async with connexion:
                canal = await connexion.channel()
                echange = await canal.get_exchange(topologie.echange)
                await echange.publish(
                    aio_pika.Message(
                        json.dumps({"donnees": {"courriel_id": courriel_id}}).encode(),
                        message_id=f"courriel:{courriel_id}",
                    ),
                    routing_key=topologie.nom(courriels.FILE),
                )
                await suite(connexion)
        finally:
            worker.arret.set()
            await asyncio.wait_for(execution, 30)

    try:
        asyncio.run(scenario())
    finally:
        asyncio.run(_nettoyer(topologie))


def test_le_worker_envoie_apres_une_panne_passagere(en_tant_que_worker, panne):
    courriel_id = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    panne["n"] = 2

    async def suite(connexion):
        await _attendre_etat(courriel_id, Courriel.Etat.ENVOYE)

    _scenario_worker(_topologie(), courriel_id, suite)
    assert panne["n"] == 0
    assert [m.to for m in mail.outbox] == [["awa@exemple.bf"]]


def test_le_worker_abandonne_au_rebut_et_le_rejeu_envoie(en_tant_que_worker, panne):
    courriel_id = courriels.envoyer("awa@exemple.bf", "Invitation", CORPS)
    panne["n"] = 6  # le premier passage et les cinq paliers
    topologie = _topologie()

    async def suite(connexion):
        await _attendre_etat(courriel_id, Courriel.Etat.ABANDONNE)
        assert mail.outbox == []
        rapport = await rejouer_rebut(connexion, appliquer=True, topologie=topologie)
        assert [(r.message_id, r.rejouable) for r in rapport] == [(f"courriel:{courriel_id}", True)]
        await _attendre_etat(courriel_id, Courriel.Etat.ENVOYE)

    _scenario_worker(topologie, courriel_id, suite)
    assert [m.to for m in mail.outbox] == [["awa@exemple.bf"]]
    assert _courriel(courriel_id).texte == ""
