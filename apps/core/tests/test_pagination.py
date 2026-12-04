"""Taille de page choisie dans une liste, et curseur (lot 1 des maquettes)."""

import uuid
from datetime import UTC, datetime

import pytest

from apps.core import pagination


def test_les_tailles_proposees_et_le_defaut():
    assert [code for code, _ in pagination.CHOIX] == ["10", "20", "50", "100", "tous"]
    assert pagination.taille_page("20", 50) == pagination.Taille("20", 20)
    # Une valeur hors liste ne lit pas plus : elle retombe sur le défaut.
    for valeur in (None, "", "7", "100000", "-1"):
        assert pagination.taille_page(valeur, 50) == pagination.Taille("50", 50)


def test_tous_s_arrete_au_plafond_d_affichage():
    taille = pagination.taille_page("tous", 50)
    assert taille.tous and taille.lignes == pagination.PLAFOND == 10_000


def test_le_curseur_se_relit_et_refuse_d_etre_trafique():
    instant, identifiant = datetime(2026, 12, 4, 10, 30, tzinfo=UTC), uuid.uuid7()
    assert pagination.decoder(pagination.coder(instant, identifiant)) == (instant, identifiant)
    with pytest.raises(pagination.CurseurInvalide):
        pagination.decoder("xyz")
