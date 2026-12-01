"""Envoi des courriels transactionnels, par file, sans perte.

`envoyer` enregistre le courriel et dépose son identifiant dans la file
`courriels.sortants`, dans la transaction de l'action qui l'a décidé : un
courriel ne part jamais pour une action annulée, et n'est jamais perdu pour
une action validée. Le worker webhook l'envoie (`expedier`) ; un serveur de
courriel en panne renvoie l'ordre au palier de réessai suivant, puis au rebut,
où le courriel est marqué abandonné (`abandonner`) et reste rejouable par
`rejouer_rebut` pendant soixante-douze heures.

Le corps porte des liens à usage unique et des codes : il ne passe ni par la
boîte d'envoi, ni par RabbitMQ, ni par les journaux, et il est effacé dès
l'envoi (`effacer`, appelé aussi par l'ordonnanceur). Les journaux ne portent
que l'identifiant du courriel et son sujet.
"""

import logging
from datetime import timedelta
from smtplib import SMTPResponseException

from django.conf import settings
from django.core.mail import send_mail
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Q
from django.utils import timezone

from .models import Courriel

journal = logging.getLogger(__name__)

FILE = "courriels.sortants"
# Un courriel abandonné reste rejouable depuis le rebut pendant ce délai
# (décision du 1er décembre 2026, option a), puis son texte est effacé.
DELAI_EFFACEMENT = timedelta(hours=72)


def envoyer(destinataire: str, sujet: str, texte: str) -> str:
    """Enregistre le courriel et dépose son identifiant dans la file, dans la
    transaction en cours ; hors transaction, les deux naissent ensemble.
    Renvoie l'identifiant du courriel."""
    from .evenements import publier
    from .files import TOPOLOGIE

    courriel = Courriel(destinataire=destinataire, sujet=sujet, texte=texte)
    with transaction.atomic():
        # Insertion sans relecture : le rôle applicatif ne peut pas lire la table.
        Courriel.objects.bulk_create([courriel])
        publier(
            TOPOLOGIE.nom(FILE),
            echange=TOPOLOGIE.echange,
            objet_id=courriel.id,
            donnees={"courriel_id": str(courriel.id)},
            cle_idempotence=f"courriel:{courriel.id}",
        )
    return str(courriel.id)


def expedier(courriel_id, using: str = DEFAULT_DB_ALIAS) -> bool:
    """Envoie un courriel en attente, ou abandonné et encore rejouable. Renvoie
    vrai s'il est parti. Une erreur du serveur de courriel remonte telle
    quelle : le courriel reste en attente, son texte intact, et l'appelant le
    renvoie au palier suivant. À appeler sous un rôle qui lit la table (worker)."""
    with transaction.atomic(using=using):
        courriel = Courriel.objects.using(using).select_for_update().filter(id=courriel_id).first()
        if courriel is None:
            journal.warning("Courriel %s introuvable : rien à envoyer.", courriel_id)
            return False
        if courriel.etat == Courriel.Etat.ENVOYE:
            return False
        if courriel.efface_le is not None:
            journal.warning(
                "Courriel %s « %s » effacé avant son envoi : le rejeu est sans effet.",
                courriel.id,
                courriel.sujet,
            )
            return False
        send_mail(
            courriel.sujet, courriel.texte, settings.DEFAULT_FROM_EMAIL, [courriel.destinataire]
        )
        maintenant = timezone.now()
        courriel.etat = Courriel.Etat.ENVOYE
        courriel.envoye_le = courriel.efface_le = maintenant
        courriel.texte = ""
        courriel.derniere_erreur = ""
        courriel.save(update_fields=["etat", "envoye_le", "efface_le", "texte", "derniere_erreur"])
    journal.info("Courriel %s « %s » envoyé.", courriel.id, courriel.sujet)
    return True


def nature_de_l_erreur(erreur: BaseException) -> str:
    """Ce qu'on garde d'une erreur d'envoi : son type et le code SMTP, jamais
    son message, qui peut citer l'adresse du destinataire."""
    nature = type(erreur).__name__
    if isinstance(erreur, SMTPResponseException):
        nature += f" {erreur.smtp_code}"
    return nature[:200]


def abandonner(courriel_id, erreur: str, using: str = DEFAULT_DB_ALIAS) -> None:
    """Le dernier palier a échoué : le courriel est marqué abandonné. Son texte
    reste rejouable depuis le rebut jusqu'à son effacement."""
    Courriel.objects.using(using).filter(id=courriel_id, etat=Courriel.Etat.EN_ATTENTE).update(
        etat=Courriel.Etat.ABANDONNE, abandonne_le=timezone.now(), derniere_erreur=erreur[:200]
    )
    journal.error("Courriel %s abandonné après le dernier palier : %s.", courriel_id, erreur)


def effacer(maintenant=None, using: str = DEFAULT_DB_ALIAS) -> int:
    """Efface le texte des courriels envoyés qui le porteraient encore, et de
    ceux abandonnés depuis plus de soixante-douze heures. Renvoie leur nombre."""
    maintenant = maintenant or timezone.now()
    return (
        Courriel.objects.using(using)
        .filter(efface_le__isnull=True)
        .filter(
            Q(etat=Courriel.Etat.ENVOYE)
            | Q(etat=Courriel.Etat.ABANDONNE, abandonne_le__lte=maintenant - DELAI_EFFACEMENT)
        )
        .update(texte="", efface_le=maintenant)
    )
