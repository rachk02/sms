"""Écrans des listes, de la liste noire et des champs personnalisés.

Le test lit la base par la connexion du worker : sous le rôle applicatif, sans
client posé, le cloisonnement lui masquerait tout."""

import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.comptes.models import Client, Utilisateur
from apps.comptes.services import creer_client, creer_utilisateur
from apps.contacts.models import (
    ChampPersonnalise,
    Contact,
    Import,
    Liste,
    ListeNoire,
    Segment,
)

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])


def _membre(client, role, courriel):
    return creer_utilisateur(
        courriel=courriel,
        mot_de_passe="x-1234-abcd",
        nom="U",
        client=client,
        role=role,
        courriel_verifie_le=timezone.now(),
    )


@pytest.fixture
def compte():
    return creer_client(raison_sociale="Exemple SA", forme=Client.Forme.SOCIETE)


@pytest.fixture
def admin(compte):
    return _membre(compte, Utilisateur.Role.ADMIN, "admin@exemple.bf")


def test_une_liste_se_cree_puis_se_supprime_sans_toucher_aux_contacts(client, admin):
    client.force_login(admin)
    page = client.post("/contacts/listes", {"nom": "Fidèles"}, follow=True).content.decode()
    assert "Liste « Fidèles » créée" in page
    doublon = client.post("/contacts/listes", {"nom": "Fidèles"}, follow=True).content.decode()
    assert "existe déjà" in doublon
    liste = Liste.objects.using("worker").get()
    Contact.objects.using("worker").create(
        client_id=admin.client_id, numero_normalise="+22670000001", origine="SAISIE"
    )
    page = client.post(f"/contacts/listes/{liste.id}/supprimer", follow=True).content.decode()
    assert "restent dans le répertoire" in page
    assert not Liste.objects.using("worker").exists()
    assert Contact.objects.using("worker").count() == 1


def test_la_liste_d_un_autre_compte_ne_se_supprime_pas(client, admin):
    autre = creer_client(raison_sociale="Autre SA", forme=Client.Forme.SOCIETE)
    sienne = Liste.objects.using("worker").create(client=autre, nom="À lui")
    client.force_login(admin)
    assert client.post(f"/contacts/listes/{sienne.id}/supprimer").status_code == 404
    assert Liste.objects.using("worker").filter(id=sienne.id).exists()


def test_un_numero_se_bloque_et_se_retrouve(client, admin):
    client.force_login(admin)
    page = client.post(
        "/contacts/liste-noire", {"numero": "70 12 34 56", "motif": "Demande orale"}, follow=True
    ).content.decode()
    assert "+22670123456 ne recevra plus vos messages" in page and "Demande orale" in page
    entree = ListeNoire.objects.using("worker").get()
    assert (entree.client_id, entree.origine) == (admin.client_id, "MANUEL")
    trouve = client.get("/contacts/liste-noire", {"numero": "+226 70123456"}).content.decode()
    assert "+22670123456" in trouve
    refus = client.post("/contacts/liste-noire", {"numero": "123"}, follow=True).content.decode()
    assert "Numéro invalide : numéro trop court" in refus


def test_un_champ_se_declare_et_sa_suppression_annonce_les_segments_desactives(client, admin):
    client.force_login(admin)
    vide = client.post(
        "/contacts/champs",
        {"libelle": "Secteur", "valeur_repli": " ", "type": "TEXTE"},
        follow=True,
    ).content.decode()
    assert "valeur de repli est obligatoire" in vide
    client.post(
        "/contacts/champs", {"libelle": "Secteur", "valeur_repli": "votre secteur", "type": "TEXTE"}
    )
    champ = ChampPersonnalise.objects.using("worker").get()
    Segment.objects.using("worker").create(
        client_id=admin.client_id,
        nom="Riziers",
        criteres=[{"champ": "secteur", "operation": "egal", "valeur": "riz"}],
    )
    page = client.post(f"/contacts/champs/{champ.id}/supprimer", follow=True).content.decode()
    assert "Segments désactivés, à revoir : Riziers" in page
    assert not Segment.objects.using("worker").get().actif


def _deposer(client):
    fichier = SimpleUploadedFile("salon.csv", b"numero\n70123456\n", "text/csv")
    return client.post("/contacts/import", {"fichier": fichier})["Location"]


def test_l_import_remplit_la_liste_choisie_au_mappage(client, admin):
    liste = Liste.objects.using("worker").create(client_id=admin.client_id, nom="Salon")
    client.force_login(admin)
    mappage = _deposer(client)
    assert "Salon" in client.get(mappage).content.decode()
    client.post(mappage, {"entetes": "oui", "colonne_0": "numero", "liste": str(liste.id)})
    assert Import.objects.using("worker").get().mappage["liste_id"] == str(liste.id)


def test_une_liste_inconnue_au_mappage_est_expliquee(client, admin):
    client.force_login(admin)
    mappage = _deposer(client)
    page = client.post(mappage, {"entetes": "oui", "colonne_0": "numero", "liste": "pas-un-id"})
    assert "Liste introuvable pour ce compte" in page.content.decode()
    assert Import.objects.using("worker").get().etat == Import.Etat.DEPOSE


def _bloques(client_id, nombre):
    for rang in range(nombre):
        ListeNoire.objects.using("worker").create(
            client_id=client_id, numero_normalise=f"+226700000{rang:02d}", origine="MANUEL"
        )


def test_la_liste_noire_se_parcourt_par_pages_choisies(client, admin):
    _bloques(admin.client_id, 12)
    client.force_login(admin)
    page = client.get("/contacts/liste-noire", {"taille": "10"}).content.decode()
    assert page.count('<td class="mono">') == 10 and "Afficher la suite" in page
    suivante = re.search(r"taille=10&amp;apres=([\w-]+)", page).group(1)
    suite = client.get("/contacts/liste-noire", {"taille": "10", "apres": suivante})
    lignes = suite.content.decode()
    assert lignes.count('<td class="mono">') == 2 and "Afficher la suite" not in lignes
    # Les deux pages ne se recouvrent pas : la plus ancienne entrée n'apparaît qu'à la fin.
    assert "+22670000000" not in page and "+22670000000" in lignes
    tous = client.get("/contacts/liste-noire", {"taille": "tous"}).content.decode()
    assert tous.count('<td class="mono">') == 12


def test_un_curseur_trafique_de_liste_noire_est_explique(client, admin):
    client.force_login(admin)
    page = client.get("/contacts/liste-noire", {"apres": "xyz"}).content.decode()
    assert "Curseur de pagination invalide" in page


def test_un_numero_invalide_n_annonce_pas_en_plus_qu_il_est_absent(client, admin):
    client.force_login(admin)
    page = client.get("/contacts/liste-noire", {"numero": "123"}).content.decode()
    assert "Numéro invalide" in page and 'aria-invalid="true"' in page
    assert "pas sur votre liste noire" not in page


def test_la_liste_noire_s_exporte_avec_sa_trace(client, admin):
    from apps.core.models import Audit

    _bloques(admin.client_id, 2)
    autre = creer_client(raison_sociale="Autre SA", forme=Client.Forme.SOCIETE)
    ListeNoire.objects.using("worker").create(
        client_id=autre.id, numero_normalise="+22671999999", origine="MANUEL", motif="=1+1"
    )
    ListeNoire.objects.using("worker").create(
        client_id=admin.client_id, numero_normalise="+22676000000", origine="MANUEL", motif="=1+1"
    )
    client.force_login(admin)
    reponse = client.get("/contacts/liste-noire/export.csv")
    assert reponse["Content-Type"] == "text/csv"
    contenu = b"".join(reponse.streaming_content).decode("utf-8")
    lignes = contenu.lstrip("﻿").splitlines()
    assert lignes[0] == "numero;origine;motif;message_origine;ajoute_le"
    assert len(lignes) == 4 and "+22671999999" not in contenu
    # Une formule de tableur ne s'exécute pas à l'ouverture du fichier.
    assert "'=1+1" in contenu
    trace = Audit.objects.using("worker").get(action="contacts.liste_noire.export")
    assert trace.auteur_id == admin.pk and trace.client_id == admin.client_id


def test_le_mappage_refuse_garde_les_choix_saisis(client, admin):
    liste = Liste.objects.using("worker").create(client_id=admin.client_id, nom="Salon")
    client.force_login(admin)
    fichier = SimpleUploadedFile("salon.csv", b"numero;nom\n70123456;Awa\n", "text/csv")
    mappage = client.post("/contacts/import", {"fichier": fichier})["Location"]
    page = client.post(
        mappage, {"colonne_0": "", "colonne_1": "nom", "liste": str(liste.id)}
    ).content.decode()
    assert "colonne qui porte le numéro" in page
    colonne_0 = re.search(r'name="colonne_0".*?</select>', page, re.S).group(0)
    colonne_1 = re.search(r'name="colonne_1".*?</select>', page, re.S).group(0)
    assert '<option value="" selected>' in colonne_0
    assert '<option value="nom" selected>' in colonne_1
    assert f'<option value="{liste.id}" selected>' in page
    # La case des en-têtes, décochée dans la saisie, le reste.
    assert 'name="entetes" value="oui" checked' not in page


def test_les_onglets_des_contacts_suivent_les_droits(client, admin):
    membre = _membre(admin.client, Utilisateur.Role.UTILISATEUR, "membre@exemple.bf")
    client.force_login(admin)
    page = client.get("/contacts").content.decode()
    assert "Champs personnalisés</a>" in page and "Liste noire</a>" in page
    client.force_login(membre)
    page = client.get("/contacts").content.decode()
    assert "Champs personnalisés</a>" not in page and "Liste noire</a>" in page
