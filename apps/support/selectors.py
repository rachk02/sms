"""Lectures de la billetterie. Côté client, une note interne n'est jamais lue."""

from django.db.models import Q
from django.utils import dateformat, timezone
from django.utils.dateparse import parse_datetime

from apps.core import pagination
from apps.core.etats import Etat
from apps.core.montants import en_chiffres
from apps.telecom.noms import nom_reseau

from . import engagement
from .models import MessageTicket, Ticket

TAILLE_LISTE = 20


def tickets_du_compte(client_id, *, apres: str = "", lignes: int = TAILLE_LISTE):
    """Une page des tickets du compte, les plus récents d'abord, par curseur sur
    (cree_le, id), et le curseur de la suivante (vide à la dernière). Lève
    pagination.CurseurInvalide sur un curseur trafiqué."""
    requete = Ticket.objects.filter(client_id=client_id)
    if apres:
        instant, identifiant = pagination.decoder(apres)
        requete = requete.filter(Q(cree_le__lt=instant) | Q(cree_le=instant, id__lt=identifiant))
    lus = list(requete.order_by("-cree_le", "-id")[: lignes + 1])
    if len(lus) <= lignes:
        return lus, ""
    dernier = lus[lignes - 1]
    return lus[:lignes], pagination.coder(dernier.cree_le, dernier.id)


# Contexte d'une demande, en clair pour le client. Le contexte joint au ticket
# reste celui des services, avec ses codes : seule sa lecture change.


def _date(valeur) -> str:
    instant = parse_datetime(valeur) if isinstance(valeur, str) else valeur
    if instant is None:
        return ""
    return dateformat.format(timezone.localtime(instant), "d/m/Y à H:i")


def _fcfa(valeur) -> str:
    return f"{en_chiffres(valeur)} FCFA"


def _nombre(valeur) -> str:
    return en_chiffres(valeur)


def _etat_message(code) -> str:
    return Etat(code).label if code in Etat.values else code


def _motif(code) -> str:
    from apps.journal.selectors import libelle_motif

    return libelle_motif(code)


def _etat_campagne(code) -> str:
    from apps.campagnes.models import Campagne

    return Campagne.Etat(code).label if code in Campagne.Etat.values else code


def _type_campagne(code) -> str:
    from apps.campagnes.models import Campagne

    return Campagne.Type(code).label if code in Campagne.Type.values else code


LECTURE_MESSAGE = (
    ("date_reception", "Reçu le", _date),
    ("numero", "Numéro", str),
    ("reseau", "Réseau", nom_reseau),
    ("expediteur", "Expéditeur", str),
    ("etat", "État", _etat_message),
    ("motif_echec", "Motif", _motif),
    ("liaison", "Liaison", str),
    ("reference_smsc", "Référence chez l'opérateur", str),
    ("cout_total", "Coût", _fcfa),
    ("date_soumission", "Soumis au réseau le", _date),
    ("date_accuse", "Accusé reçu le", _date),
    ("diagnostic", "Diagnostic", str),
)

LECTURE_CAMPAGNE = (
    ("nom", "Campagne", str),
    ("type", "Type", _type_campagne),
    ("etat", "État", _etat_campagne),
    ("expediteur", "Expéditeur", str),
    ("destinataires_prevus", "Destinataires prévus", _nombre),
    ("cout_estime", "Coût estimé", _fcfa),
    ("cout_reel", "Coût réel", _fcfa),
    ("planifiee_pour", "Planifiée pour le", _date),
    ("confirmee_le", "Confirmée le", _date),
    ("demarree_le", "Démarrée le", _date),
    ("terminee_le", "Terminée le", _date),
    ("partis", "Partis", _nombre),
    ("livres", "Livrés", _nombre),
    ("echecs", "Échecs", _nombre),
    ("sans_accuse", "Sans accusé", _nombre),
    ("refuses", "Refusés", _nombre),
    ("non_soumis", "Non soumis", _nombre),
)


def contexte_lisible(contexte: dict) -> list[tuple[str, str]]:
    """Les lignes (libellé, valeur) du contexte d'une demande, en clair : les
    identifiants internes et l'historique brut n'y figurent pas, une valeur
    absente non plus."""
    lecture = LECTURE_CAMPAGNE if contexte.get("objet") == "campagne" else LECTURE_MESSAGE
    lignes = []
    for cle, libelle, lire in lecture:
        valeur = contexte.get(cle)
        if valeur is None or valeur == "":
            continue
        lu = lire(valeur)
        if lu != "":
            lignes.append((libelle, lu))
    return lignes


def ticket_du_compte(client_id, ticket_id) -> Ticket | None:
    return (
        Ticket.objects.filter(client_id=client_id, id=ticket_id)
        .select_related("demandeur", "precedent")
        .first()
    )


def fil_client(ticket: Ticket) -> list:
    """Le fil tel que le client le voit : sans les notes internes."""
    return list(
        MessageTicket.objects.filter(ticket=ticket, interne=False)
        .select_related("auteur")
        .prefetch_related("pieces__fichier")
        .order_by("cree_le")
    )


def fil_agent(ticket: Ticket) -> list:
    return list(
        MessageTicket.objects.filter(ticket=ticket)
        .select_related("auteur")
        .prefetch_related("pieces__fichier")
        .order_by("cree_le")
    )


def etat_engagement(ticket: Ticket, maintenant=None) -> dict:
    """Le compteur d'engagement à cet instant, pour l'écran de l'agent."""
    maintenant = maintenant or timezone.now()
    debut = (ticket.engagement_depuis or maintenant).date()
    feries = engagement.feries_entre(debut, maintenant.date())
    regle = engagement.engagement(ticket)
    consomme = engagement.consomme(ticket, maintenant, feries)
    return {
        "delai_min": regle.delai_min,
        "continu": regle.continu,
        "niveau": regle.niveau,
        "consomme_min": consomme // 60,
        "arrete": ticket.engagement_depuis is None,
        "en_retard": engagement.en_retard(ticket, maintenant, feries),
    }
