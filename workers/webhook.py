"""Worker webhook : livraison signée des événements destinés aux clients (T-111).

`webhooks.evenements` reçoit les événements `client.*` du bus ; chacun est
réparti, une fois, en une livraison par point de réception abonné
(`apps.api.webhooks.repartir`). `webhooks.sortants` reçoit un ordre par
livraison ; chaque tentative passe par `apps.api.webhooks.livrer`. Un échec
renvoie l'ordre au palier de réessai suivant ; après le dernier, l'ordre part
au rebut et la livraison est marquée abandonnée, visible du client.

`backoffice.alertes` reçoit les alertes anti-fraude et les écarts du
rapprochement ; chacun est porté une fois par courriel aux agents
d'exploitation actifs (`apps.backoffice.alertes.prevenir`, décision C4).

`courriels.sortants` reçoit l'identifiant de chaque courriel enregistré par
`apps.core.courriels.envoyer` ; il est envoyé une fois (`expedier`). Un serveur
de courriel en panne renvoie l'ordre au palier suivant ; après le dernier, au
rebut, le courriel est marqué abandonné et reste rejouable soixante-douze
heures. Seuls l'identifiant et la nature de l'erreur sont journalisés.
"""

import json

from .base import Worker, journal, lancer


def _repartir(message) -> None:
    from apps.api.webhooks import repartir
    from apps.core.evenements import traiter_une_fois

    evenement = json.loads(message.body)
    traiter_une_fois(
        "webhooks.evenements",
        message.message_id or evenement["cle_idempotence"],
        lambda: repartir(evenement),
    )


def _prevenir(message) -> None:
    from apps.backoffice.alertes import FILE, prevenir
    from apps.core.evenements import traiter_une_fois

    evenement = json.loads(message.body)
    traiter_une_fois(
        FILE,
        message.message_id or evenement["cle_idempotence"],
        lambda: prevenir(evenement),
    )


def _courriel_id(message) -> str:
    evenement = json.loads(message.body)
    return evenement.get("donnees", evenement)["courriel_id"]


def _expedier(message, courriel_id: str) -> None:
    from apps.core.courriels import FILE, expedier
    from apps.core.evenements import traiter_une_fois

    traiter_une_fois(
        FILE, message.message_id or f"courriel:{courriel_id}", lambda: expedier(courriel_id)
    )


def _livraison(message) -> str:
    evenement = json.loads(message.body)
    return evenement.get("donnees", evenement)["livraison_id"]


class WorkerWebhook(Worker):
    nom = "webhook"
    files = ("webhooks.evenements", "webhooks.sortants", "courriels.sortants", "backoffice.alertes")
    prefetch = 10

    async def traiter(self, message, canal, file_origine: str) -> None:
        from asgiref.sync import sync_to_async

        from apps.api.webhooks import LivraisonEchouee, abandonner, livrer
        from apps.core.files import echouer

        if file_origine == self.topologie.nom("courriels.sortants"):
            await self._courriel(message, canal, file_origine)
            return
        try:
            if file_origine == self.topologie.nom("webhooks.evenements"):
                await sync_to_async(_repartir)(message)
            elif file_origine == self.topologie.nom("backoffice.alertes"):
                await sync_to_async(_prevenir)(message)
            else:
                await sync_to_async(livrer)(_livraison(message))
        except Exception as erreur:
            if not isinstance(erreur, LivraisonEchouee):
                journal.exception("Webhook non traité : %s", message.message_id)
            destination = await echouer(
                canal, message, file_origine, repr(erreur)[:200], self.topologie
            )
            if destination == self.topologie.rebut and file_origine == self.topologie.nom(
                "webhooks.sortants"
            ):
                try:
                    await sync_to_async(abandonner)(
                        _livraison(message), "toutes les tentatives ont échoué"
                    )
                except Exception:
                    journal.exception("Livraison au rebut non marquée : %s", message.message_id)
            return
        await message.ack()

    async def _courriel(self, message, canal, file_origine: str) -> None:
        from asgiref.sync import sync_to_async

        from apps.core import courriels
        from apps.core.files import echouer

        courriel_id = _courriel_id(message)
        try:
            await sync_to_async(_expedier)(message, courriel_id)
        except Exception as erreur:
            # Ni trace ni message d'erreur complet : ils peuvent citer l'adresse.
            nature = courriels.nature_de_l_erreur(erreur)
            journal.warning("Courriel %s non envoyé : %s.", courriel_id, nature)
            destination = await echouer(canal, message, file_origine, nature, self.topologie)
            if destination == self.topologie.rebut:
                try:
                    await sync_to_async(courriels.abandonner)(courriel_id, nature)
                except Exception:
                    journal.exception("Courriel au rebut non marqué : %s", courriel_id)
            return
        await message.ack()


if __name__ == "__main__":
    lancer(WorkerWebhook)
