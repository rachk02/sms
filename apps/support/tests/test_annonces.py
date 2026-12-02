"""Annonces du bandeau du site public (décisions du 2 décembre 2026).

La table est réservée au back-office et aux workers ; le site public lit le
fichier que l'ordonnanceur publie. Publient : le super-administrateur et les
rôles Support et Exploitation. Une annonce porte au plus un lien.
"""

import json
import re
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.db import ProgrammingError, connections, transaction
from django.utils import timezone

from apps.backoffice import roles
from apps.comptes.services import creer_utilisateur
from apps.core.models import Audit
from apps.support import annonces, page_etat, services
from apps.support.models import Annonce

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])


@pytest.fixture
def agent(en_tant_que_worker):
    return creer_utilisateur(
        courriel="support@el-immeka.test",
        mot_de_passe="une-phrase-solide",
        nom="Support",
        is_staff=True,
    )


def _annonce(agent, texte="Bienvenue sur Sira.", **champs):
    champs.setdefault("debut_le", timezone.now() - timedelta(minutes=1))
    return services.enregistrer_annonce(Annonce(texte=texte, **champs), agent=agent)


@pytest.mark.parametrize(
    ("champs", "motif"),
    [
        ({"texte": "  "}, "vide"),
        ({"texte": "Texte <b>gras</b>"}, "sans balise"),
        ({"texte": "Deux\nlignes"}, "sans balise"),
        ({"libelle_lien": "Lire"}, "libellé et son adresse"),
        ({"lien": "/documentation"}, "libellé et son adresse"),
        ({"libelle_lien": "Lire", "lien": "javascript:alert(1)"}, "commence par"),
        ({"libelle_lien": "Lire", "lien": "http://exemple.bf"}, "commence par"),
        ({"libelle_lien": "Lire", "lien": "//exemple.bf"}, "commence par"),
        ({"libelle_lien": "Lire", "lien": "/une page"}, "espace"),
    ],
)
def test_les_regles_d_une_annonce(agent, champs, motif):
    champs = {"texte": "Bienvenue sur Sira.", **champs}
    with pytest.raises(services.AnnonceRefusee, match=motif):
        _annonce(agent, **champs)
    assert not Annonce.objects.exists()


def test_la_fin_suit_le_debut(agent):
    debut = timezone.now()
    with pytest.raises(services.AnnonceRefusee, match="suit son début"):
        _annonce(agent, debut_le=debut, fin_le=debut)


def test_creation_et_modification_sont_tracees(agent):
    annonce = _annonce(
        agent, texte="  Nouvelle documentation  ", libelle_lien="Lire", lien="/documentation"
    )
    assert annonce.texte == "Nouvelle documentation"
    annonce.texte = "Documentation de l'API mise à jour."
    services.enregistrer_annonce(annonce, agent=agent)

    creation, modification = Audit.objects.filter(action__startswith="support.annonce.").order_by(
        "horodatage"
    )
    assert creation.action == "support.annonce.creation" and creation.valeur_avant is None
    assert modification.action == "support.annonce.modification"
    assert modification.valeur_avant["texte"] == "Nouvelle documentation"
    assert modification.valeur_apres["texte"] == "Documentation de l'API mise à jour."
    assert modification.auteur_id == agent.pk


def test_seules_les_annonces_en_cours_sont_publiees_dans_l_ordre(agent):
    maintenant = timezone.now()
    _annonce(agent, "Deuxième", ordre=2)
    _annonce(agent, "Première", ordre=1, libelle_lien="Lire", lien="#questions")
    _annonce(agent, "Programmée", debut_le=maintenant + timedelta(hours=1))
    _annonce(
        agent,
        "Échue",
        debut_le=maintenant - timedelta(days=2),
        fin_le=maintenant - timedelta(days=1),
    )
    _annonce(agent, "Bornée", ordre=3, fin_le=maintenant + timedelta(hours=1))

    contenu = annonces.construire(maintenant)
    assert contenu["annonces"] == [
        {"texte": "Première", "libelle_lien": "Lire", "lien": "#questions"},
        {"texte": "Deuxième", "libelle_lien": "", "lien": ""},
        {"texte": "Bornée", "libelle_lien": "", "lien": ""},
    ]
    # La programmée paraît à son début, la bornée disparaît à sa fin.
    plus_tard = annonces.construire(maintenant + timedelta(hours=2))
    assert [a["texte"] for a in plus_tard["annonces"]] == ["Programmée", "Première", "Deuxième"]


def test_une_annonce_se_retire_sans_disparaitre_de_l_historique(agent):
    annonce = _annonce(agent, "À retirer")
    programmee = _annonce(agent, "Pas encore", debut_le=timezone.now() + timedelta(days=1))
    services.retirer_annonce(annonce, agent=agent)
    services.retirer_annonce(programmee, agent=agent)

    assert annonces.construire()["annonces"] == []
    assert Annonce.objects.count() == 2
    programmee.refresh_from_db()
    assert programmee.debut_le == programmee.fin_le
    with pytest.raises(services.AnnonceRefusee, match="déjà terminée"):
        services.retirer_annonce(annonce, agent=agent)
    assert Audit.objects.filter(action="support.annonce.retrait").count() == 2


def test_le_fichier_publie_est_celui_que_lit_le_site(agent, tmp_path):
    _annonce(agent, "Des crédits payés d'avance, en francs CFA.")
    depot = page_etat.DepotDossier(tmp_path)
    annonces.publier(cible=depot)
    contenu = json.loads(depot.lire("annonces.json"))
    assert contenu["version"] == 1
    assert contenu["annonces"] == [
        {"texte": "Des crédits payés d'avance, en francs CFA.", "libelle_lien": "", "lien": ""}
    ]


INSERER = (
    "INSERT INTO support_annonce (id, texte, libelle_lien, lien, ordre, debut_le, cree_le,"
    " modifie_le) VALUES (gen_random_uuid(), 'Réservée', '', '', 0, now(), now(), now())"
)


def test_le_role_applicatif_ne_lit_ni_n_ecrit_les_annonces(transactional_db):
    # Le worker écrit (il contourne la sécurité par ligne) ; le rôle applicatif,
    # celui du service web, voit la table vide et ne peut rien y écrire.
    with connections["worker"].cursor() as curseur:
        curseur.execute(INSERER)
        curseur.execute("SELECT count(*) FROM support_annonce")
        assert curseur.fetchone()[0] == 1
    with connections["default"].cursor() as curseur:
        curseur.execute("SELECT count(*) FROM support_annonce")
        assert curseur.fetchone()[0] == 0
    with pytest.raises(ProgrammingError), transaction.atomic():
        with connections["default"].cursor() as curseur:
            curseur.execute(INSERER)


def test_support_et_exploitation_publient_au_back_office_la_finance_non(
    client, en_tant_que_backoffice
):
    def agent_du_role(role, rang):
        agent = creer_utilisateur(
            courriel=f"agent{rang}@el-immeka.test",
            mot_de_passe="une-phrase-solide",
            nom=role,
            is_staff=True,
        )
        agent.groups.add(Group.objects.get(name=role))
        return agent

    maintenant = timezone.localtime()
    # Le back-office saisit date et heure dans deux champs (widget de l'administration).
    debut = {
        "debut_le_0": maintenant.strftime("%d/%m/%Y"),
        "debut_le_1": maintenant.strftime("%H:%M"),
    }
    sans_fin = {"fin_le_0": "", "fin_le_1": ""}
    for rang, role in enumerate((roles.SUPPORT, roles.EXPLOITATION)):
        client.force_login(agent_du_role(role, rang))
        reponse = client.post(
            "/admin/support/annonce/add/",
            {
                "texte": f"Annonce publiée par {role}.",
                "libelle_lien": "",
                "lien": "",
                "ordre": rang,
                **debut,
                **sans_fin,
            },
        )
        assert reponse.status_code == 302, re.findall(
            r'class="errorlist[^>]*>(.*?)</ul>', reponse.content.decode(), re.S
        )
    # Une règle refusée revient sur le formulaire, rien n'est écrit.
    reponse = client.post(
        "/admin/support/annonce/add/",
        {
            "texte": "Lien piégé",
            "libelle_lien": "Lire",
            "lien": "javascript:x",
            "ordre": 0,
            **debut,
            **sans_fin,
        },
    )
    assert reponse.status_code == 200 and "commence par" in reponse.content.decode()

    client.force_login(agent_du_role(roles.FINANCE, 9))
    assert client.get("/admin/support/annonce/add/").status_code == 403
    assert Annonce.objects.count() == 2
    assert Audit.objects.filter(action="support.annonce.creation").count() == 2
