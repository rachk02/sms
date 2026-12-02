"""Annonces du bandeau du site public : réservées aux workers et au back-office.

Table de la plateforme, sans `client_id`. Sécurité par ligne activée et forcée,
sans aucune politique : le rôle applicatif n'en voit aucune ligne. Le
back-office les écrit, l'ordonnanceur les lit pour publier le fichier que lit
le site public (décision du 2 décembre 2026, comme la page d'état en 0039).
"""

from django.db import migrations

TABLE = "support_annonce"

ACTIVER = [
    f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY",
    f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY",
]
DESACTIVER = [
    f"ALTER TABLE {TABLE} NO FORCE ROW LEVEL SECURITY",
    f"ALTER TABLE {TABLE} DISABLE ROW LEVEL SECURITY",
]


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0048_courriel_insertion_seule"),
        ("support", "0003_annonces"),
    ]

    operations = [migrations.RunSQL(sql=ACTIVER, reverse_sql=DESACTIVER)]
