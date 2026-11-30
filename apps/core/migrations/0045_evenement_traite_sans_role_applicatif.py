"""Le rôle applicatif perd ses droits sur `core_evenement_traite` (décision B4
du 9 novembre 2026).

Seuls les consommateurs d'événements écrivent dans cette table, par
`apps.core.evenements.traiter_une_fois`, et tous tournent dans des workers,
sous le rôle worker : le service web ne s'en sert pas. Recensement du
30 novembre 2026 : `workers/accuses.py` (quatre abonnements),
`workers/webhook.py` (événements des clients, alertes de l'exploitation) et
`apps.core.bus.traiter_message`, appelé par aucun service.

La migration ne nomme aucun rôle, leurs noms dépendant de l'environnement :
elle retire lecture et écriture à tout rôle qui en a sur la table, n'en est pas
le propriétaire et ne contourne pas le cloisonnement (sans BYPASSRLS), soit le
rôle applicatif. Le rôle worker et celui du back-office, qui le contournent,
gardent leurs droits. TRUNCATE n'est pas touché : il n'est accordé que sur le
poste de développement, pour remettre à zéro la base des tests.

Aucune politique de cloisonnement n'est touchée.
"""

from django.db import migrations

ROLES_SOUMIS = """
SELECT DISTINCT r.rolname
FROM pg_class c
CROSS JOIN LATERAL aclexplode(c.relacl) a
JOIN pg_roles r ON r.oid = a.grantee
WHERE c.oid = '{table}'::regclass
  AND a.grantee <> c.relowner
  AND a.privilege_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE')
  AND NOT r.rolbypassrls
"""

RETIRER = f"""
DO $$
DECLARE role_soumis text;
BEGIN
    FOR role_soumis IN {ROLES_SOUMIS.format(table="core_evenement_traite")} LOOP
        EXECUTE format(
            'REVOKE SELECT, INSERT, UPDATE, DELETE ON core_evenement_traite FROM %I',
            role_soumis
        );
    END LOOP;
END $$;
"""

# Retour arrière : rend les droits aux rôles soumis au cloisonnement qui en ont
# sur la boîte d'envoi voisine, `core_evenement_sortant`.
RENDRE = f"""
DO $$
DECLARE role_soumis text;
BEGIN
    FOR role_soumis IN {ROLES_SOUMIS.format(table="core_evenement_sortant")} LOOP
        EXECUTE format(
            'GRANT SELECT, INSERT, UPDATE, DELETE ON core_evenement_traite TO %I',
            role_soumis
        );
    END LOOP;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0044_audit_sans_cles_etrangeres"),
    ]

    operations = [migrations.RunSQL(RETIRER, RENDRE)]
