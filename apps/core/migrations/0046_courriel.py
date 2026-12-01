import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0045_evenement_traite_sans_role_applicatif"),
    ]

    operations = [
        migrations.CreateModel(
            name="Courriel",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid7, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("destinataire", models.CharField(max_length=254)),
                ("sujet", models.CharField(max_length=255)),
                ("texte", models.TextField(blank=True)),
                (
                    "etat",
                    models.CharField(
                        choices=[
                            ("EN_ATTENTE", "En attente"),
                            ("ENVOYE", "Envoyé"),
                            ("ABANDONNE", "Abandonné"),
                        ],
                        default="EN_ATTENTE",
                        max_length=10,
                    ),
                ),
                ("derniere_erreur", models.CharField(blank=True, max_length=200)),
                ("cree_le", models.DateTimeField(auto_now_add=True)),
                ("envoye_le", models.DateTimeField(blank=True, null=True)),
                ("abandonne_le", models.DateTimeField(blank=True, null=True)),
                ("efface_le", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "core_courriel",
                "indexes": [
                    models.Index(
                        condition=models.Q(("efface_le__isnull", True)),
                        fields=["etat", "abandonne_le"],
                        name="courriel_a_effacer",
                    )
                ],
            },
        ),
    ]
