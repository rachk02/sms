"""Rapprochement à heure fixe (décision C3) : 02 h 00, heure de Ouagadougou,
une fois par jour, sans répétition après un redémarrage. Sans base ni Redis :
le dernier passage publié est simulé."""

from datetime import UTC, datetime

import pytest

from apps.credits import rapprochement


def _instant(jour, heure, minute=0, seconde=0):
    # Ouagadougou est à UTC+0 toute l'année.
    return datetime(2026, 11, jour, heure, minute, seconde, tzinfo=UTC)


@pytest.mark.parametrize(
    ("maintenant", "attendue"),
    [
        (_instant(30, 2), _instant(30, 2)),
        (_instant(30, 14, 30), _instant(30, 2)),
        (_instant(30, 23, 59, 59), _instant(30, 2)),
        (_instant(30, 1, 59, 59), _instant(29, 2)),
        (_instant(30, 0), _instant(29, 2)),
    ],
)
def test_l_echeance_est_la_derniere_heure_fixe_atteinte(maintenant, attendue):
    assert rapprochement.echeance(maintenant) == attendue


def _dernier_passage(monkeypatch, instant):
    valeur = None if instant is None else {"le": int(instant.timestamp()), "ecarts": 0}
    monkeypatch.setattr(rapprochement, "dernier", lambda: valeur)


def test_sans_passage_connu_le_rapprochement_est_du(monkeypatch):
    _dernier_passage(monkeypatch, None)
    assert rapprochement.est_du(_instant(30, 10))


def test_un_redemarrage_dans_la_journee_ne_le_relance_pas(monkeypatch):
    # Passé à 02 h 00 ; l'ordonnanceur redémarre à 10 h 00, puis à 23 h 00.
    _dernier_passage(monkeypatch, _instant(30, 2, 0, 30))
    assert not rapprochement.est_du(_instant(30, 10))
    assert not rapprochement.est_du(_instant(30, 23))
    # Avant 02 h 00 le lendemain, toujours rien ; à 02 h 00, il est dû.
    assert not rapprochement.est_du(_instant(30, 23, 59, 59))
    assert rapprochement.est_du(datetime(2026, 12, 1, 2, 0, tzinfo=UTC))


def test_il_part_a_deux_heures_et_pas_avant(monkeypatch):
    _dernier_passage(monkeypatch, _instant(29, 2, 0, 5))
    assert not rapprochement.est_du(_instant(30, 1, 59, 59))
    assert rapprochement.est_du(_instant(30, 2, 0, 0))


def test_un_passage_manque_se_rattrape_une_fois_au_demarrage(monkeypatch):
    # Ordonnanceur arrêté de la veille au soir à 09 h 00 : le passage de 02 h 00
    # n'a pas eu lieu, il est dû au démarrage ; une fois fait, il ne l'est plus.
    _dernier_passage(monkeypatch, _instant(29, 2))
    assert rapprochement.est_du(_instant(30, 9))
    _dernier_passage(monkeypatch, _instant(30, 9))
    assert not rapprochement.est_du(_instant(30, 9, 1))
