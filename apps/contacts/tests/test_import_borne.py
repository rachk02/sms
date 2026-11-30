"""Borne du nombre de lignes d'un import (décision B6), sans base."""

from apps.contacts import imports
from apps.fichiers import services as fichiers


def test_un_import_admet_cinq_cent_mille_lignes_au_plus():
    assert imports.MAX_LIGNES == 500_000
    assert str(imports.FichierTropLong()) == (
        "Fichier trop long : 500 000 lignes au plus. Découpez-le en plusieurs fichiers."
    )


def test_la_borne_d_un_gigaoctet_decompresse_est_gardee():
    assert fichiers.DECOMPRESSE_MAX == 1024 * 1024 * 1024
