"""Worker d'envoi : choix du connecteur, débit, soumission, suite donnée aux échecs.

Des groupes distincts en exploitation (T-63) : un groupe sur les files
prioritaires, pour qu'un code à usage unique ne passe jamais derrière une
campagne, et un groupe de masse par réseau. SMS_FILES_ENVOI choisit les files
d'un processus ; SMS_PREFETCH_ENVOI son nombre de messages en cours, à aligner
sur le débit accordé par l'opérateur. Chaque soumission retient d'abord un
créneau de débit du connecteur (`telecom.debit`), partagé par tous les
processus, et l'attend juste avant l'appel à la passerelle.

Chaque message de file porte l'identifiant et la date de réception du message
au journal. La soumission passe par `journal.services.soumettre`, qui ne soumet
jamais deux fois : une relivraison par le courtier est sans danger.
"""

import json
import os
import time

from apps.core.files import FILES

from .base import Worker, journal, lancer


class WorkerEnvoi(Worker):
    nom = "envoi"
    prefetch = 10
    files = tuple(
        os.environ.get("SMS_FILES_ENVOI", "").split(",")
        if os.environ.get("SMS_FILES_ENVOI")
        else [f for f in FILES if f.startswith("envoi.")]
    )

    def __init__(self, topologie=None, files=None, prefetch=None):
        super().__init__(topologie)
        if files is not None:
            self.files = tuple(files)
        self.prefetch = prefetch or int(os.environ.get("SMS_PREFETCH_ENVOI", self.prefetch))
        self.passerelles = {}
        self.versions = {}

    def _passerelle(self, connecteur):
        from apps.telecom.passerelles import passerelle_pour

        # Refaite quand le connecteur a été modifié au back-office (T-97) :
        # hôte, identifiants ou réglages pris en compte sans redémarrage.
        # Refaite aussi quand elle se dit indisponible : un seul délai dépassé
        # chez Jasmin la marque déconnectée, et sans cela elle refuserait toutes
        # les soumissions suivantes de ce processus avant même de tenter l'appel,
        # chacune finissant au sort inconnu (relecture de sécurité E).
        passerelle = self.passerelles.get(connecteur.id)
        if (
            passerelle is None
            or self.versions.get(connecteur.id) != connecteur.modifie_le
            or not passerelle.disponible
        ):
            passerelle = passerelle_pour(connecteur)
            self.passerelles[connecteur.id] = passerelle
            self.versions[connecteur.id] = connecteur.modifie_le
        return passerelle

    def _soumettre(self, donnees: dict, avec_creneau: bool = False) -> None:
        """Soumet le message de file. Avec le créneau de débit, le créneau est
        retenu et attendu juste avant l'appel à la passerelle, dans le fil qui
        soumet : deux soumissions d'un même processus ne se rapprochent jamais
        à moins de 1/débit. Un message déjà soumis (relivraison) ne retient
        aucun créneau."""
        from django.utils.dateparse import parse_datetime

        from apps.core.etats import Etat
        from apps.journal.models import Evenement, Message
        from apps.journal.services import retenir, soumettre
        from apps.telecom import debit
        from apps.telecom.services import connecteur_pour

        message = retenir(
            Message.objects.get(
                id=donnees["message_id"], date_reception=parse_datetime(donnees["date_reception"])
            )
        )
        if message.etat in (Etat.EN_ATTENTE, Etat.ANNULE):
            # Retenu (campagne en pause) ou annulé : ni créneau ni soumission.
            return
        connecteur = connecteur_pour(message.operateur)
        if connecteur is None:
            raise LookupError(f"aucune liaison active pour {message.operateur}")
        a_soumettre = message.etat in (Etat.RECU, Etat.EN_FILE)
        if avec_creneau and a_soumettre and message.soumission_debutee_le is None:
            time.sleep(debit.creneau(connecteur))
        self._solder(
            soumettre(message, self._passerelle(connecteur), source=Evenement.Source.WORKER)
        )

    @staticmethod
    def _solder(message) -> None:
        """Consommation à la soumission, ou libération d'un refus. Idempotent :
        une relivraison après une soumission déjà faite ne consomme pas deux fois.
        Un message de campagne non soumis ne coûte rien et ne touche pas à la
        réservation de sa campagne, qui peut déjà être close (T-64).

        Un envoi unitaire non soumis ne rend sa réservation que s'il est fini
        (rejeté, annulé). Resté en file au sort inconnu, il est peut-être chez
        l'opérateur : sa réservation reste active tant qu'un accusé pourrait
        arriver, puis l'ordonnanceur la rend (`liberer_sorts_inconnus`,
        relecture de sécurité E).

        Le message est relu sous son verrou, celui que prend l'application d'un
        accusé : un refus du SMSC appliqué entre la soumission et ce règlement
        est vu ici, et le message, que le réseau n'a pas accepté, ne consomme
        rien. Appliqué après, il trouve la consommation écrite, et
        l'événement qu'il publie la fait rembourser (`credits.rembourser_message`)."""
        from django.db import transaction

        from apps.core.etats import ETATS_TERMINAUX
        from apps.credits.services import SansReservation, solder_message
        from apps.journal.models import Message
        from apps.journal.services import refuse_a_la_soumission

        if message.nature != Message.Nature.CLIENT:
            # Obligation de la plateforme (T-71) ou code de vérification d'un
            # numéro de test : ni réservation ni registre.
            return
        with transaction.atomic():
            message = Message.objects.select_for_update().get(
                id=message.id, date_reception=message.date_reception
            )
            if message.campagne_id and message.date_soumission is None:
                return
            if message.date_soumission is None and message.etat not in ETATS_TERMINAUX:
                return
            soumis = message.date_soumission is not None and not refuse_a_la_soumission(message)
            if message.campagne_id and not soumis:
                return  # refusé : rien à consommer, la réservation de la campagne attend sa fin
            try:
                solder_message(
                    client_id=message.client_id,
                    message_id=message.id,
                    campagne_id=message.campagne_id,
                    montant=message.cout_total,
                    soumis=soumis,
                )
            except SansReservation:
                journal.warning("Message %s envoyé sans réservation de crédit.", message.id)

    async def traiter(self, message, canal, file_origine: str) -> None:
        from asgiref.sync import sync_to_async

        from apps.core.files import echouer
        from apps.telecom.passerelles import PasserelleIndisponible, SoumissionRejetee

        corps = json.loads(message.body)
        donnees = corps.get("donnees", corps)
        try:
            await sync_to_async(self._soumettre)(donnees, avec_creneau=True)
        except (PasserelleIndisponible, LookupError) as erreur:
            # Liaison indisponible : le message attend le palier suivant.
            journal.warning("Envoi différé de %s : %s", donnees.get("message_id"), erreur)
            await echouer(canal, message, file_origine, str(erreur)[:200], self.topologie)
            return
        except SoumissionRejetee as rejet:
            await sync_to_async(self._rejeter)(donnees, rejet)
        except Exception as erreur:
            journal.exception("Envoi en échec : %s", donnees.get("message_id"))
            await echouer(canal, message, file_origine, repr(erreur)[:200], self.topologie)
            return
        await message.ack()

    @staticmethod
    def _rejeter(donnees: dict, rejet) -> None:
        from django.db import transaction
        from django.utils.dateparse import parse_datetime

        from apps.core.etats import Etat
        from apps.journal.models import Evenement, Message
        from apps.journal.services import changer_etat

        with transaction.atomic():
            courant = Message.objects.select_for_update().get(
                id=donnees["message_id"], date_reception=parse_datetime(donnees["date_reception"])
            )
            changer_etat(
                courant,
                Etat.REJETE,
                source=Evenement.Source.WORKER,
                details={"code": rejet.code, "motif": rejet.motif},
                motif_echec=f"{rejet.code} {rejet.motif}"[:100],
            )
        WorkerEnvoi._solder(courant)


if __name__ == "__main__":
    lancer(WorkerEnvoi)
