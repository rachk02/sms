"""Rétention du journal (décision B5) : purge par partition mensuelle, inactive
tant que `JOURNAL_RETENTION_MOIS` n'est pas réglé, jamais sous douze mois."""

import logging
from datetime import UTC, date, datetime

import pytest
from django.db import connections
from django.test import override_settings

from apps.journal import services


@pytest.mark.parametrize("valeur", ["", "   ", None])
def test_sans_reglage_la_retention_n_est_pas_definie(valeur):
    with override_settings(JOURNAL_RETENTION_MOIS=valeur):
        assert services.retention_mois() is None


@pytest.mark.parametrize("valeur", ["11", "0", "-12", "douze", "12.5", "١٢", "1e2"])
def test_une_retention_illisible_ou_sous_douze_mois_est_refusee(valeur):
    with (
        override_settings(JOURNAL_RETENTION_MOIS=valeur),
        pytest.raises(services.RetentionInvalide),
    ):
        services.retention_mois()


@pytest.mark.parametrize(("valeur", "attendu"), [("12", 12), (" 24 ", 24)])
def test_une_retention_d_au_moins_douze_mois_est_lue(valeur, attendu):
    with override_settings(JOURNAL_RETENTION_MOIS=valeur):
        assert services.retention_mois() == attendu


@pytest.mark.parametrize(
    ("maintenant", "mois", "limite"),
    [
        # Le 30 novembre 2026 : novembre, entamé, et les douze mois pleins de
        # novembre 2025 à octobre 2026 restent ; octobre 2025 part.
        (datetime(2026, 11, 30, 23, 59, tzinfo=UTC), 12, date(2025, 11, 1)),
        (datetime(2026, 11, 1, 0, 0, tzinfo=UTC), 12, date(2025, 11, 1)),
        (datetime(2026, 1, 15, tzinfo=UTC), 12, date(2025, 1, 1)),
        (datetime(2026, 1, 15, tzinfo=UTC), 13, date(2024, 12, 1)),
        (datetime(2026, 11, 30, tzinfo=UTC), 36, date(2023, 11, 1)),
    ],
)
def test_la_limite_garde_le_mois_entame_et_les_mois_pleins_regles(maintenant, mois, limite):
    assert services.limite_de_retention(mois, maintenant) == limite


def test_sans_identifiants_du_proprietaire_rien_n_est_efface(settings, caplog):
    # L'ordonnanceur tourne sous le rôle worker : en production, la connexion du
    # propriétaire peut lui manquer. La purge le dit et n'efface rien.
    settings.DATABASES = {
        alias: reglages for alias, reglages in settings.DATABASES.items() if alias != "proprietaire"
    }
    settings.JOURNAL_RETENTION_MOIS = "12"
    with caplog.at_level(logging.ERROR):
        assert services.purger_partitions_anciennes() == []
    assert "POSTGRES_PROPRIETAIRE_USER" in caplog.text


def test_seules_les_partitions_au_nom_attendu_sont_lues():
    assert services._mois_de_partition("journal_message", "journal_message_2025_10") == date(
        2025, 10, 1
    )
    assert services._mois_de_partition("journal_message", "journal_message_defaut") is None
    assert services._mois_de_partition("journal_message", "journal_evenement_2025_10") is None


def _creer(table: str, mois: date) -> str:
    with connections["proprietaire"].cursor() as curseur:
        curseur.execute("SELECT journal_creer_partition(%s::regclass, %s::date)", [table, mois])
        return curseur.fetchone()[0]


def _partitions(table: str) -> set[str]:
    with connections["proprietaire"].cursor() as curseur:
        curseur.execute(services.PARTITIONS, [table])
        return {ligne[0] for ligne in curseur.fetchall()}


@pytest.fixture
def anciennes():
    """Pour chaque table, une partition d'un mois avant la limite de douze mois
    et une partition du plus ancien mois gardé."""
    limite = services.limite_de_retention(12)
    avant = date(limite.year - (limite.month == 1), (limite.month - 2) % 12 + 1, 1)
    return {
        table: (_creer(table, avant), _creer(table, limite))
        for table in services.TABLES_PARTITIONNEES
    }


@pytest.mark.django_db(databases=["default", "proprietaire"])
def test_sans_reglage_aucune_partition_n_est_effacee(anciennes):
    with override_settings(JOURNAL_RETENTION_MOIS=""):
        assert services.purger_partitions_anciennes() == []
    for table, (vieille, gardee) in anciennes.items():
        assert {vieille, gardee} <= _partitions(table)


@pytest.mark.django_db(databases=["default", "proprietaire"])
def test_une_retention_sous_douze_mois_n_efface_rien_et_le_dit(anciennes, caplog):
    with override_settings(JOURNAL_RETENTION_MOIS="6"), caplog.at_level(logging.ERROR):
        assert services.purger_partitions_anciennes() == []
    assert "12 mois au moins" in caplog.text
    for table, (vieille, gardee) in anciennes.items():
        assert {vieille, gardee} <= _partitions(table)


@pytest.mark.django_db(databases=["default", "proprietaire"])
def test_les_partitions_au_dela_de_la_retention_sont_effacees(anciennes):
    with override_settings(JOURNAL_RETENTION_MOIS="12"):
        effacees = services.purger_partitions_anciennes()
    for table, (vieille, gardee) in anciennes.items():
        assert vieille in effacees
        presentes = _partitions(table)
        assert vieille not in presentes
        assert gardee in presentes
    # Le mois courant et les mois à venir restent.
    assert set(services.creer_partitions_a_venir()) <= _partitions("journal_message") | _partitions(
        "journal_evenement"
    )
    # Rejouée, la purge ne trouve plus rien.
    with override_settings(JOURNAL_RETENTION_MOIS="12"):
        assert services.purger_partitions_anciennes() == []
