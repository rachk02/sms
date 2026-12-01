"""Le rôle applicatif ne garde que INSERT sur `core_courriel` (revue du
1er décembre 2026).

La politique de 0047 lui fait déjà voir zéro ligne. Le retrait des droits
ajoute une seconde barrière : une lecture, une modification ou une suppression
par le service web échoue en refus de droit, au lieu de rendre zéro ligne, et
une politique ajoutée par erreur plus tard n'ouvrirait pas les corps des
courriels. L'insertion de `apps.core.courriels.envoyer` n'a besoin d'aucun
autre droit : l'identifiant est tiré côté Python, sans RETURNING.

Comme 0045, la migration ne nomme aucun rôle : elle vise tout rôle qui a des
droits sur la table, n'en est pas le propriétaire et ne contourne pas le
cloisonnement (sans BYPASSRLS), soit le rôle applicatif. Le worker et le
back-office gardent leurs droits. TRUNCATE n'est pas touché (voir 0045).

Aucune politique de cloisonnement n'est touchée.
"""

from django.db import migrations

ROLES_SOUMIS = """
SELECT DISTINCT r.rolname
FROM pg_class c
CROSS JOIN LATERAL aclexplode(c.relacl) a
JOIN pg_roles r ON r.oid = a.grantee
WHERE c.oid = 'core_courriel'::regclass
  AND a.grantee <> c.relowner
  AND a.privilege_type = 'INSERT'
  AND NOT r.rolbypassrls
"""

RETIRER = f"""
DO $$
DECLARE role_soumis text;
BEGIN
    FOR role_soumis IN {ROLES_SOUMIS} LOOP
        EXECUTE format('REVOKE SELECT, UPDATE, DELETE ON core_courriel FROM %I', role_soumis);
    END LOOP;
END $$;
"""

RENDRE = f"""
DO $$
DECLARE role_soumis text;
BEGIN
    FOR role_soumis IN {ROLES_SOUMIS} LOOP
        EXECUTE format('GRANT SELECT, UPDATE, DELETE ON core_courriel TO %I', role_soumis);
    END LOOP;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0047_cloisonnement_courriel")]

    operations = [migrations.RunSQL(RETIRER, RENDRE)]
