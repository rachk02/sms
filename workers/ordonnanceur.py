"""Ordonnanceur : relais des événements, partitions à venir, puis au fil des lots
les envois programmés, les campagnes en attente de fenêtre et les rapprochements.

Un seul exemplaire actif. Le verrou consultatif PostgreSQL pris au démarrage
l'assure : un second exemplaire échoue à le prendre et reste en veille, prêt à
reprendre si le premier meurt, sa session et donc son verrou disparaissant avec
lui.
"""

import asyncio
import time
from datetime import timedelta

from .base import Worker, arreter_battement, battre, installer_arret, journal, lancer

CLE_VERROU = 72_016_001


def prendre_verrou(using: str = "default") -> bool:
    from django.db import connections

    with connections[using].cursor() as curseur:
        curseur.execute("SELECT pg_try_advisory_lock(%s)", [CLE_VERROU])
        return curseur.fetchone()[0]


def constater_sans_accuse(maintenant=None, lots_max: int = 20) -> int:
    """Constate les messages restés sans accusé, lot par lot, jusqu'à épuisement
    ou `lots_max` lots : le passage suivant reprend le reste. Renvoie le nombre
    de messages constatés."""
    from apps.journal import services

    total = 0
    for _ in range(lots_max):
        lot = services.constater_sans_accuse(maintenant)
        total += len(lot)
        if len(lot) < services.TAILLE_SANS_ACCUSE:
            break
    if total:
        journal.info("%s messages passés sans accusé.", total)
    return total


# Envois hors campagne réglés à la livraison dont le message a atteint un état
# final : la réservation propre au message est encore active. Lecture par la clé
# exacte du message, date de réception comprise.
UNITAIRES_A_SOLDER = """
SELECT r.client_id, r.message_id, m.cout_total, m.etat
FROM credits_reservation AS r
JOIN journal_message AS m ON m.id = r.message_id AND m.date_reception = r.message_date_reception
WHERE r.etat = 'ACTIVE' AND r.mode = 'LIVRAISON' AND r.message_id IS NOT NULL
  AND m.etat = ANY(%s)
ORDER BY r.cree_le
LIMIT %s
"""


def solder_envois_unitaires(taille: int = 500) -> int:
    """Règle les envois hors campagne réglés à la livraison qui ont leur état
    final. Le pont entre le journal et les crédits, qui ne s'importent pas l'un
    l'autre. Renvoie le nombre d'envois réglés."""
    from django.db import connection

    from apps.core.etats import ETATS_TERMINAUX
    from apps.credits.services import solder_final

    with connection.cursor() as curseur:
        curseur.execute(UNITAIRES_A_SOLDER, [sorted(ETATS_TERMINAUX), taille])
        lignes = curseur.fetchall()
    for client_id, message_id, cout, etat in lignes:
        solder_final(client_id=client_id, message_id=message_id, montant=cout, etat=etat)
    return len(lignes)


# Envois hors campagne restés en file au sort inconnu (soumission interrompue,
# passerelle incapable d'en dire le sort) : leur réservation est gardée tant
# qu'un accusé pourrait encore arriver, puis rendue. Lecture par la clé exacte
# du message, date de réception comprise, bornée des deux côtés (charte : pas
# de lecture de journal_message sans plage de dates).
SORTS_INCONNUS_A_LIBERER = """
SELECT r.id, r.client_id, r.message_id
FROM credits_reservation AS r
JOIN journal_message AS m ON m.id = r.message_id AND m.date_reception = r.message_date_reception
WHERE r.etat = 'ACTIVE' AND r.message_id IS NOT NULL
  AND r.message_date_reception >= %(plancher)s AND r.message_date_reception < %(limite)s
  AND m.date_reception >= %(plancher)s AND m.date_reception < %(limite)s
  AND m.etat = %(etat)s AND m.motif_echec = %(motif)s AND m.date_soumission IS NULL
  AND m.soumission_debutee_le < %(limite)s
ORDER BY r.cree_le
LIMIT %(taille)s
"""
# Profondeur de rattrapage sous la limite : couvre un ordonnanceur arrêté
# jusqu'à un mois. Un message plus ancien n'est plus lu ; sa réservation se
# rend à la main par l'exploitation (registre : docs/a-confirmer.md).
RATTRAPAGE_SORTS_INCONNUS = timedelta(days=30)


def liberer_sorts_inconnus(maintenant=None, taille: int = 500) -> int:
    """Rend la réservation d'un envoi unitaire resté au sort inconnu au-delà de
    la validité de la corrélation (72 heures et la marge) : aucun accusé ne
    peut plus le rattacher, et le client ne paie pas ce qu'aucun accusé ne
    prouve (décision du 29 septembre 2026). Le message reste en file, motif
    posé, pour l'exploitation. Renvoie le nombre de réservations rendues."""
    from django.db import connection
    from django.utils import timezone

    from apps.core.etats import Etat
    from apps.credits.services import liberer
    from apps.journal.services import MOTIF_SORT_INCONNU
    from apps.telecom.correlation import validite

    limite = (maintenant or timezone.now()) - validite()
    with connection.cursor() as curseur:
        curseur.execute(
            SORTS_INCONNUS_A_LIBERER,
            {
                "plancher": limite - RATTRAPAGE_SORTS_INCONNUS,
                "limite": limite,
                "etat": Etat.EN_FILE,
                "motif": MOTIF_SORT_INCONNU,
                "taille": taille,
            },
        )
        lignes = curseur.fetchall()
    for reservation_id, client_id, message_id in lignes:
        montant = liberer(reservation_id)
        journal.warning(
            "Envoi %s au sort inconnu depuis plus de la validité : %s FCFA rendus au client %s.",
            message_id,
            montant,
            client_id,
            extra={"message_id": str(message_id), "client_id": str(client_id)},
        )
    return len(lignes)


class Ordonnanceur(Worker):
    nom = "ordonnanceur"
    attente_verrou_s = 5.0
    periode_relais_s = 1.0
    periode_partitions_s = 3_600.0
    periode_supervision_s = 15.0
    periode_sans_accuse_s = 60.0
    periode_quotidienne_s = 86_400.0
    periode_paiements_s = 60.0
    periode_reprise_paiements_s = 900.0

    async def _attendre(self, secondes: float) -> None:
        try:
            await asyncio.wait_for(self.arret.wait(), timeout=secondes)
        except TimeoutError:
            pass

    async def executer(self, installer_signaux: bool = True) -> None:
        from asgiref.sync import sync_to_async
        from django.db import connections

        from apps.api.essais import avancer as avancer_essais
        from apps.api.essais import purger as purger_essais
        from apps.api.services import purger as purger_idempotence
        from apps.backoffice.services import suspendre_sur_alertes
        from apps.campagnes.controle import controler_terminees
        from apps.campagnes.diffusion import publier as publier_campagnes
        from apps.campagnes.planification import planifier
        from apps.contacts.services import effacer_comptes_clos
        from apps.core import bus
        from apps.core.courriels import effacer as effacer_courriels
        from apps.credits import rapprochement
        from apps.journal.services import creer_partitions_a_venir, purger_partitions_anciennes
        from apps.paiements.services import facturer_en_attente
        from apps.paiements.services import relancer as relancer_paiements
        from apps.support.annonces import publier as publier_annonces
        from apps.support.page_etat import publier as publier_page_etat
        from apps.support.services import traiter_echeances
        from apps.telecom.sante import surveiller
        from apps.telecom.supervision import publier_etat_liaisons

        self.arret = asyncio.Event()
        if installer_signaux:
            installer_arret(asyncio.get_running_loop(), self.arret)
        self.etat = "EN_VEILLE"
        battement = asyncio.create_task(battre(self))
        try:
            while not self.arret.is_set():
                if await sync_to_async(prendre_verrou)():
                    break
                journal.info("Ordonnanceur en veille : un autre exemplaire est actif.")
                await self._attendre(self.attente_verrou_s)
            if self.arret.is_set():
                return
            self.etat = "ACTIF"
            journal.info("Ordonnanceur actif.")
            connexion = await bus.connecter()
            try:
                canal = await connexion.channel()
                # -inf : les deux tâches tournent dès le premier tour, quelle que soit
                # l'origine arbitraire de time.monotonic().
                derniere_partition = derniere_supervision = dernier_constat = float("-inf")
                derniere_quotidienne = derniere_relance = derniere_reprise = float("-inf")
                while not self.arret.is_set():
                    if time.monotonic() - derniere_partition >= self.periode_partitions_s:
                        await sync_to_async(creer_partitions_a_venir)()
                        derniere_partition = time.monotonic()
                    if time.monotonic() - derniere_supervision >= self.periode_supervision_s:
                        # Santé d'abord, pour que l'état publié soit le plus récent.
                        await sync_to_async(surveiller)()
                        await sync_to_async(publier_etat_liaisons)()
                        # Comptes au-delà du seuil critique de leur plafond (T-101).
                        await sync_to_async(suspendre_sur_alertes)()
                        derniere_supervision = time.monotonic()
                    if time.monotonic() - dernier_constat >= self.periode_sans_accuse_s:
                        await sync_to_async(constater_sans_accuse)()
                        await sync_to_async(solder_envois_unitaires)()
                        await sync_to_async(liberer_sorts_inconnus)()
                        # Texte des courriels envoyés, et des abandonnés après
                        # soixante-douze heures (décision du 1er décembre).
                        await sync_to_async(effacer_courriels)()
                        # Préavis et clôtures des tickets échus (T-102).
                        await sync_to_async(traiter_echeances)()
                        # Page publique d'état, poussée chaque minute (T-103).
                        await sync_to_async(publier_page_etat)()
                        # Annonces du bandeau du site public (décision du 2 décembre).
                        await sync_to_async(publier_annonces)()
                        # Rapprochement du registre à 02 h 00, heure de
                        # Ouagadougou, une fois par jour, même après un
                        # redémarrage (décision C3).
                        if await sync_to_async(rapprochement.est_du)():
                            await sync_to_async(rapprochement.rapprocher)()
                        dernier_constat = time.monotonic()
                    # Une fois par jour, et au démarrage : ces tâches ne font que
                    # purger ou contrôler, les refaire après un redémarrage ne coûte rien.
                    if time.monotonic() - derniere_quotidienne >= self.periode_quotidienne_s:
                        # Contacts des comptes clos depuis trente jours (T-89).
                        await sync_to_async(effacer_comptes_clos)()
                        # Compteurs des campagnes terminées contre le journal (T-91).
                        await sync_to_async(controler_terminees)()
                        # Clés d'idempotence de l'API expirées (T-108).
                        await sync_to_async(purger_idempotence)()
                        # Messages du bac à sable de plus de trente jours (T-113).
                        await sync_to_async(purger_essais)()
                        # Partitions du journal au-delà de la rétention réglée ;
                        # rien tant que JOURNAL_RETENTION_MOIS n'est pas posé (B5).
                        await sync_to_async(purger_partitions_anciennes)()
                        derniere_quotidienne = time.monotonic()
                    # Paiements en attente revérifiés, rappel reçu ou non, puis
                    # expirés au-delà du délai (T-86).
                    if time.monotonic() - derniere_relance >= self.periode_paiements_s:
                        reprise = (
                            time.monotonic() - derniere_reprise >= self.periode_reprise_paiements_s
                        )
                        await sync_to_async(relancer_paiements)(reprendre_expires=reprise)
                        # Puis les factures des achats confirmés, hors du chemin du crédit.
                        await sync_to_async(facturer_en_attente)()
                        derniere_relance = time.monotonic()
                        if reprise:
                            derniere_reprise = derniere_relance
                    # Envois programmés et occurrences échues, puis quelques lots
                    # par campagne à chaque tour : le relais et les autres
                    # campagnes avancent aussi.
                    await sync_to_async(planifier)()
                    await sync_to_async(publier_campagnes)()
                    # Accusés simulés du bac à sable, à chaque tour (T-113).
                    await sync_to_async(avancer_essais)()
                    await bus.relayer(canal)
                    await self._attendre(self.periode_relais_s)
            finally:
                await connexion.close()
        finally:
            await arreter_battement(battement)
            await sync_to_async(connections.close_all)()
            journal.info("Ordonnanceur arrêté.")


if __name__ == "__main__":
    lancer(Ordonnanceur)
