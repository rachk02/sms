"""verifier_base --production : aucun droit TRUNCATE hors le propriétaire.

La base des tests a TRUNCATE pour ses rôles, qui la remettent à zéro entre
deux tests : le contrôle doit le voir. Retiré, puis rendu, le contrôle passe.

verifier_base, toujours : le rôle applicatif n'a que INSERT sur les courriels
et rien sur les clés traitées.
"""

import pytest
from django.db import connections

from apps.backoffice.management.commands.verifier_base import (
    fautes_de_droits,
    fautes_de_production,
)

pytestmark = pytest.mark.django_db(
    transaction=True, databases=["default", "worker", "proprietaire"]
)

ACCORDS = """
SELECT c.relname, r.rolname
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN LATERAL aclexplode(c.relacl) a
JOIN pg_roles r ON r.oid = a.grantee
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
  AND a.privilege_type = 'TRUNCATE' AND a.grantee <> c.relowner
"""


def test_la_production_refuse_truncate_accorde_hors_le_proprietaire():
    fautes = fautes_de_production()
    assert fautes
    assert any("dont le registre de crédits ou l'audit" in faute for faute in fautes)


def test_sans_truncate_hors_le_proprietaire_le_controle_passe():
    with connections["proprietaire"].cursor() as curseur:
        curseur.execute(ACCORDS)
        accords = curseur.fetchall()
        try:
            for table, role in accords:
                curseur.execute(f'REVOKE TRUNCATE ON "{table}" FROM "{role}"')
            assert fautes_de_production() == []
        finally:
            # Rendu, sans quoi la remise à zéro des tests suivants échouerait.
            for table, role in accords:
                curseur.execute(f'GRANT TRUNCATE ON "{table}" TO "{role}"')


def test_le_role_applicatif_n_a_que_l_insertion_sur_les_courriels():
    assert fautes_de_droits() == []
    role = connections["default"].settings_dict["USER"]
    with connections["proprietaire"].cursor() as curseur:
        curseur.execute(f'GRANT SELECT ON core_courriel TO "{role}"')
        try:
            assert fautes_de_droits() == [
                f"core_courriel : SELECT accordé à {role}, soumis au cloisonnement"
            ]
        finally:
            curseur.execute(f'REVOKE SELECT ON core_courriel FROM "{role}"')
