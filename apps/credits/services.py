"""Porte d'écriture du module credits.

Toute opération sur le solde prend d'abord le verrou de la ligne de cache du
client (`credits_compte`, SELECT ... FOR UPDATE), puis celui de la réservation
concernée, toujours dans cet ordre : deux opérations concurrentes sur un même
client s'attendent au lieu de se croiser, et deux clients ne se gênent pas.

Une réservation demandée par un client qui attend la réponse passe
`attente_max_ms` (en pratique `ATTENTE_RESERVATION_MS`) : au-delà, elle est
refusée par SoldeOccupe plutôt que de laisser l'écran tourner. Les opérations
des workers (achat, règlement, libération, occurrence d'une campagne
récurrente) attendent leur tour sans borne : un refus passager n'y aurait
personne pour réessayer.
"""

from dataclasses import dataclass

from django.db import OperationalError, connection, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.comptes.models import Client
from apps.core.etats import Etat

from .models import CompteCredit, Ecriture, Grille, PalierGrille, Reservation, VersionGrille


class SoldeInsuffisant(Exception):
    def __init__(self, disponible: int, demande: int):
        self.disponible = disponible
        self.demande = demande
        super().__init__(f"Solde insuffisant : {disponible} FCFA disponibles, {demande} demandés.")


class SoldeOccupe(Exception):
    """Le verrou du solde n'a pas été obtenu dans le délai : une autre
    opération du même client le tient encore. Rien n'a été réservé."""

    def __init__(self):
        super().__init__(
            "Le solde est occupé par une autre opération en cours. Réessayez dans un instant."
        )


class MotifObligatoire(ValueError):
    pass


class ReferenceObligatoire(ValueError):
    pass


class ReservationClose(Exception):
    pass


class SansReservation(ReservationClose):
    """Message envoyé sans réservation : l'envoi unitaire de l'API, facturé
    avec les modèles de règlement du lot 7."""


@dataclass(frozen=True)
class Solde:
    acquis: int
    reserve: int

    @property
    def disponible(self) -> int:
        return self.acquis - self.reserve


def _montant_positif(montant: int) -> None:
    if not isinstance(montant, int) or montant <= 0:
        raise ValueError(f"Le montant doit être un entier positif de FCFA : {montant!r}")


ATTENTE_RESERVATION_MS = 10_000
VERROU_INDISPONIBLE = "55P03"


def _compte_verrouille(client_id, attente_max_ms: int | None = None) -> CompteCredit:
    """Verrouille la ligne de cache du client. Avec `attente_max_ms`, l'attente
    du verrou est bornée (lock_timeout local, rendu à sa valeur ensuite) et son
    dépassement lève SoldeOccupe."""
    CompteCredit.objects.bulk_create([CompteCredit(client_id=client_id)], ignore_conflicts=True)
    if attente_max_ms is None:
        return CompteCredit.objects.select_for_update().get(client_id=client_id)
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT current_setting('lock_timeout'), set_config('lock_timeout', %s, true)",
            [f"{attente_max_ms}ms"],
        )
        avant = curseur.fetchone()[0]
    try:
        with transaction.atomic():
            return CompteCredit.objects.select_for_update().get(client_id=client_id)
    except OperationalError as erreur:
        if getattr(erreur.__cause__, "sqlstate", None) == VERROU_INDISPONIBLE:
            raise SoldeOccupe() from None
        raise
    finally:
        with connection.cursor() as curseur:
            curseur.execute("SELECT set_config('lock_timeout', %s, true)", [avant])


def verrouiller_solde(client_id) -> None:
    """Verrouille le solde du client jusqu'à la fin de la transaction en cours.
    Pour un service qui lit le solde ou le registre, puis l'écrit selon ce
    qu'il a lu : sans ce verrou pris avant la lecture, deux appels simultanés
    lisent le même état et écrivent deux fois."""
    if not connection.in_atomic_block:
        raise RuntimeError("verrouiller_solde s'appelle dans une transaction.")
    _compte_verrouille(client_id)


def _ecrire(compte: CompteCredit, type_, montant, *, reference="", motif="", auteur=None):
    compte.solde_acquis += montant
    ecriture = Ecriture(
        client_id=compte.client_id,
        type=type_,
        montant=montant,
        solde_apres=compte.solde_acquis,
        reference=reference,
        motif=motif,
        auteur=auteur,
    )
    ecriture.save()
    compte.save(update_fields=["solde_acquis", "montant_reserve", "mis_a_jour_le"])
    return ecriture


# Alerte de solde bas (T-111, décision de l'utilisateur du 8 novembre 2026).
SOLDE_BAS = "client.solde.bas"


def _surveiller_seuil(compte: CompteCredit) -> None:
    """Après un mouvement du disponible, sous le verrou du solde : au passage
    sous le seuil du client, l'alerte part une fois et se désarme ; elle se
    réarme quand le disponible repasse au-dessus du seuil majoré de vingt pour
    cent, pour qu'un solde qui oscille autour du seuil ne produise pas une
    alerte par recharge. Un seuil nul ne surveille rien."""
    from apps.core.evenements import publier

    seuil, armee = Client.objects.values_list("seuil_alerte_solde", "alerte_solde_armee").get(
        id=compte.client_id
    )
    if not seuil:
        return
    disponible = compte.solde_disponible
    if armee and disponible < seuil:
        Client.objects.filter(id=compte.client_id).update(alerte_solde_armee=False)
        publier(
            SOLDE_BAS,
            client_id=compte.client_id,
            donnees={"disponible": disponible, "seuil": seuil},
        )
    elif not armee and disponible * 10 >= seuil * 12:
        Client.objects.filter(id=compte.client_id).update(alerte_solde_armee=True)


@transaction.atomic
def acheter(client_id, montant: int, *, reference: str, auteur=None, motif: str = "") -> Ecriture:
    """Achat constaté : paiement confirmé de serveur à serveur, ou paiement manuel
    validé par un agent, qui en est alors l'auteur. ACHAT ne désigne que des
    crédits payés : un crédit offert est un recrédit, jamais un achat."""
    _montant_positif(montant)
    if not reference or not reference.strip():
        raise ReferenceObligatoire("Un achat renvoie à sa transaction de paiement.")
    compte = _compte_verrouille(client_id)
    ecriture = _ecrire(
        compte,
        Ecriture.Type.ACHAT,
        montant,
        reference=reference.strip(),
        motif=(motif or "").strip(),
        auteur=auteur,
    )
    _surveiller_seuil(compte)
    return ecriture


@transaction.atomic
def recrediter(client_id, montant: int, *, motif: str = "", reference: str = "", auteur=None):
    """Recrédit, crédit offert : défaillance imputable à la plateforme, ou geste
    commercial. Automatique, il renvoie au message ou à l'incident par sa
    référence ; manuel, il porte son agent et son motif."""
    _montant_positif(montant)
    motif, reference = (motif or "").strip(), (reference or "").strip()
    if auteur is not None and not motif:
        raise MotifObligatoire("Un recrédit manuel exige un motif.")
    if auteur is None and not reference:
        raise ReferenceObligatoire(
            "Un recrédit automatique renvoie au message ou à l'incident qui le justifie."
        )
    compte = _compte_verrouille(client_id)
    ecriture = _ecrire(
        compte, Ecriture.Type.RECREDIT, montant, reference=reference, motif=motif, auteur=auteur
    )
    _surveiller_seuil(compte)
    return ecriture


@transaction.atomic
def ajuster(client_id, montant: int, *, motif: str, auteur, reference: str = "") -> Ecriture:
    """Correction après enquête, positive ou négative. Motif et auteur obligatoires."""
    if not motif or not motif.strip():
        raise MotifObligatoire("Un ajustement exige un motif.")
    if auteur is None:
        raise MotifObligatoire("Un ajustement exige un auteur.")
    if not isinstance(montant, int) or montant == 0:
        raise ValueError(f"Le montant d'un ajustement est un entier non nul : {montant!r}")
    compte = _compte_verrouille(client_id)
    ecriture = _ecrire(
        compte,
        Ecriture.Type.AJUSTEMENT,
        montant,
        reference=reference,
        motif=motif.strip(),
        auteur=auteur,
    )
    _surveiller_seuil(compte)
    return ecriture


@transaction.atomic
def reserver(
    client_id,
    montant: int,
    *,
    campagne_id=None,
    message_id=None,
    message_date_reception=None,
    attente_max_ms: int | None = None,
) -> Reservation:
    """Retient `montant` sur le solde disponible, pour une campagne entière ou un
    envoi unitaire. Lève SoldeInsuffisant si le solde ne couvre pas tout,
    SoldeOccupe si le verrou du solde reste pris au-delà de `attente_max_ms`."""
    _montant_positif(montant)
    compte = _compte_verrouille(client_id, attente_max_ms)
    if compte.solde_disponible < montant:
        raise SoldeInsuffisant(compte.solde_disponible, montant)
    compte.montant_reserve += montant
    compte.save(update_fields=["montant_reserve", "mis_a_jour_le"])
    _surveiller_seuil(compte)
    return Reservation.objects.create(
        client_id=client_id,
        campagne_id=campagne_id,
        message_id=message_id,
        message_date_reception=message_date_reception,
        montant_initial=montant,
        montant_restant=montant,
        mode=Client.objects.values_list("mode_reglement", flat=True).get(id=client_id),
    )


@dataclass(frozen=True)
class LigneReservation:
    message_id: object
    message_date_reception: object
    montant: int


def reserver_messages(
    client_id, lignes: list[LigneReservation], *, attente_max_ms: int | None = None
) -> int:
    """Réserve le coût de plusieurs envois unitaires d'un coup (un lot de l'API,
    T-108, décision de l'utilisateur du 8 novembre 2026).

    Mêmes règles que `reserver`, ligne par ligne : un seul verrou du solde,
    pris une fois ; les lignes sont acceptées dans l'ordre tant que le
    disponible couvre la suivante, la première qui ne passe pas arrête le lot
    (les suivantes ne passent pas devant elle) ; une réservation par message,
    au mode de règlement du compte, si bien que le règlement d'un message
    (`solder_message`) la retrouve comme celle d'un envoi unitaire. Rend le
    nombre de lignes acceptées, les premières de la liste. Lève SoldeOccupe si
    le verrou reste pris au-delà de `attente_max_ms`.
    """
    for ligne in lignes:
        _montant_positif(ligne.montant)
    if not lignes:
        return 0
    compte = _compte_verrouille(client_id, attente_max_ms)
    disponible, total, acceptees = compte.solde_disponible, 0, 0
    for ligne in lignes:
        if total + ligne.montant > disponible:
            break
        total += ligne.montant
        acceptees += 1
    if not acceptees:
        return 0
    mode = Client.objects.values_list("mode_reglement", flat=True).get(id=client_id)
    Reservation.objects.bulk_create(
        [
            Reservation(
                client_id=client_id,
                message_id=ligne.message_id,
                message_date_reception=ligne.message_date_reception,
                montant_initial=ligne.montant,
                montant_restant=ligne.montant,
                mode=mode,
            )
            for ligne in lignes[:acceptees]
        ]
    )
    compte.montant_reserve += total
    compte.save(update_fields=["montant_reserve", "mis_a_jour_le"])
    _surveiller_seuil(compte)
    return acceptees


def _reservation_verrouillee(reservation_id) -> tuple[CompteCredit, Reservation]:
    client_id = Reservation.objects.values_list("client_id", flat=True).get(id=reservation_id)
    compte = _compte_verrouille(client_id)
    reservation = Reservation.objects.select_for_update().get(id=reservation_id)
    if reservation.etat != Reservation.Etat.ACTIVE:
        raise ReservationClose(f"Réservation {reservation.id} déjà {reservation.etat}.")
    return compte, reservation


@transaction.atomic
def regler(reservation_id, montant: int, *, reference: str = "") -> Ecriture:
    """Consomme `montant` sur une réservation active : écriture CONSOMMATION au
    registre. La réservation passe REGLEE quand elle est entièrement consommée."""
    _montant_positif(montant)
    compte, reservation = _reservation_verrouillee(reservation_id)
    if montant > reservation.montant_restant:
        raise ValueError(
            f"Règlement de {montant} FCFA supérieur au reste réservé "
            f"({reservation.montant_restant})."
        )
    reservation.montant_restant -= montant
    compte.montant_reserve -= montant
    if reservation.montant_restant == 0:
        reservation.etat = Reservation.Etat.REGLEE
        reservation.resolue_le = timezone.now()
    reservation.save(update_fields=["montant_restant", "etat", "resolue_le"])
    return _ecrire(compte, Ecriture.Type.CONSOMMATION, -montant, reference=reference)


@transaction.atomic
def liberer(reservation_id) -> int:
    """Rend au solde disponible ce qui reste d'une réservation, sans aucune trace
    comptable. Renvoie le montant libéré."""
    compte, reservation = _reservation_verrouillee(reservation_id)
    libere = reservation.montant_restant
    compte.montant_reserve -= libere
    compte.save(update_fields=["montant_reserve", "mis_a_jour_le"])
    _surveiller_seuil(compte)
    reservation.montant_restant = 0
    reservation.etat = Reservation.Etat.LIBEREE
    reservation.resolue_le = timezone.now()
    reservation.save(update_fields=["montant_restant", "etat", "resolue_le"])
    return libere


def reference_message(message_id) -> str:
    return f"message:{message_id}"


# États finals qui consomment en règlement à la livraison : livré, et sans
# accusé, qui n'est pas un échec avéré (décision du 6 novembre 2026).
CONSOMMENT_A_LA_LIVRAISON = frozenset({Etat.LIVRE, Etat.SANS_ACCUSE})


def _reservation_de(compte: CompteCredit, message_id, campagne_id) -> Reservation:
    filtre = {"campagne_id": campagne_id} if campagne_id else {"message_id": message_id}
    reservation = Reservation.objects.filter(client_id=compte.client_id, **filtre).first()
    if reservation is None:
        raise SansReservation(f"Aucune réservation pour {reference_message(message_id)}.")
    return reservation


def _consommer(reservation: Reservation, montant: int, reference: str, campagne_id):
    if campagne_id and reservation.etat == Reservation.Etat.REGLEE:
        return None  # coût annoncé entièrement consommé : plus rien à facturer
    if reservation.etat != Reservation.Etat.ACTIVE:
        raise ReservationClose(f"Réservation {reservation.id} déjà close pour {reference}.")
    if campagne_id:
        # Le coût réel d'une campagne ne dépasse jamais le coût annoncé : un
        # message plus long que prévu (contact modifié depuis la confirmation)
        # consomme au plus ce qui reste de la réservation.
        montant = min(montant, reservation.montant_restant)
        if montant == 0:
            return None
    return regler(reservation.id, montant, reference=reference)


def _rendre(reservation: Reservation, campagne_id) -> None:
    """Un message qui ne coûte rien : la réservation propre au message est
    libérée ; celle d'une campagne attend la fin de la campagne."""
    if not campagne_id and reservation.etat == Reservation.Etat.ACTIVE:
        liberer(reservation.id)


@transaction.atomic
def solder_message(
    *, client_id, message_id, campagne_id=None, montant: int, soumis: bool
) -> Ecriture | None:
    """Suite comptable d'une soumission, `montant` étant le coût figé sur le
    message.

    Règlement à la soumission : soumis, le message consomme sur la réservation
    de sa campagne, ou sur la sienne hors campagne ; refusé avant le réseau, il
    ne coûte rien. Règlement à la livraison : soumis, il attend son état final
    (`solder_final`) ; refusé avant le réseau, il ne coûte rien non plus.
    Idempotent : une relivraison de la soumission ne consomme pas deux fois, ce
    que la base garantit aussi.
    """
    compte = _compte_verrouille(client_id)
    reference = reference_message(message_id)
    if Ecriture.objects.filter(type=Ecriture.Type.CONSOMMATION, reference=reference).exists():
        return None
    reservation = _reservation_de(compte, message_id, campagne_id)
    if not soumis:
        _rendre(reservation, campagne_id)
        return None
    if reservation.mode == Client.Reglement.LIVRAISON:
        return None  # réglé à son état final
    return _consommer(reservation, montant, reference, campagne_id)


@transaction.atomic
def solder_final(
    *, client_id, message_id, campagne_id=None, montant: int, etat: str
) -> Ecriture | None:
    """Suite comptable de l'état final d'un message soumis. Ne fait rien en
    règlement à la soumission, où tout s'est joué à la soumission. En règlement
    à la livraison : livré ou sans accusé, le message consomme son coût figé ;
    non livré, expiré ou rejeté par l'opérateur, il ne coûte rien. Idempotent.
    """
    compte = _compte_verrouille(client_id)
    reservation = _reservation_de(compte, message_id, campagne_id)
    # Le mode d'abord : en règlement à la soumission, la réservation est
    # souvent déjà close, et ce n'est pas une anomalie.
    if reservation.mode != Client.Reglement.LIVRAISON:
        return None
    reference = reference_message(message_id)
    if Ecriture.objects.filter(type=Ecriture.Type.CONSOMMATION, reference=reference).exists():
        return None
    if etat in CONSOMMENT_A_LA_LIVRAISON:
        return _consommer(reservation, montant, reference, campagne_id)
    _rendre(reservation, campagne_id)
    return None


def reference_remboursement(message_id) -> str:
    return f"remboursement:{reference_message(message_id)}"


MOTIF_REMBOURSEMENT = "Message jamais accepté par le réseau"


@transaction.atomic
def rembourser_message(*, client_id, message_id, motif: str = "") -> Ecriture | None:
    """Rend à un client ce qu'a consommé un message que le réseau n'a jamais
    accepté : rejeté par le SMSC à sa soumission, ou rejeté ou annulé alors
    qu'il attendait sa resoumission (décision de l'utilisateur du 1er décembre
    2026). Ne concerne que le règlement à la soumission, le seul où un message
    consomme avant son sort ; ailleurs, rien n'est consommé et rien n'est rendu.

    Le montant rendu est celui de la consommation écrite, plafond de la
    campagne compris. Idempotent : un seul remboursement par message, ce que
    la base garantit aussi. Sous le verrou du solde, comme la consommation :
    une consommation écrite après ce passage n'existe pas, le worker d'envoi
    relisant l'état du message sous son verrou avant de consommer."""
    compte = _compte_verrouille(client_id)
    reference = reference_remboursement(message_id)
    if Ecriture.objects.filter(type=Ecriture.Type.RECREDIT, reference=reference).exists():
        return None
    consommation = Ecriture.objects.filter(
        client_id=client_id,
        type=Ecriture.Type.CONSOMMATION,
        reference=reference_message(message_id),
    ).first()
    if consommation is None:
        return None
    ecriture = _ecrire(
        compte,
        Ecriture.Type.RECREDIT,
        -consommation.montant,
        reference=reference,
        motif=(motif or MOTIF_REMBOURSEMENT)[:500],
    )
    _surveiller_seuil(compte)
    return ecriture


def solde(client_id) -> Solde:
    """Solde tel que le cache le tient, pour l'affichage."""
    compte = CompteCredit.objects.filter(client_id=client_id).first()
    if compte is None:
        return Solde(0, 0)
    return Solde(compte.solde_acquis, compte.montant_reserve)


def solde_recalcule(client_id) -> Solde:
    """Solde reconstitué depuis le registre et les réservations actives. Sert au
    rapprochement avec le cache, jamais à l'affichage."""
    acquis = Ecriture.objects.filter(client_id=client_id).aggregate(total=Sum("montant"))["total"]
    reserve = Reservation.objects.filter(
        client_id=client_id, etat=Reservation.Etat.ACTIVE
    ).aggregate(total=Sum("montant_restant"))["total"]
    return Solde(acquis or 0, reserve or 0)


# Grilles tarifaires (T-81)
#
# Une grille se prépare en brouillon (version, puis paliers), puis se publie.
# Une version publiée ne change plus : un changement de prix est une nouvelle
# version, publiée à son tour, qui clôt la précédente à sa date d'effet. Les
# grilles sont publiées par le super-administrateur, sans double validation,
# et chaque publication est tracée au journal d'audit avec les anciens et les
# nouveaux prix (décision du 6 novembre 2026).


class TarifInvalide(ValueError):
    pass


class PublicationNonAutorisee(PermissionError):
    pass


def _super_administrateur(auteur) -> None:
    """Seul un super-administrateur crée ou publie une grille (décision du
    6 novembre 2026, sans double validation)."""
    if not getattr(auteur, "is_superuser", False):
        raise PublicationNonAutorisee("Seul un super-administrateur crée ou publie une grille.")


def _prix_entier(valeur, nom: str, minimum: int) -> None:
    if not isinstance(valeur, int) or isinstance(valeur, bool) or valeur < minimum:
        raise TarifInvalide(
            f"{nom} doit être un entier de FCFA au moins égal à {minimum} : {valeur!r}"
        )


@transaction.atomic
def creer_grille(
    nom: str, *, auteur, nature: str = Grille.Nature.PUBLIQUE, client_id=None
) -> Grille:
    """Crée une grille vide : la grille publique (unique, sans client), la grille
    négociée d'un client (une par client), ou une promotion, ouverte à tous ou
    réservée à un client."""
    from apps.core.audit import auditer

    _super_administrateur(auteur)
    if not nom or not nom.strip():
        raise TarifInvalide("Une grille porte un nom.")
    if nature not in Grille.Nature.values:
        raise TarifInvalide(f"Nature de grille inconnue : {nature!r}")
    if nature == Grille.Nature.PUBLIQUE and client_id:
        raise TarifInvalide("La grille publique ne vise aucun client en particulier.")
    if nature == Grille.Nature.NEGOCIEE and not client_id:
        raise TarifInvalide("Une grille négociée appartient à un client.")
    grille = Grille.objects.create(nom=nom.strip(), nature=nature, client_id=client_id)
    auditer(
        "credits.grille.creation",
        grille,
        auteur=auteur,
        client=grille.client,
        apres={"nom": grille.nom, "nature": nature},
    )
    return grille


@transaction.atomic
def creer_version(grille: Grille, *, debut=None, fin=None) -> VersionGrille:
    """Ouvre un brouillon de version. Sans `debut`, la version prendra effet à
    sa publication ; sans `fin`, elle court jusqu'à la suivante. Une promotion
    a toujours une fin."""
    return VersionGrille.objects.create(grille=grille, debut=debut, fin=fin)


@transaction.atomic
def fixer_palier(
    version: VersionGrille, *, pays: str, operateur: str, prix_unitaire: int, volume_min: int = 0
) -> PalierGrille:
    """Pose le prix d'un segment d'une version en brouillon, pour un pays, un
    réseau et un volume mensuel minimal ; remplace le prix déjà posé."""
    version = VersionGrille.objects.select_for_update().get(id=version.id)
    if version.publiee:
        raise TarifInvalide("Une version publiée ne change plus : préparez une nouvelle version.")
    _prix_entier(prix_unitaire, "Le prix d'un segment", 1)
    _prix_entier(volume_min, "Le volume minimal", 0)
    palier, _ = PalierGrille.objects.update_or_create(
        version=version,
        pays=pays.upper(),
        operateur=operateur.upper(),
        volume_min=volume_min,
        defaults={"prix_unitaire": prix_unitaire},
    )
    return palier


@transaction.atomic
def retirer_palier(palier: PalierGrille) -> None:
    """Retire un prix d'une version en brouillon."""
    version = VersionGrille.objects.select_for_update().get(id=palier.version_id)
    if version.publiee:
        raise TarifInvalide("Une version publiée ne change plus : préparez une nouvelle version.")
    palier.delete()


def version_en_vigueur_de(grille: Grille, a=None) -> VersionGrille | None:
    """La version publiée d'une grille en vigueur à cet instant."""
    a = a or timezone.now()
    return (
        VersionGrille.objects.filter(grille=grille, publiee=True, debut__lte=a)
        .filter(Q(fin__isnull=True) | Q(fin__gt=a))
        .first()
    )


def _prix_de(version: VersionGrille | None) -> list[dict]:
    if version is None:
        return []
    return [
        {
            "pays": p.pays,
            "operateur": p.operateur,
            "volume_min": p.volume_min,
            "prix_unitaire": p.prix_unitaire,
        }
        for p in version.paliers.order_by("pays", "operateur", "volume_min")
    ]


def _verifier_complete(grille: Grille, paliers: list[PalierGrille]) -> None:
    """Chaque réseau tarifé a un prix dès le premier segment du mois ; la grille
    publique couvre en plus chaque réseau connu des pays qu'elle tarifie. Une
    grille négociée ou une promotion peut ne tarifer que certains réseaux : les
    autres suivent la règle de priorité (apps/credits/tarifs.py)."""
    from apps.telecom.models import Prefixe

    if not paliers:
        raise TarifInvalide("Une version sans prix ne se publie pas.")
    des_le_premier = {(p.pays, p.operateur) for p in paliers if p.volume_min == 0}
    attendus = {(p.pays, p.operateur) for p in paliers}
    if grille.nature == Grille.Nature.PUBLIQUE:
        pays = {p.pays for p in paliers}
        attendus |= set(
            Prefixe.objects.filter(pays__in=pays, actif=True)
            .values_list("pays", "operateur")
            .distinct()
        )
    manquants = sorted(attendus - des_le_premier)
    if manquants:
        liste = ", ".join(f"{operateur} ({pays})" for pays, operateur in manquants)
        raise TarifInvalide(f"Aucun prix dès le premier segment pour : {liste}.")


@transaction.atomic
def publier_version(version: VersionGrille, *, auteur, maintenant=None) -> VersionGrille:
    """Publie un brouillon : il prend effet à son `debut`, ou tout de suite s'il
    n'en a pas, jamais dans le passé. La version publiée en vigueur à cette date
    reçoit sa fin ; une version publiée qui prendrait effet plus tard refuse la
    publication. Tracé au journal d'audit avec les anciens et les nouveaux prix."""
    from apps.core.audit import auditer

    _super_administrateur(auteur)
    grille = Grille.objects.select_for_update().get(id=version.grille_id)
    version = VersionGrille.objects.select_for_update().get(id=version.id)
    if version.publiee:
        raise TarifInvalide("Cette version est déjà publiée.")
    maintenant = maintenant or timezone.now()
    debut = version.debut or maintenant
    if debut < maintenant:
        raise TarifInvalide("Une version ne prend pas effet dans le passé.")
    if version.fin is not None and version.fin <= debut:
        raise TarifInvalide("Une version finit après avoir pris effet.")
    if grille.nature == Grille.Nature.PROMOTION and version.fin is None:
        raise TarifInvalide("Une promotion est à durée limitée : sa version porte une fin.")
    _verifier_complete(grille, list(version.paliers.all()))
    publiees = VersionGrille.objects.select_for_update().filter(grille=grille, publiee=True)
    ulterieure = publiees.filter(debut__gte=debut).order_by("debut").first()
    if ulterieure:
        date = timezone.localtime(ulterieure.debut)
        raise TarifInvalide(f"Une version publiée prend déjà effet le {date:%d/%m/%Y %H:%M}.")
    precedente = (
        publiees.filter(debut__lt=debut).filter(Q(fin__isnull=True) | Q(fin__gt=debut)).first()
    )
    if precedente:
        precedente.fin = debut
        precedente.save(update_fields=["fin"])
    version.debut = debut
    version.publiee = True
    version.publiee_le = maintenant
    version.publiee_par = auteur
    version.save(update_fields=["debut", "publiee", "publiee_le", "publiee_par"])
    auditer(
        "credits.grille.publication",
        version,
        auteur=auteur,
        client=grille.client,
        avant={"version": str(precedente.id) if precedente else None, "prix": _prix_de(precedente)},
        apres={
            "grille": grille.nom,
            "nature": grille.nature,
            "debut": debut.isoformat(),
            "fin": version.fin.isoformat() if version.fin else None,
            "prix": _prix_de(version),
        },
    )
    return version


# Part remboursable à la clôture (T-89)


@dataclass(frozen=True)
class PartRemboursable:
    """Ce que le registre dit d'un compte au moment de sa clôture. `remboursable`
    est la part payée et non consommée ; `perdu`, le reste du solde, offert."""

    payes: int
    offerts: int
    consomme: int
    solde: int
    remboursable: int
    perdu: int


def part_remboursable(client_id) -> PartRemboursable:
    """Règle des conditions générales, tranchée le 6 novembre 2026 : les envois
    consomment d'abord les crédits offerts, puis les crédits payés. Seule la
    part payée et non consommée se rembourse ; les crédits offerts restants sont
    perdus. Un ajustement corrige une consommation : positif, il la réduit ;
    négatif, il l'accroît, comme le débit du remboursement lui-même, après
    lequel plus rien n'est remboursable. Le remboursement d'un message que le
    réseau n'a jamais accepté annule sa consommation : il se retranche du
    consommé, il n'est pas un crédit offert (le calcul est le même, le
    libellé est juste)."""
    sommes = dict(
        Ecriture.objects.filter(client_id=client_id)
        .values_list("type")
        .annotate(total=Sum("montant"))
        .values_list("type", "total")
    )
    rembourses = (
        Ecriture.objects.filter(
            client_id=client_id,
            type=Ecriture.Type.RECREDIT,
            reference__startswith="remboursement:message:",
        ).aggregate(total=Sum("montant"))["total"]
        or 0
    )
    payes = sommes.get(Ecriture.Type.ACHAT, 0)
    offerts = sommes.get(Ecriture.Type.RECREDIT, 0) - rembourses
    consomme = (
        -sommes.get(Ecriture.Type.CONSOMMATION, 0)
        - sommes.get(Ecriture.Type.AJUSTEMENT, 0)
        - rembourses
    )
    solde = payes + offerts - consomme
    remboursable = max(0, payes - max(0, consomme - offerts))
    return PartRemboursable(
        payes=payes,
        offerts=offerts,
        consomme=consomme,
        solde=solde,
        remboursable=remboursable,
        perdu=max(0, solde - remboursable),
    )
