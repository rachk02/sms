"""Accès à la table des courriels à envoyer (décision du 1er décembre 2026).

Comme la boîte d'envoi des événements (0005) : ce n'est pas une table métier,
elle porte les courriels de tous les clients et ceux des agents. Le rôle
applicatif doit pouvoir y écrire, dans la transaction de l'action qui décide le
courriel, sans jamais pouvoir y relire un corps, qui porte des liens à usage
unique et des codes. Une seule politique, pour INSERT : toute autre opération
voit zéro ligne. Le worker, qui contourne la politique, lit, envoie et efface.
"""

from django.db import migrations

ACTIVER = [
    "ALTER TABLE core_courriel ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE core_courriel FORCE ROW LEVEL SECURITY",
    "CREATE POLICY core_courriel_ecriture ON core_courriel FOR INSERT WITH CHECK (true)",
]

DESACTIVER = [
    "DROP POLICY core_courriel_ecriture ON core_courriel",
    "ALTER TABLE core_courriel NO FORCE ROW LEVEL SECURITY",
    "ALTER TABLE core_courriel DISABLE ROW LEVEL SECURITY",
]


class Migration(migrations.Migration):
    dependencies = [("core", "0046_courriel")]

    operations = [migrations.RunSQL(sql=ACTIVER, reverse_sql=DESACTIVER)]
