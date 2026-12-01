"""Échanges et files RabbitMQ, et paliers de réessai.

Un échange de type sujet, `sms`, et treize files séparées par nature de trafic
et par réseau destinataire (voir l'architecture, « Files, workers et reprise »).
Chaque file est liée à `sms` par son propre nom.

Le réessai se fait sans minuterie applicative. Un message en échec est publié
sur l'échange `sms.reessai`, de type en-têtes, avec pour clé de routage le nom
de sa file d'origine et pour en-tête le palier atteint. Chaque palier est une
file dotée d'une durée de vie, qui renvoie ses messages expirés vers l'échange
par défaut : la clé de routage d'origine les ramène dans leur file. Après le
dernier palier, un nouvel échec envoie le message dans `rebut`, que personne ne
consomme et qu'un humain inspecte. Une fois la cause réparée, `rejouer_rebut`
(commande du même nom) renvoie ces messages dans leur file d'origine.

Chaque file d'envoi a sa file différée, `differe.<file>` : un message refusé
pour un temps par le SMSC (débit dépassé, file pleine) y attend la durée de
vie de la file, puis repart dans sa file d'envoi. C'est la plateforme, et non
Jasmin, qui resoumet : elle garde ainsi le compte exact de ce qui est parti.
"""

from dataclasses import dataclass, field

import aio_pika

OPERATEURS = ("orange", "moov", "telecel")

FILES = (
    *(f"envoi.prioritaire.{operateur}" for operateur in OPERATEURS),
    *(f"envoi.masse.{operateur}" for operateur in OPERATEURS),
    "import.contacts",
    "accuses.entrants",
    "messages.entrants",
    "webhooks.sortants",
    "courriels.sortants",
    "paiements.rappels",
    "rebut",
)

# Files abonnées à des événements du bus (échange `evenements`) : nom de la
# file et motif de clé de routage, ou plusieurs motifs.
ABONNEMENTS = {
    "contacts.operateurs": "journal.accuse.livre",
    "journal.desinscriptions": "telecom.desinscription.recue",
    "contacts.desinscriptions": "journal.desinscription.rapprochee",
    "journal.confirmations": "contacts.desinscription.inscrite",
    # Les événements destinés aux clients, livrés par webhook (T-111).
    "webhooks.evenements": "client.#",
    # Les alertes portées par courriel aux agents d'exploitation (décision C4).
    "backoffice.alertes": ("conformite.fraude.alerte", "credits.rapprochement.ecart"),
    # Un message que le réseau n'a jamais accepté est remboursé s'il a consommé.
    "credits.remboursements": "journal.message.non_accepte",
}

# Une minute, cinq, trente, deux heures, six heures, en millisecondes.
PALIERS_MS = (60_000, 300_000, 1_800_000, 7_200_000, 21_600_000)

# Attente d'un message refusé pour un temps par le SMSC avant sa resoumission.
DELAI_RESOUMISSION_MS = 60_000

# Sans le préfixe x- : RabbitMQ 4 traite les en-têtes x- comme ses propres
# annotations, et un message renvoyé par un palier revenait avec les valeurs de
# sa première publication, si bien que le compteur ne montait jamais.
ENTETE_TENTATIVE = "sms-tentative"
ENTETE_PALIER = "sms-palier"
ENTETE_FILE = "sms-file-origine"
ENTETE_ERREUR = "sms-erreur"
# Nombre de fois qu'un message est sorti du rebut (décision C6).
ENTETE_REJEU = "sms-rejeu"


@dataclass(frozen=True)
class Topologie:
    """Noms et durées, préfixables pour que les tests disposent de la leur."""

    prefixe: str = ""
    paliers_ms: tuple[int, ...] = PALIERS_MS
    files: tuple[str, ...] = field(default=FILES)
    delai_resoumission_ms: int = DELAI_RESOUMISSION_MS

    def nom(self, base: str) -> str:
        return f"{self.prefixe}{base}"

    @property
    def echange(self) -> str:
        return self.nom("sms")

    @property
    def echange_reessai(self) -> str:
        return self.nom("sms.reessai")

    @property
    def rebut(self) -> str:
        return self.nom("rebut")

    def file_palier(self, palier: int) -> str:
        return self.nom(f"reessai.{palier}")

    def file_differee(self, base: str) -> str:
        """La file où un message de la file d'envoi `base` attend sa
        resoumission ; `base` sans le préfixe."""
        return self.nom(f"differe.{base}")


TOPOLOGIE = Topologie()


async def declarer(canal, topologie: Topologie = TOPOLOGIE) -> None:
    """Déclare échanges, files et paliers. Idempotent : à lancer au démarrage."""
    echange = await canal.declare_exchange(
        topologie.echange, aio_pika.ExchangeType.TOPIC, durable=True
    )
    echange_reessai = await canal.declare_exchange(
        topologie.echange_reessai, aio_pika.ExchangeType.HEADERS, durable=True
    )
    for base in topologie.files:
        file = await canal.declare_queue(topologie.nom(base), durable=True)
        if base != "rebut":
            await file.bind(echange, routing_key=topologie.nom(base))
    evenements = await canal.declare_exchange(
        topologie.nom("evenements"), aio_pika.ExchangeType.TOPIC, durable=True
    )
    for base, motifs in ABONNEMENTS.items():
        file = await canal.declare_queue(topologie.nom(base), durable=True)
        for motif in (motifs,) if isinstance(motifs, str) else motifs:
            await file.bind(evenements, routing_key=motif)
    for palier, duree_ms in enumerate(topologie.paliers_ms, start=1):
        file = await canal.declare_queue(
            topologie.file_palier(palier),
            durable=True,
            arguments={"x-message-ttl": duree_ms, "x-dead-letter-exchange": ""},
        )
        await file.bind(echange_reessai, arguments={"x-match": "all", ENTETE_PALIER: palier})
    for base in topologie.files:
        if not base.startswith("envoi."):
            continue
        # La clé de routage d'un message expiré est celle de sa publication,
        # le nom de la file différée : la clé de renvoi le ramène dans sa file.
        differee = await canal.declare_queue(
            topologie.file_differee(base),
            durable=True,
            arguments={
                "x-message-ttl": topologie.delai_resoumission_ms,
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": topologie.nom(base),
            },
        )
        await differee.bind(echange, routing_key=topologie.file_differee(base))


async def echouer(
    canal,
    message: aio_pika.abc.AbstractIncomingMessage,
    file_origine: str,
    erreur: str,
    topologie: Topologie = TOPOLOGIE,
) -> str:
    """Reprogramme un message en échec au palier suivant, ou le met au rebut.

    Le message d'origine n'est acquitté qu'une fois sa copie publiée : une mort
    entre les deux produit au pire un doublon, que l'idempotence absorbe.
    Renvoie le nom de la file où la copie est partie.
    """
    # Les en-têtes x-death et x-first-death / x-last-death appartiennent au
    # courtier, qui les tient à jour lui-même : les recopier fait perdre la copie.
    entetes = {
        cle: valeur
        for cle, valeur in (message.headers or {}).items()
        if cle != "x-death" and not cle.startswith(("x-first-death", "x-last-death"))
    }
    tentative = int(entetes.get(ENTETE_TENTATIVE, 0)) + 1
    entetes |= {ENTETE_TENTATIVE: tentative, ENTETE_FILE: file_origine, ENTETE_ERREUR: erreur}
    au_rebut = tentative > len(topologie.paliers_ms)
    if au_rebut:
        entetes.pop(ENTETE_PALIER, None)
    else:
        entetes[ENTETE_PALIER] = tentative
    copie = aio_pika.Message(
        message.body,
        headers=entetes,
        message_id=message.message_id,
        content_type=message.content_type,
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
    )
    if au_rebut:
        await canal.default_exchange.publish(copie, routing_key=topologie.rebut)
        destination = topologie.rebut
    else:
        echange = await canal.get_exchange(topologie.echange_reessai)
        await echange.publish(copie, routing_key=file_origine)
        destination = topologie.file_palier(tentative)
    await message.ack()
    return destination


@dataclass(frozen=True)
class Rejeu:
    message_id: str | None
    file_origine: str
    erreur: str
    # Vrai si le message est reparti (ou repartirait, à blanc) vers sa file.
    rejouable: bool
    # Numéro de livraison sur le canal de lecture : diagnostic seulement.
    delivery_tag: int | None = None


def files_d_origine(topologie: Topologie = TOPOLOGIE) -> set[str]:
    """Les files dont un message peut venir : trafic et abonnements, rebut exclu."""
    return {topologie.nom(base) for base in (*topologie.files, *ABONNEMENTS) if base != "rebut"}


async def rejouer_rebut(
    connexion,
    *,
    appliquer: bool = False,
    topologie: Topologie = TOPOLOGIE,
    limite: int | None = None,
) -> list[Rejeu]:
    """Renvoie les messages du rebut dans leur file d'origine (décision C6).

    À blanc par défaut : les messages sont lus puis laissés au rebut. Avec
    `appliquer`, chaque message dont la file d'origine est connue y est
    republié par l'échange par défaut, son compteur de tentatives remis à zéro
    (il reparcourt tous les paliers), puis retiré du rebut ; les autres y
    restent. Un consommateur rejoué traite par `traiter_une_fois` ou par un
    état déjà atteint : un message rejoué deux fois n'a pas d'effet double.

    Les lectures passent par un canal ouvert pour l'occasion, qui confirme ses
    publications et qui est fermé à la fin : c'est le courtier qui rend alors
    au rebut tout message lu et non acquitté. Un rejet message par message ne
    revenait pas de façon fiable (CI du 30 novembre). Ce canal est un canal
    simple, pas un canal robuste : une erreur de canal n'est pas masquée par
    une réouverture silencieuse, elle remonte à l'appelant. La lecture va
    jusqu'à ce que le rebut ne rende plus rien, bornée par `limite` : un
    message lu et non acquitté n'est jamais relivré sur le même canal, la
    boucle se termine.
    """
    connues = files_d_origine(topologie)
    rapport = []
    lecture = aio_pika.Channel(connexion, publisher_confirms=True)
    await lecture.initialize()
    try:
        file = await lecture.declare_queue(topologie.rebut, durable=True)
        while limite is None or len(rapport) < limite:
            message = await file.get(fail=False)
            if message is None:
                break
            entetes = dict(message.headers or {})
            origine = str(entetes.get(ENTETE_FILE, ""))
            rejouable = origine in connues
            rapport.append(
                Rejeu(
                    message.message_id,
                    origine,
                    str(entetes.get(ENTETE_ERREUR, "")),
                    rejouable,
                    message.delivery_tag,
                )
            )
            if not (appliquer and rejouable):
                continue
            for cle in (ENTETE_TENTATIVE, ENTETE_PALIER):
                entetes.pop(cle, None)
            entetes[ENTETE_REJEU] = int(entetes.get(ENTETE_REJEU, 0)) + 1
            await lecture.default_exchange.publish(
                aio_pika.Message(
                    message.body,
                    headers=entetes,
                    message_id=message.message_id,
                    content_type=message.content_type,
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                ),
                routing_key=origine,
            )
            # Publication confirmée : le message quitte le rebut.
            await message.ack()
    finally:
        # Une erreur de canal l'a peut-être déjà fermé : elle remonte telle
        # quelle, la fermeture ne la remplace pas.
        if not lecture.is_closed:
            await lecture.close()
    return rapport
