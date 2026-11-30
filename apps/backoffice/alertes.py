"""Alertes portées par courriel aux agents d'exploitation (décision C4).

Deux événements du bus, publiés par des couches plus basses qui ne connaissent
pas les agents, arrivent ici par la file `backoffice.alertes` :

- `conformite.fraude.alerte`, quand une alerte anti-fraude s'ouvre ou passe en
  critique : seules les alertes critiques partent par courriel ;
- `credits.rapprochement.ecart`, chaque écart du rapprochement quotidien du
  registre de crédits.

Chaque agent actif du rôle Exploitation reçoit un courriel. Le traitement passe
par `traiter_une_fois` (worker webhook) : un événement relivré n'écrit pas deux
fois, et les courriels ne partent qu'après la validation de la transaction.
"""

import logging

from django.contrib.auth.models import Group

from apps.comptes.models import Client, Utilisateur
from apps.conformite.models import AlerteFraude
from apps.core.courriels import envoyer
from apps.credits.rapprochement import EVENEMENT as ECART_RAPPROCHEMENT

from . import roles

journal = logging.getLogger(__name__)

FILE = "backoffice.alertes"
ALERTE_FRAUDE = "conformite.fraude.alerte"
EVENEMENTS = (ALERTE_FRAUDE, ECART_RAPPROCHEMENT)


def destinataires() -> list[str]:
    """Les courriels des agents actifs du rôle Exploitation."""
    groupe = Group.objects.filter(name=roles.EXPLOITATION).first()
    if groupe is None:
        return []
    return list(
        Utilisateur.objects.filter(
            groups=groupe, is_active=True, is_staff=True, client__isnull=True
        )
        .order_by("courriel")
        .values_list("courriel", flat=True)
    )


def _sur_une_ligne(texte) -> str:
    """Un texte venu d'une saisie, ramené sur une ligne : un retour à la ligne
    dans l'objet d'un courriel ferait lever BadHeaderError à son départ."""
    return " ".join(str(texte).split())


def _raison_sociale(client_id) -> str:
    nom = Client.objects.filter(id=client_id).values_list("raison_sociale", flat=True).first()
    return nom or f"client {client_id}"


def _fraude(evenement: dict) -> tuple[str, str] | None:
    donnees = evenement.get("donnees") or {}
    if donnees.get("gravite") != AlerteFraude.Gravite.CRITIQUE:
        return None
    client = _raison_sociale(evenement.get("client_id"))
    lignes = [
        f"Une alerte anti-fraude critique est ouverte pour {client}.",
        "",
        f"Règle : {donnees.get('regle')}",
        f"Valeur constatée : {donnees.get('valeur')}",
        f"Plage : {donnees.get('plage')}",
    ]
    if donnees.get("campagne_id"):
        lignes.append(f"Campagne : {donnees['campagne_id']}")
    lignes += [
        f"Alerte : {evenement.get('objet_id')}",
        "",
        "Traitez-la dans le back-office, parmi les alertes anti-fraude.",
    ]
    return f"Alerte anti-fraude critique : {client}", "\n".join(lignes)


def _ecart(evenement: dict) -> tuple[str, str]:
    d = evenement.get("donnees") or {}
    client = d.get("client") or _raison_sociale(evenement.get("client_id"))
    texte = "\n".join(
        [
            f"Le rapprochement du registre de crédits a trouvé un écart pour {client} "
            f"({evenement.get('client_id')}).",
            "",
            f"Solde acquis : {d.get('acquis_cache')} FCFA au cache, "
            f"{d.get('acquis_registre')} FCFA au registre, écart {d.get('ecart_acquis')} FCFA.",
            f"Réservé : {d.get('reserve_cache')} FCFA au cache, "
            f"{d.get('reserve_recalcule')} FCFA recalculé, écart {d.get('ecart_reserve')} FCFA.",
            "",
            "Rien n'est corrigé automatiquement : une correction passe par une écriture "
            "d'ajustement motivée.",
        ]
    )
    return f"Écart de rapprochement du registre : {client}", texte


def prevenir(evenement: dict) -> int:
    """Prévient l'exploitation d'un événement reçu. Renvoie le nombre de
    courriels mis au départ."""
    nom = evenement.get("nom")
    if nom == ALERTE_FRAUDE:
        courriel = _fraude(evenement)
    elif nom == ECART_RAPPROCHEMENT:
        courriel = _ecart(evenement)
    else:
        journal.warning("Événement inattendu sur %s : %s.", FILE, nom)
        return 0
    if courriel is None:
        return 0
    adresses = destinataires()
    if not adresses:
        # L'alerte reste au journal applicatif et dans le back-office : elle ne
        # se perd pas, mais personne n'est prévenu par courriel.
        journal.error("Aucun agent d'exploitation actif à prévenir : %s.", courriel[0])
        return 0
    sujet, texte = courriel
    sujet = _sur_une_ligne(sujet)
    for adresse in adresses:
        envoyer(adresse, sujet, texte)
    return len(adresses)
