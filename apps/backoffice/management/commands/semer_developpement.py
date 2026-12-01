"""Jeu de démonstration du poste de développement. Idempotent.

Sans lui, un poste neuf n'envoie rien : aucun préfixe, donc aucun réseau,
aucune liaison, aucun compte. La commande pose une table des préfixes fictive
(un préfixe par réseau), une liaison simulée par opérateur et un compte de
démonstration au palier Vérifié, crédité, qui envoie à tout numéro de ces
préfixes. Rien ne sort du poste : les liaisons sont simulées.

Les préfixes sont inventés et ne correspondent pas au plan de numérotation :
aucun vrai préfixe n'est écrit dans le dépôt. Le tarif est le prix provisoire
du poste (`SMS_PRIX_SEGMENT_PROVISOIRE`), qui n'existe qu'en développement.
Refuse de tourner ailleurs que sous `config.settings.dev`.
"""

import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.comptes.models import Client, Utilisateur
from apps.comptes.services import creer_client, creer_utilisateur
from apps.core.cloisonnement import poser_client
from apps.credits import services as credits
from apps.credits.tarifs import AucunTarif, tarif
from apps.telecom import prefixes
from apps.telecom.models import Connecteur, Operateur, Prefixe

PAYS = "BF"

# Inventés pour le poste : ne correspondent pas au plan de numérotation.
PREFIXES_FICTIFS = {
    "901": Operateur.ORANGE,
    "902": Operateur.MOOV,
    "903": Operateur.TELECEL,
}
CONTENU_PREFIXES = (
    "# FICTIF, poste de développement, ne correspond pas au plan de numérotation\n"
    "prefixe,operateur\n"
    + "".join(f"{prefixe},{operateur}\n" for prefixe, operateur in PREFIXES_FICTIFS.items())
)

CONNECTEURS = (
    ("demonstration-orange", Operateur.ORANGE),
    ("demonstration-moov", Operateur.MOOV),
    ("demonstration-telecel", Operateur.TELECEL),
)
DEBIT = 50
PARAMETRES_LIAISON = {"delai_accuse_s": 2, "taux_echec": 0}

RAISON_SOCIALE = "Compte de démonstration (fictif)"
COURRIEL_ADMIN = "admin@demonstration.test"
APPROVISIONNEMENT = 100_000
REFERENCE_ACHAT = "DEMO-DEVELOPPEMENT"


class Command(BaseCommand):
    help = (
        "Pose le jeu de démonstration du poste de développement : préfixes fictifs, "
        "liaisons simulées et compte de démonstration crédité."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--remplacer",
            action="store_true",
            help="Remplace une table des préfixes qui n'est pas le jeu fictif.",
        )

    def handle(self, *args, remplacer=False, **options):
        if not settings.SETTINGS_MODULE.endswith(".dev"):
            raise CommandError("Réservé au poste de développement (config.settings.dev).")
        self._prefixes(remplacer)
        self._connecteurs()
        client = self._compte()
        self._prix(client)

    def _prefixes(self, remplacer: bool) -> None:
        attendues = {
            (prefixe, str(operateur), True) for prefixe, operateur in PREFIXES_FICTIFS.items()
        }
        presentes = set(
            Prefixe.objects.using("backoffice")
            .filter(pays=PAYS)
            .values_list("prefixe", "operateur", "actif")
        )
        if presentes == attendues:
            self.stdout.write("Préfixes fictifs déjà en place.")
            return
        if presentes and not remplacer:
            raise CommandError(
                f"La table des préfixes {PAYS} contient {len(presentes)} lignes qui ne sont pas "
                "le jeu fictif : rien n'est écrasé. Relancez avec --remplacer pour la remplacer."
            )
        nombre = prefixes.charger(CONTENU_PREFIXES, pays=PAYS)
        self.stdout.write(f"{nombre} préfixes fictifs chargés pour {PAYS}.")

    def _connecteurs(self) -> None:
        for nom, operateur in CONNECTEURS:
            Connecteur.objects.using("worker").update_or_create(
                nom=nom,
                defaults={
                    "operateur": operateur,
                    "type": Connecteur.Type.SIMULE,
                    "parametres": PARAMETRES_LIAISON,
                    "debit_max": DEBIT,
                    "etat_liaison": Connecteur.EtatLiaison.CONNECTE,
                    "actif": True,
                },
            )
        self.stdout.write(f"{len(CONNECTEURS)} liaisons simulées prêtes.")

    def _compte(self) -> Client:
        client = Client.objects.using("worker").filter(raison_sociale=RAISON_SOCIALE).first()
        if client is None:
            client = creer_client(
                raison_sociale=RAISON_SOCIALE,
                forme=Client.Forme.SOCIETE,
                palier=Client.Palier.VERIFIE,
            )
        if Utilisateur.objects.filter(courriel=COURRIEL_ADMIN).exists():
            self.stdout.write(
                f"Administrateur {COURRIEL_ADMIN} déjà présent : mot de passe inchangé."
            )
        else:
            mot_de_passe = secrets.token_urlsafe(18)
            creer_utilisateur(
                courriel=COURRIEL_ADMIN,
                mot_de_passe=mot_de_passe,
                nom="Administrateur de démonstration",
                client=client,
                role=Utilisateur.Role.ADMIN,
                courriel_verifie_le=timezone.now(),
            )
            self.stdout.write(
                f"Administrateur {COURRIEL_ADMIN} créé. Mot de passe, affiché cette fois "
                f"seulement : {mot_de_passe}"
            )
        with transaction.atomic():
            poser_client(client.id)
            if credits.solde(client.id).acquis == 0:
                credits.acheter(client.id, APPROVISIONNEMENT, reference=REFERENCE_ACHAT)
            disponible = credits.solde(client.id).disponible
        self.stdout.write(f"{RAISON_SOCIALE} : {disponible} FCFA disponibles.")
        return client

    def _prix(self, client: Client) -> None:
        """Le compte a un prix sur chaque réseau : sinon tout envoi serait
        refusé (TARIF_ABSENT)."""
        with transaction.atomic():
            poser_client(client.id)
            try:
                prix = {str(op): tarif(client.id, op).prix for _, op in CONNECTEURS}
            except AucunTarif as absent:
                raise CommandError(
                    f"{absent} Posez SMS_PRIX_SEGMENT_PROVISOIRE dans l'environnement du "
                    "poste, ou publiez une grille qui couvre ce réseau."
                ) from None
        self.stdout.write(
            "Prix du segment : " + ", ".join(f"{op} {montant} FCFA" for op, montant in prix.items())
        )
