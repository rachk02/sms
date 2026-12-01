"""Modèles abstraits partagés par tous les modules.

Aucune table ici : seulement les colonnes que chaque table métier porte.
"""

import uuid

from django.db import models


class Identifiable(models.Model):
    """Clé primaire UUID. Version 7 : ordonnée dans le temps, donc des index
    compacts sur les grosses tables, et jamais une clé séquentielle exposée."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)

    class Meta:
        abstract = True


class Horodate(models.Model):
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Base(Identifiable, Horodate):
    class Meta:
        abstract = True


class Cloisonne(models.Model):
    """Colonne `client_id` sur laquelle porte la politique de cloisonnement par
    ligne. Référence par chaîne : `core` n'importe pas `comptes`."""

    client = models.ForeignKey("comptes.Client", on_delete=models.PROTECT, related_name="+")

    class Meta:
        abstract = True


class BaseClient(Base, Cloisonne):
    class Meta:
        abstract = True


class EvenementSortant(Identifiable):
    """Boîte d'envoi des événements internes.

    `publier` y écrit dans la transaction de l'écriture métier : l'événement
    existe si et seulement si l'écriture a été validée. Le relais le publie
    ensuite sur RabbitMQ. Le rôle applicatif peut y écrire mais pas y lire.
    """

    nom = models.CharField(max_length=100)
    client_id = models.UUIDField(null=True, blank=True)
    objet_id = models.UUIDField(null=True, blank=True)
    auteur_id = models.UUIDField(null=True, blank=True)
    donnees = models.JSONField(default=dict, blank=True)
    cle_idempotence = models.CharField(max_length=100, unique=True)
    # Échange de destination : `evenements` pour le bus, `sms` pour déposer un
    # message dans une file de trafic (le nom sert alors de clé de routage).
    echange = models.CharField(max_length=100, default="evenements")
    cree_le = models.DateTimeField(auto_now_add=True)
    publie_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "core_evenement_sortant"
        indexes = [
            models.Index(
                fields=["cree_le"],
                condition=models.Q(publie_le__isnull=True),
                name="evenement_a_publier",
            )
        ]

    def __str__(self):
        return self.nom


class Courriel(Identifiable):
    """Un courriel à envoyer, en attendant le worker qui l'envoie (décision du
    1er décembre 2026 : aucun courriel perdu quand le serveur de courriel
    tombe).

    La file `courriels.sortants` ne porte que l'identifiant : le corps, qui
    contient des liens à usage unique et des codes, ne passe ni par la boîte
    d'envoi, ni par RabbitMQ, ni par le rebut. Il est effacé dès l'envoi, et
    soixante-douze heures après l'abandon d'un courriel jamais parti. Comme la
    boîte d'envoi, la table n'accepte du rôle applicatif que l'insertion ; le
    worker, qui contourne le cloisonnement, la lit et l'écrit.
    """

    class Etat(models.TextChoices):
        EN_ATTENTE = "EN_ATTENTE", "En attente"
        ENVOYE = "ENVOYE", "Envoyé"
        ABANDONNE = "ABANDONNE", "Abandonné"

    destinataire = models.CharField(max_length=254)
    sujet = models.CharField(max_length=255)
    texte = models.TextField(blank=True)
    etat = models.CharField(max_length=10, choices=Etat, default=Etat.EN_ATTENTE)
    # Nature de l'erreur seulement, jamais le corps ni l'adresse.
    derniere_erreur = models.CharField(max_length=200, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    envoye_le = models.DateTimeField(null=True, blank=True)
    abandonne_le = models.DateTimeField(null=True, blank=True)
    efface_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "core_courriel"
        indexes = [
            models.Index(
                fields=["etat", "abandonne_le"],
                condition=models.Q(efface_le__isnull=True),
                name="courriel_a_effacer",
            )
        ]

    def __str__(self):
        return f"{self.sujet} ({self.get_etat_display()})"


class EvenementTraite(models.Model):
    """Trace des événements déjà traités, par consommateur. Écrite dans la même
    transaction que le traitement : un événement relivré après un traitement
    validé est reconnu et ignoré."""

    pk = models.CompositePrimaryKey("consommateur", "cle_idempotence")
    consommateur = models.CharField(max_length=100)
    cle_idempotence = models.CharField(max_length=100)
    traite_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "core_evenement_traite"

    def __str__(self):
        return f"{self.consommateur} {self.cle_idempotence}"


class AuditEcritureSeuleError(Exception):
    pass


class AuditQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AuditEcritureSeuleError("core_audit est en écriture seule.")

    def delete(self):
        raise AuditEcritureSeuleError("core_audit est en écriture seule.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise AuditEcritureSeuleError("core_audit est en écriture seule.")


class Audit(Identifiable):
    """Journal d'audit des actions touchant à l'argent, aux accès ou à la
    conformité (fiche F-43). Dans `core` pour que tout module audite dans la
    transaction même de son action (décision du 30 septembre 2026). En ajout
    seul : le modèle et un déclencheur PostgreSQL refusent toute modification
    et toute suppression, pour tous les rôles."""

    # Références par UUID simple, sans clé étrangère (décision B3 du 9 novembre
    # 2026) : le journal d'audit d'une action ne bloque ni ne suit la
    # suppression ou la fusion de l'auteur ou du compte. La cohérence est tenue
    # par les services, comme pour les autres références vers un module plus haut.
    auteur_id = models.UUIDField(null=True, blank=True, db_index=True)
    # Le compte client concerné, s'il y en a un : sert à remettre au client
    # l'extrait qui le regarde, sans rien lui montrer des autres.
    client_id = models.UUIDField(null=True, blank=True, db_index=True)
    action = models.CharField(max_length=100)
    objet_type = models.CharField(max_length=100)
    objet_id = models.CharField(max_length=100)
    valeur_avant = models.JSONField(null=True, blank=True)
    valeur_apres = models.JSONField(null=True, blank=True)
    motif = models.TextField(blank=True)
    adresse_ip = models.GenericIPAddressField(null=True, blank=True)
    horodatage = models.DateTimeField(auto_now_add=True)

    objects = AuditQuerySet.as_manager()

    class Meta:
        db_table = "core_audit"
        ordering = ["-horodatage"]
        indexes = [
            models.Index(fields=["objet_type", "objet_id"], name="audit_objet"),
            models.Index(fields=["client_id", "-horodatage"], name="audit_client_date"),
            models.Index(fields=["action", "-horodatage"], name="audit_action_date"),
        ]

    def __str__(self):
        return f"{self.horodatage:%Y-%m-%d %H:%M} {self.action}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AuditEcritureSeuleError("core_audit est en écriture seule.")
        kwargs["force_insert"] = True
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AuditEcritureSeuleError("core_audit est en écriture seule.")
