"""Files, échange et paliers de réessai, T-11.

Contre le vrai RabbitMQ, avec une topologie préfixée propre au test et des
paliers raccourcis : 300, 600, 900, 1200 et 1500 millisecondes.
"""

import asyncio
import time
import uuid

import aio_pika

from apps.core import bus
from apps.core.files import (
    ENTETE_ERREUR,
    ENTETE_FILE,
    ENTETE_PALIER,
    ENTETE_TENTATIVE,
    FILES,
    Topologie,
    declarer,
    echouer,
)

PALIERS_MS = (300, 600, 900, 1_200, 1_500)
TOLERANCE_S = 1.5


DELAI_RESOUMISSION_MS = 400


def _topologie():
    return Topologie(
        prefixe=f"test-{uuid.uuid4().hex[:8]}.",
        paliers_ms=PALIERS_MS,
        delai_resoumission_ms=DELAI_RESOUMISSION_MS,
    )


async def _nettoyer(canal, topologie):
    for base in topologie.files:
        await canal.queue_delete(topologie.nom(base))
        if base.startswith("envoi."):
            await canal.queue_delete(topologie.file_differee(base))
    for palier in range(1, len(topologie.paliers_ms) + 1):
        await canal.queue_delete(topologie.file_palier(palier))
    await canal.exchange_delete(topologie.echange)
    await canal.exchange_delete(topologie.echange_reessai)


async def _attendre(file, delai_s):
    fin = time.monotonic() + delai_s
    while time.monotonic() < fin:
        message = await file.get(fail=False)
        if message is not None:
            return message
        await asyncio.sleep(0.02)
    raise AssertionError(f"aucun message dans {file.name} après {delai_s} s")


async def _pretes(canal, nom) -> int:
    """Les messages prêts dans la file, demandés au courtier. Pas par
    `declare_queue(passive=True)` d'un canal robuste : pour une file qu'il a
    déjà déclarée, il rend l'objet gardé en cache et son compte d'alors, sans
    rien demander (aio-pika, robust_channel.py). C'est ce compte périmé qui
    faisait échouer le test du rebut (CI du 30 novembre)."""
    sous_jacent = await canal.get_underlay_channel()
    return (await sous_jacent.queue_declare(nom, passive=True)).message_count


def _vue_du_courtier(nom) -> str:
    """La file vue par l'API de gestion, pour le message d'un échec."""
    from apps.backoffice.selectors import files_du_courtier

    files = files_du_courtier() or []
    return str(
        [
            {
                cle: file.get(cle)
                for cle in ("messages_ready", "messages_unacknowledged", "messages")
            }
            for file in files
            if file.get("name") == nom
        ]
    )


def test_il_y_a_treize_files_de_trafic():
    assert len(FILES) == 13
    assert len(set(FILES)) == 13


def test_les_files_et_les_paliers_existent_apres_declaration():
    topologie = _topologie()

    async def scenario():
        connexion = await bus.connecter()
        async with connexion:
            canal = await connexion.channel()
            await declarer(canal, topologie)
            await declarer(canal, topologie)  # idempotent
            try:
                verification = await connexion.channel()
                for base in FILES:
                    await verification.declare_queue(topologie.nom(base), passive=True)
                for palier in range(1, 6):
                    await verification.declare_queue(topologie.file_palier(palier), passive=True)
                await verification.declare_exchange(topologie.echange, passive=True)
            finally:
                await _nettoyer(canal, topologie)

    asyncio.run(scenario())


def test_un_message_est_route_vers_la_file_qui_porte_son_nom():
    topologie = _topologie()

    async def scenario():
        connexion = await bus.connecter()
        async with connexion:
            canal = await connexion.channel()
            await declarer(canal, topologie)
            try:
                echange = await canal.get_exchange(topologie.echange)
                cible = topologie.nom("envoi.masse.orange")
                await echange.publish(aio_pika.Message(b"x"), routing_key=cible)
                message = await _attendre(await canal.get_queue(cible), 5)
                await message.ack()
                autre = await canal.get_queue(topologie.nom("envoi.masse.moov"))
                assert await autre.get(fail=False) is None
            finally:
                await _nettoyer(canal, topologie)

    asyncio.run(scenario())


def test_un_message_differe_rejoint_sa_file_d_envoi_apres_l_attente():
    """Un refus temporaire du SMSC : le message passe par la file différée de
    sa file d'envoi, puis y revient, et pas dans une autre."""
    topologie = _topologie()

    async def scenario():
        connexion = await bus.connecter()
        async with connexion:
            canal = await connexion.channel()
            await declarer(canal, topologie)
            try:
                echange = await canal.get_exchange(topologie.echange)
                await echange.publish(
                    aio_pika.Message(b"resoumettre"),
                    routing_key=topologie.file_differee("envoi.masse.moov"),
                )
                cible = await canal.get_queue(topologie.nom("envoi.masse.moov"))
                debut = time.monotonic()
                await asyncio.sleep(DELAI_RESOUMISSION_MS / 2000)
                assert await cible.get(fail=False) is None
                message = await _attendre(cible, DELAI_RESOUMISSION_MS / 1000 + TOLERANCE_S)
                ecart = time.monotonic() - debut
                await message.ack()
                autre = await canal.get_queue(topologie.nom("envoi.masse.orange"))
                assert await autre.get(fail=False) is None
                return message.body, ecart
            finally:
                await _nettoyer(canal, topologie)

    corps, ecart = asyncio.run(scenario())
    assert corps == b"resoumettre"
    assert ecart >= DELAI_RESOUMISSION_MS / 1000 * 0.9


def test_un_message_toujours_en_echec_suit_les_paliers_puis_finit_au_rebut():
    topologie = _topologie()

    async def scenario():
        connexion = await bus.connecter()
        async with connexion:
            canal = await connexion.channel()
            await declarer(canal, topologie)
            try:
                nom_file = topologie.nom("webhooks.sortants")
                file = await canal.get_queue(nom_file)
                echange = await canal.get_exchange(topologie.echange)
                await echange.publish(
                    aio_pika.Message(b"notification", message_id="cle-1"), routing_key=nom_file
                )

                message = await _attendre(file, 5)
                ecarts, destinations = [], []
                for palier_ms in PALIERS_MS:
                    destinations.append(
                        await echouer(canal, message, nom_file, "HTTP 503", topologie)
                    )
                    debut = time.monotonic()
                    message = await _attendre(file, palier_ms / 1000 + TOLERANCE_S)
                    ecarts.append(time.monotonic() - debut)
                # Échec après le dernier palier : le rebut, et plus aucune boucle.
                destinations.append(await echouer(canal, message, nom_file, "HTTP 503", topologie))
                rebut = await _attendre(await canal.get_queue(topologie.rebut), 5)
                await rebut.ack()
                await asyncio.sleep(max(PALIERS_MS) / 1000 + 0.5)
                assert await file.get(fail=False) is None
                return ecarts, destinations, rebut
            finally:
                await _nettoyer(canal, topologie)

    ecarts, destinations, rebut = asyncio.run(scenario())

    assert destinations == [*(topologie.file_palier(n) for n in range(1, 6)), topologie.rebut]
    for ecart, palier_ms in zip(ecarts, PALIERS_MS, strict=True):
        assert palier_ms / 1000 - 0.05 <= ecart < palier_ms / 1000 + TOLERANCE_S
    assert ecarts == sorted(ecarts)
    assert rebut.headers[ENTETE_TENTATIVE] == 6
    assert rebut.headers[ENTETE_FILE].endswith("webhooks.sortants")
    assert rebut.headers[ENTETE_ERREUR] == "HTTP 503"
    assert ENTETE_PALIER not in rebut.headers
    assert rebut.message_id == "cle-1"
    assert rebut.body == b"notification"


def test_le_rebut_se_rejoue_a_blanc_puis_pour_de_bon_vers_la_file_d_origine():
    """Décision C6 : à blanc, rien ne bouge ; avec appliquer, un message dont la
    file d'origine est connue y retourne, compteur de tentatives remis à zéro ;
    un message sans origine connue reste au rebut. Vérifié par relecture du
    rebut, et par le compte demandé au courtier."""
    from apps.core.files import ENTETE_REJEU, rejouer_rebut

    topologie = _topologie()
    origine = topologie.nom("webhooks.sortants")

    def lus(rapport):
        return [(r.message_id, r.rejouable) for r in rapport]

    async def scenario():
        connexion = await bus.connecter()
        async with connexion:
            canal = await connexion.channel()
            await declarer(canal, topologie)
            try:
                for corps, entetes in (
                    (
                        b"a-rejouer",
                        {ENTETE_FILE: origine, ENTETE_TENTATIVE: 6, ENTETE_ERREUR: "503"},
                    ),
                    (b"orphelin", {ENTETE_FILE: "file-inconnue", ENTETE_TENTATIVE: 6}),
                ):
                    await canal.default_exchange.publish(
                        aio_pika.Message(corps, headers=entetes, message_id=corps.decode()),
                        routing_key=topologie.rebut,
                    )
                cible = await canal.declare_queue(origine, passive=True)
                tous = [("a-rejouer", True), ("orphelin", False)]

                # À blanc, deux fois : le second essai relit les mêmes messages.
                assert lus(await rejouer_rebut(connexion, topologie=topologie)) == tous
                relus = await rejouer_rebut(connexion, topologie=topologie)
                assert lus(relus) == tous, _vue_du_courtier(topologie.rebut)
                assert await _pretes(canal, topologie.rebut) == 2, _vue_du_courtier(topologie.rebut)
                assert await cible.get(fail=False) is None

                rejoues = await rejouer_rebut(connexion, appliquer=True, topologie=topologie)
                assert lus(rejoues) == tous
                message = await _attendre(cible, 5)
                assert message.body == b"a-rejouer"
                assert ENTETE_TENTATIVE not in message.headers
                assert message.headers[ENTETE_REJEU] == 1
                assert message.headers[ENTETE_FILE] == origine
                await message.ack()

                # Seul l'orphelin reste au rebut.
                reste = await rejouer_rebut(connexion, topologie=topologie)
                assert lus(reste) == [("orphelin", False)], _vue_du_courtier(topologie.rebut)
                assert await _pretes(canal, topologie.rebut) == 1, _vue_du_courtier(topologie.rebut)
                # La limite borne la lecture.
                assert lus(await rejouer_rebut(connexion, topologie=topologie, limite=0)) == []
            finally:
                await _nettoyer(canal, topologie)

    asyncio.run(scenario())
