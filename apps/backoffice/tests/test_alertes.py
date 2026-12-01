"""Alertes portées par courriel aux agents d'exploitation (décision C4).

Sous le rôle des workers, comme le worker webhook qui consomme la file
`backoffice.alertes`. L'événement est donné tel que le relais le publie.
"""

import uuid

import pytest
from django.contrib.auth.models import Group
from django.core import mail

from apps.backoffice import alertes, roles
from apps.comptes.models import Client
from apps.comptes.services import creer_client, creer_utilisateur
from apps.core.evenements import traiter_une_fois

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])


@pytest.fixture
def agents(en_tant_que_worker):
    def agent(courriel, role=None, *, actif=True, superutilisateur=False):
        utilisateur = creer_utilisateur(
            courriel=courriel,
            mot_de_passe="une-phrase-solide",
            nom=courriel,
            is_staff=True,
            is_superuser=superutilisateur,
        )
        if role:
            utilisateur.groups.add(Group.objects.get(name=role))
        if not actif:
            type(utilisateur).objects.filter(pk=utilisateur.pk).update(is_active=False)
        return utilisateur

    agent("exploitation-b@el-immeka.test", roles.EXPLOITATION)
    agent("exploitation-a@el-immeka.test", roles.EXPLOITATION)
    agent("parti@el-immeka.test", roles.EXPLOITATION, actif=False)
    agent("support@el-immeka.test", roles.SUPPORT)
    agent("finance@el-immeka.test", roles.FINANCE)
    agent("super@el-immeka.test", superutilisateur=True)
    return ["exploitation-a@el-immeka.test", "exploitation-b@el-immeka.test"]


@pytest.fixture
def compte(en_tant_que_worker):
    return creer_client(raison_sociale="Faso Riz SA", forme=Client.Forme.SOCIETE)


def _fraude(compte, gravite):
    return {
        "nom": alertes.ALERTE_FRAUDE,
        "client_id": str(compte.id),
        "objet_id": str(uuid.uuid4()),
        "donnees": {
            "regle": "VOLUME_HORAIRE",
            "gravite": gravite,
            "plage": "2026-11-30T14",
            "campagne_id": None,
            "valeur": 12_000,
            "details": {},
        },
        "cle_idempotence": str(uuid.uuid7()),
    }


def _ecart(compte):
    return {
        "nom": alertes.ECART_RAPPROCHEMENT,
        "client_id": str(compte.id),
        "objet_id": str(compte.id),
        "donnees": {
            "client": "Faso Riz SA",
            "acquis_cache": 10_001,
            "acquis_registre": 10_000,
            "ecart_acquis": 1,
            "reserve_cache": 0,
            "reserve_recalcule": 0,
            "ecart_reserve": 0,
        },
        "cle_idempotence": str(uuid.uuid7()),
    }


def _traiter(evenement) -> bool:
    return traiter_une_fois(
        alertes.FILE, evenement["cle_idempotence"], lambda: alertes.prevenir(evenement)
    )


def test_seuls_les_agents_d_exploitation_actifs_sont_destinataires(agents):
    assert alertes.destinataires() == agents


def test_une_alerte_de_fraude_critique_part_a_chaque_agent_d_exploitation(
    agents, compte, livrer_courriels
):
    assert _traiter(_fraude(compte, "CRITIQUE"))
    livrer_courriels()
    assert sorted(m.to[0] for m in mail.outbox) == agents
    courriel = mail.outbox[0]
    assert courriel.subject == "Alerte anti-fraude critique : Faso Riz SA"
    assert "VOLUME_HORAIRE" in courriel.body and "12000" in courriel.body


def test_une_alerte_de_fraude_non_critique_ne_part_pas(agents, compte, livrer_courriels):
    assert _traiter(_fraude(compte, "ALERTE"))
    livrer_courriels()
    assert not mail.outbox


def test_un_ecart_de_rapprochement_part_a_chaque_agent_d_exploitation(
    agents, compte, livrer_courriels
):
    assert _traiter(_ecart(compte))
    livrer_courriels()
    assert sorted(m.to[0] for m in mail.outbox) == agents
    courriel = mail.outbox[0]
    assert courriel.subject == "Écart de rapprochement du registre : Faso Riz SA"
    assert "10001 FCFA au cache, 10000 FCFA au registre, écart 1 FCFA" in courriel.body


def test_une_raison_sociale_sur_deux_lignes_ne_casse_pas_l_objet(agents, compte, livrer_courriels):
    evenement = _ecart(compte)
    evenement["donnees"]["client"] = "Faso\r\nBcc: tiers@exemple.test"
    assert _traiter(evenement)
    livrer_courriels()
    assert mail.outbox[0].subject == (
        "Écart de rapprochement du registre : Faso Bcc: tiers@exemple.test"
    )
    assert all(m.to[0] in agents and not m.bcc for m in mail.outbox)


def test_un_evenement_relivre_ne_part_qu_une_fois(agents, compte, livrer_courriels):
    evenement = _ecart(compte)
    assert _traiter(evenement)
    assert not _traiter(evenement)
    livrer_courriels()
    assert len(mail.outbox) == len(agents)


def test_sans_agent_d_exploitation_l_alerte_est_journalisee(
    en_tant_que_worker, compte, caplog, livrer_courriels
):
    assert _traiter(_ecart(compte))
    livrer_courriels()
    assert not mail.outbox
    assert "Aucun agent d'exploitation actif" in caplog.text
