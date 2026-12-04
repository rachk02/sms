"""Parcours de rechargement en ligne (T-86).

Le test lit la base par la connexion du worker : sous le rôle applicatif, sans
client posé, le cloisonnement lui masquerait tout.
"""

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.test import override_settings
from django.utils import timezone

from apps.comptes.models import Client, Utilisateur
from apps.comptes.services import creer_client, creer_utilisateur
from apps.core.redis import client_redis
from apps.credits.models import Ecriture
from apps.paiements import fournisseurs, services
from apps.paiements.models import Facture, Reglage, Transaction

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

Etat = Transaction.Etat


@pytest.fixture(autouse=True)
def simulateur():
    def vider():
        redis = client_redis()
        for cle in redis.scan_iter("sms:paiements:simule:*"):
            redis.delete(cle)

    vider()
    with override_settings(PAIEMENTS_SIMULATEUR=True):
        yield
    vider()


def _membre(role=Utilisateur.Role.ADMIN, courriel="admin@fasoriz.bf"):
    compte = creer_client(raison_sociale="Faso Riz SA", forme=Client.Forme.SOCIETE)
    return creer_utilisateur(
        courriel=courriel,
        mot_de_passe="x-1234-abcd",
        nom="Awa",
        client=compte,
        role=role,
        courriel_verifie_le=timezone.now(),
    )


def test_les_credits_s_achetent_par_multiples_qui_tombent_juste():
    avec_tva = Reglage(tva_active=True, taux_tva=18)
    assert services.pas_d_achat(avec_tva) == 50
    assert services.montants(10_000, avec_tva) == services.Montants(10_000, 1_800, 11_800)
    assert services.montants(50, avec_tva) == services.Montants(50, 9, 59)
    for refuse in (125, 0, -50, True):
        with pytest.raises(services.RechargementRefuse):
            services.montants(refuse, avec_tva)

    sans_tva = Reglage(tva_active=False, taux_tva=18)
    assert services.pas_d_achat(sans_tva) == 1
    assert services.montants(125, sans_tva) == services.Montants(125, 0, 125)

    bornes = Reglage(tva_active=True, taux_tva=18, credits_min=1_000, credits_max=5_000)
    for hors in (950, 5_050):
        with pytest.raises(services.RechargementRefuse):
            services.montants(hors, bornes)


def test_un_paiement_confirme_navigateur_ferme_est_credite_par_la_relance(
    en_tant_que_worker, livrer_courriels
):
    """Le client a payé puis fermé son navigateur, et le rappel s'est perdu : la
    relance de l'ordonnanceur interroge le fournisseur, crédite et prévient."""
    membre = _membre()
    transaction_, adresse = services.initier(
        membre.client, credits_ht=10_000, fournisseur_nom="simule", auteur=membre
    )
    assert transaction_.etat == Etat.EN_ATTENTE and transaction_.montant == 11_800
    assert adresse == f"/paiements/simulateur/{transaction_.reference_transaction}"
    services.relancer()
    assert not Ecriture.objects.filter(client_id=membre.client_id).exists()

    fournisseurs.simuler(transaction_.reference_transaction, montant=11_800, etat="CONFIRME")
    services.relancer()

    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME
    (achat,) = Ecriture.objects.filter(client_id=membre.client_id, type=Ecriture.Type.ACHAT)
    assert achat.montant == 10_000
    livrer_courriels()
    (courriel,) = mail.outbox
    assert courriel.to == [membre.courriel] and "10000 FCFA de crédits" in courriel.body


def test_au_dela_du_delai_le_paiement_expire_puis_se_reprend(en_tant_que_worker):
    membre = _membre()
    transaction_, _ = services.initier(
        membre.client, credits_ht=1_000, fournisseur_nom="simule", auteur=membre
    )
    assert services.relancer(maintenant=transaction_.expire_le + timedelta(seconds=1)) == 1
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EXPIRE

    # Confirmé ensuite chez le fournisseur : un rappel tardif le reprend.
    fournisseurs.simuler(transaction_.reference_transaction, montant=1_180, etat="CONFIRME")
    services.verifier("SIMULE", transaction_.reference_transaction)
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME


def test_paye_apres_le_delai_sans_rappel_la_reprise_le_credite(en_tant_que_worker):
    membre = _membre()
    transaction_, _ = services.initier(
        membre.client, credits_ht=1_000, fournisseur_nom="simule", auteur=membre
    )
    apres = transaction_.expire_le + timedelta(minutes=1)
    services.relancer(maintenant=apres)
    fournisseurs.simuler(transaction_.reference_transaction, montant=1_180, etat="CONFIRME")

    services.relancer(maintenant=apres)  # relance ordinaire : l'expiré n'est pas revu
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.EXPIRE

    services.relancer(maintenant=apres, reprendre_expires=True)
    transaction_.refresh_from_db()
    assert transaction_.etat == Etat.CONFIRME
    assert Ecriture.objects.filter(client_id=membre.client_id, montant=1_000).exists()

    # Au-delà d'un jour, plus de reprise automatique.
    assert services.relancer(maintenant=apres + timedelta(days=2), reprendre_expires=True) == 0


def test_la_page_d_attente_s_arrete_au_delai_et_dit_l_etat_reel(client):
    membre = _membre()
    client.force_login(membre)
    reponse = client.post("/paiements/recharger", {"credits": "1000", "fournisseur": "simule"})
    transaction_ = Transaction.objects.using("worker").get()
    assert reponse["Location"] == f"/paiements/simulateur/{transaction_.reference_transaction}"

    # Le client paie, mais le rappel du fournisseur se perd.
    retour = client.post(f"{reponse['Location']}/choix", {"choix": "payer_sans_rappel"})
    assert retour["Location"] == f"/paiements/{transaction_.id}"
    page = client.get(retour["Location"]).content.decode()
    assert "En attente de la confirmation" in page and "hx-get" in page

    Transaction.objects.using("worker").filter(id=transaction_.id).update(
        expire_le=timezone.now() - timedelta(seconds=1)
    )
    fragment = client.get(f"/paiements/{transaction_.id}/fragments/statut").content.decode()
    assert "Toujours sans confirmation" in fragment and "hx-get" not in fragment
    assert "Faire un autre rechargement" in fragment


def test_seul_un_administrateur_recharge_et_le_simulateur_coupe_disparait(client):
    utilisateur = _membre(role=Utilisateur.Role.UTILISATEUR, courriel="u@fasoriz.bf")
    client.force_login(utilisateur)
    assert client.get("/paiements/recharger").status_code == 403

    fournisseurs.simuler("SIM-0001", montant=1_180, etat="EN_ATTENTE")
    assert client.get("/paiements/simulateur/SIM-0001").status_code == 200
    with override_settings(PAIEMENTS_SIMULATEUR=False):
        assert client.get("/paiements/simulateur/SIM-0001").status_code == 404
        assert (
            client.post("/paiements/simulateur/SIM-0001/choix", {"choix": "payer"}).status_code
            == 404
        )


def test_le_back_office_coupe_la_tva_et_c_est_trace(en_tant_que_worker):
    from apps.core.models import Audit

    services.regler(Reglage(tva_active=False, taux_tva=18), agent=None)

    assert services.montants(125) == services.Montants(125, 0, 125)
    (trace,) = Audit.objects.filter(action="paiements.reglage.modifie")
    assert trace.valeur_avant is None and trace.valeur_apres["tva_active"] is False


def test_la_confirmation_ne_part_pas_vers_un_initiateur_retire(
    en_tant_que_worker, livrer_courriels
):
    """L'initiateur retiré du compte avant la confirmation ne la reçoit pas :
    elle va aux administrateurs actifs du compte."""
    from apps.comptes.services import retirer_membre

    administrateur = _membre()
    initiateur = creer_utilisateur(
        courriel="caisse@fasoriz.bf",
        mot_de_passe="x-1234-abcd",
        nom="Caisse",
        client=administrateur.client,
        role=Utilisateur.Role.UTILISATEUR,
        courriel_verifie_le=timezone.now(),
    )
    transaction_, _ = services.initier(
        administrateur.client, credits_ht=10_000, fournisseur_nom="simule", auteur=initiateur
    )
    retirer_membre(initiateur, auteur=administrateur)
    livrer_courriels()
    mail.outbox.clear()
    fournisseurs.simuler(transaction_.reference_transaction, montant=11_800, etat="CONFIRME")
    services.relancer()
    livrer_courriels()
    assert [m.to for m in mail.outbox] == [["admin@fasoriz.bf"]]


def test_un_montant_refuse_garde_la_saisie_et_marque_le_champ(client):
    client.force_login(_membre())
    page = client.post("/paiements/recharger", {"credits": "125", "fournisseur": "simule"})
    contenu = page.content.decode()
    assert "multiples de 50" in contenu and 'value="125"' in contenu
    assert 'aria-invalid="true"' in contenu and "bouton pavot" in contenu


def test_les_factures_se_lisent_par_pages_choisies(client):
    membre = _membre()
    debut = timezone.now() - timedelta(days=30)
    for rang in range(12):
        achat = Transaction.objects.using("worker").create(
            client_id=membre.client_id,
            fournisseur=Transaction.Fournisseur.SIMULE,
            reference_transaction=f"SIM-{rang:04d}",
            montant=11_800,
            credits=10_000,
            etat=Etat.CONFIRME,
        )
        Facture.objects.using("worker").create(
            client_id=membre.client_id,
            transaction=achat,
            serie="F",
            annee=2026,
            sequence=rang + 1,
            numero=f"F-2026-{rang + 1:06d}",
            emise_le=debut + timedelta(days=rang),
            montant_ht=10_000,
            taux_tva=18,
            tva=1_800,
            montant_ttc=11_800,
            mentions={},
        )
    client.force_login(membre)
    page = client.get("/paiements/factures", {"taille": "10"}).content.decode()
    assert page.count("Télécharger</a>") == 10 and "11\xa0800 FCFA" in page
    assert "F-2026-000012" in page and "F-2026-000001" not in page
    suivante = re.search(r"taille=10&amp;apres=([\w-]+)", page).group(1)
    suite = client.get("/paiements/factures", {"taille": "10", "apres": suivante}).content.decode()
    assert suite.count("Télécharger</a>") == 2 and "F-2026-000001" in suite
