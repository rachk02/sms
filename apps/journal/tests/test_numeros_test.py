"""Numéros de test du bac à sable : déclaration, code gratuit, vérification
(décision de l'utilisateur du 1er décembre 2026)."""

import re
import threading
import uuid
from datetime import timedelta

import pytest
from django.conf import settings
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.comptes.models import Client, NumeroTest, Utilisateur
from apps.comptes.services import (
    MOTIF_BAC_A_SABLE,
    creer_client,
    creer_utilisateur,
    verifier_numero_test,
)
from apps.contacts.liste_noire import MOTIF_LISTE_NOIRE, bloquer
from apps.core.etats import Etat
from apps.core.evenements import EvenementSortant
from apps.credits.models import Reservation
from apps.journal import selectors
from apps.journal.models import Message
from apps.journal.services import (
    CODES_PAR_JOUR,
    CodeRefuse,
    enregistrer_message,
    envoyer_code_numero_test,
    soumettre,
)
from apps.telecom import correlation, prefixes
from apps.telecom.models import Connecteur, Operateur
from apps.telecom.passerelles import passerelle_pour

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker", "backoffice"])

NUMERO = "+22670123456"
PREFIXES_DE_TEST = "# Données de test\nprefixe,operateur\n70,ORANGE\n"


@pytest.fixture
def compte(en_tant_que_worker):
    prefixes.charger(PREFIXES_DE_TEST, pays="BF")
    yield creer_client(raison_sociale="Découverte SA", forme=Client.Forme.SOCIETE)
    prefixes.charger("", pays="BF")


@pytest.fixture
def passerelle(compte):
    connecteur = Connecteur.objects.create(
        nom=f"c-{uuid.uuid4().hex[:6]}", operateur=Operateur.ORANGE, type=Connecteur.Type.SIMULE
    )
    return passerelle_pour(connecteur)


def _utilisateur(compte, role, courriel):
    return creer_utilisateur(
        courriel=courriel,
        mot_de_passe="x-1234-abcd",
        nom="Awa",
        client=compte,
        role=role,
        courriel_verifie_le=timezone.now(),
    )


def _code_parti(compte, numero=NUMERO) -> Message:
    return (
        Message.objects.filter(
            client_id=compte.id,
            numero_normalise=numero,
            nature=Message.Nature.CODE,
            date_reception__gte=timezone.now() - timedelta(hours=1),
        )
        .order_by("-date_reception")
        .first()
    )


def _code_lu(message: Message) -> str:
    return re.search(r"\b(\d{6})\b", message.texte).group(1)


def _soumettre(message, passerelle):
    message = soumettre(message, passerelle)
    if message.reference_smsc:
        correlation._redis().delete(
            correlation.cle_redis(passerelle.connecteur.id, message.reference_smsc)
        )
    return message


def _envoi_client(compte, numero=NUMERO):
    return enregistrer_message(
        client=compte,
        numero_normalise=numero,
        operateur="ORANGE",
        expediteur_libelle=settings.SMS_NUMERO_COURT,
        texte="Bonjour",
        cout_unitaire=10,
    )


def test_le_code_part_gratuit_en_file_prioritaire_sans_reservation(compte, passerelle):
    numero_test = envoyer_code_numero_test(compte, "70 12 34 56")
    assert numero_test.numero_normalise == NUMERO and numero_test.verifie_le is None
    message = _code_parti(compte)
    assert (message.nature, message.cout_total, message.operateur) == (
        Message.Nature.CODE,
        0,
        "ORANGE",
    )
    file = EvenementSortant.objects.get(objet_id=message.id)
    assert "prioritaire" in file.nom
    assert not Reservation.objects.filter(client_id=compte.id).exists()
    # Le compte est en bac à sable et le numéro n'est pas vérifié : le code
    # passe quand même, il en est seul exempté.
    assert _soumettre(message, passerelle).etat == Etat.SOUMIS


def test_un_envoi_du_client_vers_un_numero_non_verifie_reste_refuse(compte, passerelle):
    envoyer_code_numero_test(compte, NUMERO)
    message = _soumettre(_envoi_client(compte), passerelle)
    assert (message.etat, message.motif_echec) == (Etat.REJETE, MOTIF_BAC_A_SABLE)


def test_le_code_recu_verifie_le_numero_et_ouvre_l_envoi(compte, passerelle):
    envoyer_code_numero_test(compte, NUMERO)
    code = _code_lu(_code_parti(compte))
    assert verifier_numero_test(compte, NUMERO, code) is True
    assert _soumettre(_envoi_client(compte), passerelle).etat == Etat.SOUMIS


def test_le_code_respecte_la_liste_noire(compte, passerelle):
    bloquer(client=compte, numero=NUMERO, origine="MANUEL", motif="Demande du titulaire")
    envoyer_code_numero_test(compte, NUMERO)
    message = _soumettre(_code_parti(compte), passerelle)
    assert (message.etat, message.motif_echec) == (Etat.REJETE, MOTIF_LISTE_NOIRE)
    assert passerelle.soumissions == {}


def test_un_seul_code_par_minute_et_par_numero(compte):
    envoyer_code_numero_test(compte, NUMERO)
    with pytest.raises(CodeRefuse, match="une minute"):
        envoyer_code_numero_test(compte, NUMERO)
    NumeroTest.objects.filter(client=compte).update(
        code_expire_le=timezone.now() + timedelta(minutes=8)
    )
    envoyer_code_numero_test(compte, NUMERO)
    assert (
        Message.objects.filter(
            client_id=compte.id,
            nature=Message.Nature.CODE,
            date_reception__gte=timezone.now() - timedelta(hours=1),
        ).count()
        == 2
    )


def test_redemander_un_code_remet_un_numero_verifie_a_verifier(compte):
    envoyer_code_numero_test(compte, NUMERO)
    assert verifier_numero_test(compte, NUMERO, _code_lu(_code_parti(compte)))
    NumeroTest.objects.filter(client=compte).update(
        code_expire_le=timezone.now() + timedelta(minutes=8)
    )
    envoyer_code_numero_test(compte, NUMERO)
    assert NumeroTest.objects.get(client=compte).verifie_le is None


def test_cinq_essais_faux_font_tomber_le_code(compte):
    envoyer_code_numero_test(compte, NUMERO)
    code = _code_lu(_code_parti(compte))
    faux = f"{(int(code) + 1) % 1_000_000:06d}"
    for _ in range(NumeroTest.ESSAIS_MAX):
        assert verifier_numero_test(compte, NUMERO, faux) is False
    assert verifier_numero_test(compte, NUMERO, code) is False, "le bon code ne vaut plus"
    numero = NumeroTest.objects.get(client=compte)
    assert (numero.essais, numero.code_condensat, numero.verifie_le) == (
        NumeroTest.ESSAIS_MAX,
        "",
        None,
    )


def _codes_deja_partis(compte, combien):
    for rang in range(combien):
        enregistrer_message(
            client=compte,
            numero_normalise=f"+2267055{rang:04d}",
            operateur="ORANGE",
            expediteur_libelle=settings.SMS_NUMERO_COURT,
            texte="Code de vérification",
            cout_unitaire=0,
            nature=Message.Nature.CODE,
        )


def test_vingt_codes_par_jour_et_par_compte(compte):
    _codes_deja_partis(compte, CODES_PAR_JOUR)
    with pytest.raises(CodeRefuse, match="par jour"):
        envoyer_code_numero_test(compte, NUMERO)
    assert not NumeroTest.objects.filter(client=compte).exists()


@pytest.mark.parametrize("essai", range(3))
def test_deux_demandes_simultanees_ne_depassent_pas_le_plafond_du_jour(compte, essai):
    _codes_deja_partis(compte, CODES_PAR_JOUR - 1)
    depart, resultats = threading.Barrier(2), []

    def demander(numero):
        try:
            depart.wait(5)
            resultats.append(envoyer_code_numero_test(compte, numero))
        except CodeRefuse as refus:
            resultats.append(refus)
        finally:
            connection.close()

    fils = [
        threading.Thread(target=demander, args=(numero,))
        for numero in ("+22670111111", "+22670222222")
    ]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(30)
    assert sorted(type(r).__name__ for r in resultats) == ["CodeRefuse", "NumeroTest"]


def test_un_reseau_inconnu_est_refuse_proprement(compte):
    with pytest.raises(CodeRefuse, match="Réseau du numéro inconnu"):
        envoyer_code_numero_test(compte, "+22660123456")
    with pytest.raises(CodeRefuse):
        envoyer_code_numero_test(compte, "pas un numéro")
    assert not NumeroTest.objects.filter(client=compte).exists()


def test_le_client_ne_lit_jamais_le_code(compte, passerelle):
    envoyer_code_numero_test(compte, NUMERO)
    code = _code_parti(compte)
    debut, fin = timezone.now() - timedelta(hours=1), timezone.now() + timedelta(minutes=1)
    filtres = selectors.Filtres(debut=debut, fin=fin, jour_debut="", jour_fin="")
    assert not list(selectors.requete_de_recherche(compte.id, filtres))
    assert code.texte not in "".join(selectors.export_csv(compte.id, debut, fin))
    assert selectors.fiche(compte.id, code.id, code.date_reception) is None
    assert selectors.fiche_par_identifiant(compte.id, code.id) is None


def test_l_ecran_declare_puis_verifie_un_numero(compte, client):
    client.force_login(_utilisateur(compte, Utilisateur.Role.ADMIN, "admin@decouverte.bf"))
    adresse = reverse("numeros-test")
    reponse = client.post(adresse, {"action": "code", "numero": NUMERO})
    assert reponse.status_code == 302
    page = client.get(adresse)
    assert page["Cache-Control"] == "no-store"
    assert "code envoyé, à saisir" in page.content.decode()
    code = _code_lu(_code_parti(compte))
    faux = f"{(int(code) + 1) % 1_000_000:06d}"
    refus = client.post(adresse, {"action": "verifier", "numero": NUMERO, "code": faux})
    assert "Code faux ou expiré" in refus.content.decode()
    reponse = client.post(adresse, {"action": "verifier", "numero": NUMERO, "code": code})
    assert reponse.status_code == 302
    assert NumeroTest.objects.get(client=compte).verifie_le is not None


def test_l_ecran_affiche_le_refus(compte, client):
    client.force_login(_utilisateur(compte, Utilisateur.Role.ADMIN, "admin@decouverte.bf"))
    reponse = client.post(reverse("numeros-test"), {"action": "code", "numero": "+22660123456"})
    assert reponse.status_code == 200
    assert "Réseau du numéro inconnu" in reponse.content.decode()


def test_l_ecran_est_reserve_aux_administrateurs(compte, client):
    client.force_login(_utilisateur(compte, Utilisateur.Role.UTILISATEUR, "awa@decouverte.bf"))
    assert client.get(reverse("numeros-test")).status_code == 403
    assert (
        client.post(reverse("numeros-test"), {"action": "code", "numero": NUMERO}).status_code
        == 403
    )
    assert not NumeroTest.objects.filter(client=compte).exists()
