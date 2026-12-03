"""Webhooks sortants (T-111).

Une signature valide avec un horodatage de plus de cinq minutes est rejetée par
le récepteur de test. Un point de réception qui répond en erreur cinq fois est
désactivé et son propriétaire prévenu. Le journal de livraison est consultable
par le client lui-même.
"""

import json
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from django.core import mail
from django.db import transaction
from django.utils import timezone

from apps.api import webhooks
from apps.api.models import Livraison, PointReception
from apps.comptes.models import Client, Utilisateur
from apps.comptes.services import creer_client, creer_utilisateur
from apps.core.chiffrement import dechiffrer
from apps.core.models import EvenementSortant

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker"])

LIVRE, ECHEC, SOLDE_BAS = (
    PointReception.Evenement.LIVRE,
    PointReception.Evenement.ECHEC,
    PointReception.Evenement.SOLDE_BAS,
)


class Recepteur:
    """Récepteur de test : vérifie la signature comme le ferait un client, et
    répond par les statuts qu'on lui prépare, 204 ensuite."""

    def __init__(self):
        self.recus = []
        self.statuts = []
        self.secret = None
        recepteur = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_POST(self):
                corps = self.rfile.read(int(self.headers["Content-Length"]))
                valide = recepteur.secret is not None and webhooks.verifier_signature(
                    recepteur.secret, corps, self.headers.get("Signature", "")
                )
                recepteur.recus.append((self.headers, corps, valide))
                statut = recepteur.statuts.pop(0) if recepteur.statuts else 204
                self.send_response(statut)
                if 300 <= statut < 400:
                    self.send_header("Location", "http://127.0.0.1:9/ailleurs")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.url = f"http://127.0.0.1:{self.serveur.server_port}/webhooks"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


@pytest.fixture
def recepteur():
    serveur = Recepteur()
    yield serveur
    serveur.fermer()


@pytest.fixture
def compte(espaces, settings):
    """Un compte et son administrateur, sous le rôle des workers."""
    settings.WEBHOOKS_ADRESSES_PRIVEES = True
    espaces("worker")
    client = creer_client(raison_sociale="Faso Riz SA", forme=Client.Forme.SOCIETE)
    admin = creer_utilisateur(
        courriel="awa@fasoriz.bf",
        mot_de_passe="x-1234-abcd",
        nom="Awa",
        client=client,
        role=Utilisateur.Role.ADMIN,
        courriel_verifie_le=timezone.now(),
    )
    return client, admin


def _point(compte, url, evenements=(LIVRE,)):
    client, admin = compte
    return webhooks.creer_point(client=client, url=url, evenements=list(evenements), auteur=admin)


def _evenement(client, nom=LIVRE):
    return {
        "nom": nom,
        "client_id": str(client.id),
        "objet_id": None,
        "auteur_id": None,
        "donnees": {"message_id": str(uuid.uuid7()), "etat": "LIVRE"},
        "cle_idempotence": f"webhook:{uuid.uuid7()}:LIVRE",
    }


def _repartir(evenement):
    # Le worker répartit dans la transaction de `traiter_une_fois`.
    with transaction.atomic():
        return webhooks.repartir(evenement)


def test_une_signature_de_plus_de_cinq_minutes_est_rejetee():
    corps, instant = b'{"id":"x"}', 1_800_000_000
    entete = webhooks.signer("whsec_essai", corps, instant)
    assert webhooks.verifier_signature("whsec_essai", corps, entete, maintenant=instant + 299)
    for decalage in (301, -301):
        assert not webhooks.verifier_signature(
            "whsec_essai", corps, entete, maintenant=instant + decalage
        )
    # Corps retouché, autre secret, en-têtes abîmés : refusés.
    assert not webhooks.verifier_signature("whsec_essai", corps + b" ", entete, maintenant=instant)
    assert not webhooks.verifier_signature("autre", corps, entete, maintenant=instant)
    for abime in ("", "v1=abc", "t=x,v1=abc", f"t={instant},abc", f"t={instant}"):
        assert not webhooks.verifier_signature("whsec_essai", corps, abime, maintenant=instant)


def test_un_point_se_declare_avec_un_secret_montre_une_seule_fois(compte, recepteur, settings):
    point, secret = _point(compte, recepteur.url, (LIVRE, ECHEC))
    assert secret.startswith("whsec_")
    # Gardé chiffré, jamais en clair.
    assert secret not in point.secret_chiffre and dechiffrer(point.secret_chiffre) == secret
    assert point.evenements == sorted([LIVRE, ECHEC])
    for url, evenements in (
        (recepteur.url, ()),
        (recepteur.url, ("client.inconnu",)),
        ("ftp://exemple.bf/x", (LIVRE,)),
        ("https://moi:secret@exemple.bf/x", (LIVRE,)),
    ):
        with pytest.raises(webhooks.PointRefuse):
            _point(compte, url, evenements)
    # En production : https seulement, et jamais une adresse interne.
    settings.WEBHOOKS_ADRESSES_PRIVEES = False
    for url in (
        recepteur.url,
        "https://127.0.0.1/x",
        "https://10.1.2.3/x",
        "https://192.168.1.10/x",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/x",
    ):
        with pytest.raises(webhooks.PointRefuse):
            _point(compte, url)


def test_la_reactivation_respecte_le_maximum_de_points_actifs(compte, recepteur):
    """Désactiver un point, en déclarer un autre, puis réactiver le premier ne
    fait pas passer le compte au-delà du maximum de points actifs."""
    _, admin = compte
    premier, _ = _point(compte, recepteur.url)
    for _ in range(webhooks.POINTS_MAXIMUM - 1):
        _point(compte, recepteur.url)
    webhooks.desactiver_point(premier, auteur=admin)
    _point(compte, recepteur.url)
    with pytest.raises(webhooks.PointRefuse):
        webhooks.reactiver_point(premier, auteur=admin)
    premier.refresh_from_db()
    assert not premier.actif
    assert PointReception.objects.filter(actif=True).count() == webhooks.POINTS_MAXIMUM


def test_un_evenement_donne_une_livraison_par_point_abonne_et_une_seule(compte, recepteur):
    client, admin = compte
    abonne, _ = _point(compte, recepteur.url, (LIVRE, ECHEC))
    _point(compte, recepteur.url, (SOLDE_BAS,))
    eteint, _ = _point(compte, recepteur.url, (LIVRE,))
    webhooks.desactiver_point(eteint, auteur=admin)
    evenement = _evenement(client)
    (livraison,) = _repartir(evenement)
    assert livraison.point_id == abonne.id and livraison.evenement == LIVRE
    assert livraison.corps["id"] == evenement["cle_idempotence"]
    assert livraison.corps["type"] == LIVRE
    assert livraison.corps["donnees"] == evenement["donnees"]
    assert EvenementSortant.objects.filter(
        cle_idempotence=f"livraison:{livraison.id}", nom__endswith="webhooks.sortants"
    ).exists()
    # Le même événement relivré par le courtier ne crée rien de plus.
    assert _repartir(evenement) == []
    assert Livraison.objects.count() == 1
    # Un événement qui n'est pas destiné aux clients, ou sans client : rien.
    assert _repartir({**_evenement(client), "nom": "journal.accuse.livre"}) == []
    assert _repartir({**_evenement(client), "client_id": None}) == []


def test_une_livraison_signee_est_recue_et_verifiee_par_le_recepteur(compte, recepteur):
    client, _ = compte
    _, secret = _point(compte, recepteur.url)
    recepteur.secret = secret
    (livraison,) = _repartir(_evenement(client))
    livraison = webhooks.livrer(livraison.id)
    assert livraison.etat == Livraison.Etat.LIVREE and livraison.livree_le
    assert (livraison.tentatives, livraison.dernier_statut_http) == (1, 204)
    ((entetes, corps, valide),) = recepteur.recus
    assert valide
    assert json.loads(corps)["type"] == LIVRE
    assert entetes.get("Webhook-Id") == livraison.cle_evenement
    assert entetes.get("Webhook-Evenement") == LIVRE
    # Le même envoi, intercepté et rejoué six minutes plus tard, est refusé.
    assert not webhooks.verifier_signature(
        secret, corps, entetes.get("Signature"), maintenant=time.time() + 360
    )
    # Une livraison déjà livrée ne repart pas.
    webhooks.livrer(livraison.id)
    assert len(recepteur.recus) == 1


def test_un_succes_remet_le_compteur_d_echecs_a_zero(compte, recepteur):
    client, _ = compte
    point, _ = _point(compte, recepteur.url)
    recepteur.statuts = [500, 500]
    (livraison,) = _repartir(_evenement(client))
    for _ in range(2):
        with pytest.raises(webhooks.LivraisonEchouee):
            webhooks.livrer(livraison.id)
    point.refresh_from_db()
    assert point.echecs_consecutifs == 2
    # Le palier suivant ramène l'ordre : cette fois le point répond.
    assert webhooks.livrer(livraison.id).etat == Livraison.Etat.LIVREE
    point.refresh_from_db()
    assert point.echecs_consecutifs == 0 and point.actif


def test_cinq_echecs_desactivent_le_point_et_previennent_son_proprietaire(
    compte, recepteur, livrer_courriels
):
    client, admin = compte
    point, _ = _point(compte, recepteur.url)
    # Erreurs serveur, redirection (jamais suivie), page absente.
    recepteur.statuts = [500, 503, 302, 500, 404]
    livraisons = [livraison for _ in range(6) for livraison in _repartir(_evenement(client))]
    for livraison in livraisons[:4]:
        with pytest.raises(webhooks.LivraisonEchouee):
            webhooks.livrer(livraison.id)
    point.refresh_from_db()
    livrer_courriels()
    assert point.actif and point.echecs_consecutifs == 4 and not mail.outbox
    with pytest.raises(webhooks.LivraisonEchouee):
        webhooks.livrer(livraisons[4].id)
    point.refresh_from_db()
    assert not point.actif and point.desactive_le and point.echecs_consecutifs == 5
    livrer_courriels()
    (courriel,) = mail.outbox
    assert courriel.to == [admin.courriel] and point.url in courriel.body
    statuts = [Livraison.objects.get(id=lv.id).dernier_statut_http for lv in livraisons[:5]]
    assert statuts == [500, 503, 302, 500, 404]
    # Le statut n'est pas répété dans l'erreur : le journal affichait
    # « HTTP 503 HTTP 503 ».
    erreurs = {Livraison.objects.get(id=lv.id).derniere_erreur for lv in livraisons[:5]}
    assert erreurs == {""}
    # Une livraison encore en attente vers ce point est abandonnée sans tentative.
    assert webhooks.livrer(livraisons[5].id).etat == Livraison.Etat.REBUT
    assert len(recepteur.recus) == 5
    # Après le dernier palier, le worker met la livraison au rebut.
    abandonnee = webhooks.abandonner(livraisons[0].id, "toutes les tentatives ont échoué")
    assert abandonnee.etat == Livraison.Etat.REBUT


def test_un_point_injoignable_est_un_echec_et_non_une_panne(compte):
    client, _ = compte
    # Un port libéré aussitôt : personne n'y écoute.
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port = prise.getsockname()[1]
    _point(compte, f"http://127.0.0.1:{port}/webhooks")
    (livraison,) = _repartir(_evenement(client))
    with pytest.raises(webhooks.LivraisonEchouee):
        webhooks.livrer(livraison.id)
    livraison.refresh_from_db()
    assert livraison.tentatives == 1 and livraison.dernier_statut_http is None
    assert livraison.derniere_erreur and livraison.etat == Livraison.Etat.EN_COURS


def test_la_livraison_va_a_l_adresse_verifiee_sans_resoudre_le_nom_une_seconde_fois(
    compte, settings, monkeypatch
):
    """Un nom dont la réponse DNS change entre la vérification et la connexion
    (rebond DNS) ne mène pas la plateforme vers son propre réseau : la
    connexion part vers l'adresse vérifiée, jamais vers le nom résolu à
    nouveau."""
    client, _ = compte
    settings.WEBHOOKS_ADRESSES_PRIVEES = False
    resolutions = []

    def resoudre(hote, *args, **kwargs):
        resolutions.append(hote)
        # Publique pour la création et pour la vérification de la livraison,
        # interne ensuite.
        ip = "93.184.216.34" if len(resolutions) <= 2 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    connexions = []

    def connecter(adresse, *args, **kwargs):
        connexions.append(adresse)
        raise OSError("connexion interceptée par le test")

    monkeypatch.setattr(socket, "getaddrinfo", resoudre)
    monkeypatch.setattr(socket, "create_connection", connecter)
    _point(compte, "https://rebond.exemple/webhooks")
    (livraison,) = _repartir(_evenement(client))
    with pytest.raises(webhooks.LivraisonEchouee):
        webhooks.livrer(livraison.id)
    assert connexions == [("93.184.216.34", 443)]
    assert resolutions == ["rebond.exemple", "rebond.exemple"]


def _info(adresse):
    if ":" in adresse:
        return (socket.AF_INET6, socket.SOCK_STREAM, 6, "", (adresse, 0, 0, 0))
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (adresse, 0))


def test_une_seule_adresse_interne_parmi_celles_de_l_hote_suffit_a_refuser(
    compte, settings, monkeypatch
):
    """Toutes les adresses rendues par la résolution sont contrôlées, pas la
    première seulement, en IPv4 comme en IPv6."""
    client, admin = compte
    settings.WEBHOOKS_ADRESSES_PRIVEES = False
    publique = _info("93.184.216.34")
    reponse = [[publique]]
    monkeypatch.setattr(socket, "getaddrinfo", lambda hote, *a, **k: reponse[0])
    connexions = []

    def connecter(adresse, *args, **kwargs):
        connexions.append(adresse)
        raise OSError("connexion interceptée par le test")

    monkeypatch.setattr(socket, "create_connection", connecter)
    for interne in (
        "127.0.0.1",
        "10.0.0.5",
        "169.254.169.254",
        "::1",
        "fd12:3456::1",
        "fe80::1",
        "::ffff:127.0.0.1",  # IPv4 mappée
        "64:ff9b::7f00:1",  # NAT64
        "2002:7f00:1::",  # 6to4
        "2001:0:5db8:d822::80ff:fffe",  # Teredo, client 127.0.0.1
        "2001:0:7f00:1::a2b7:27dd",  # Teredo, serveur 127.0.0.1
    ):
        # Déclaré quand l'hôte n'avait que des adresses publiques.
        reponse[0] = [publique]
        point, _ = _point(compte, "https://melange.exemple/webhooks")
        (livraison,) = _repartir(_evenement(client))
        # À la livraison, une adresse interne s'est ajoutée, en second.
        reponse[0] = [publique, _info(interne)]
        with pytest.raises(webhooks.LivraisonEchouee):
            webhooks.livrer(livraison.id)
        livraison.refresh_from_db()
        assert "non public" in livraison.derniere_erreur, interne
        webhooks.desactiver_point(point, auteur=admin)
        # La déclaration applique la même règle.
        with pytest.raises(webhooks.PointRefuse):
            _point(compte, "https://melange.exemple/webhooks")
    assert connexions == []


def test_un_recepteur_qui_repond_au_compte_gouttes_est_coupe_a_l_echeance(compte, monkeypatch):
    """Le délai borne tout l'échange, pas chaque lecture : un récepteur qui
    rend sa réponse octet par octet ne tient pas le worker au-delà."""
    client, _ = compte
    monkeypatch.setattr(webhooks, "DELAI_S", 1)
    ecoute = socket.socket()
    ecoute.bind(("127.0.0.1", 0))
    ecoute.listen()

    def servir():
        prise, _ = ecoute.accept()
        prise.recv(65536)
        try:
            # Chaque octet arrive bien avant le délai d'une lecture ; la
            # réponse entière prendrait plus de dix secondes.
            for octet in b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\n\r\n":
                prise.sendall(bytes([octet]))
                time.sleep(0.25)
        except OSError:
            pass
        prise.close()

    threading.Thread(target=servir, daemon=True).start()
    _point(compte, f"http://127.0.0.1:{ecoute.getsockname()[1]}/webhooks")
    (livraison,) = _repartir(_evenement(client))
    debut = time.monotonic()
    with pytest.raises(webhooks.LivraisonEchouee):
        webhooks.livrer(livraison.id)
    assert time.monotonic() - debut < 3
    ecoute.close()


def test_le_seuil_de_solde_bas_part_une_fois_puis_se_rearme(compte):
    from apps.comptes.services import regler_seuil_alerte
    from apps.core.cloisonnement import poser_client
    from apps.credits import services as credits

    client, admin = compte

    def alertes():
        return EvenementSortant.objects.filter(nom=SOLDE_BAS, client_id=client.id).count()

    with transaction.atomic():
        poser_client(client.id)
        credits.acheter(client.id, 10_000, reference="OM-essai")
        regler_seuil_alerte(client, "5000", auteur=admin)
        # 10 000 puis 7 000 : au-dessus du seuil, rien.
        credits.reserver(client.id, 3_000, campagne_id=uuid.uuid7())
        assert alertes() == 0
        # 4 000 : sous le seuil, une alerte ; 3 000 : toujours dessous, pas de seconde.
        credits.reserver(client.id, 3_000, campagne_id=uuid.uuid7())
        credits.reserver(client.id, 1_000, campagne_id=uuid.uuid7())
        assert alertes() == 1
        # Une recharge à 5 500 ne réarme pas (seuil majoré de vingt pour cent : 6 000).
        credits.acheter(client.id, 2_500, reference="OM-essai-2")
        credits.reserver(client.id, 1_000, campagne_id=uuid.uuid7())
        assert alertes() == 1
        # Recharge à 14 500 : réarmée ; la descente suivante sous le seuil alerte.
        credits.acheter(client.id, 10_000, reference="OM-essai-3")
        credits.reserver(client.id, 10_000, campagne_id=uuid.uuid7())
        assert alertes() == 2
        # Par la réservation groupée de l'API aussi : 4 500, rechargé à 14 500,
        # puis deux messages de 5 000 ramènent à 4 500.
        credits.acheter(client.id, 10_000, reference="OM-essai-4")
        maintenant = timezone.now()
        lignes = [credits.LigneReservation(uuid.uuid7(), maintenant, 5_000) for _ in range(2)]
        assert credits.reserver_messages(client.id, lignes) == 2
        assert alertes() == 3
    with pytest.raises(ValueError):
        regler_seuil_alerte(client, "-1", auteur=admin)
    with pytest.raises(ValueError):
        regler_seuil_alerte(client, "12,5", auteur=admin)


def test_le_client_gere_ses_points_et_lit_son_journal_de_livraison(
    client, compte, recepteur, espaces
):
    compte_client, admin = compte
    autre = creer_client(raison_sociale="Autre SARL", forme=Client.Forme.SOCIETE)
    _, _ = webhooks.creer_point(client=autre, url=recepteur.url, evenements=[LIVRE], auteur=None)
    _repartir(_evenement(autre))
    espaces("client")
    client.force_login(admin)
    page = client.post("/compte/webhooks", {"url": recepteur.url, "evenements": [LIVRE, ECHEC]})
    assert page.status_code == 200 and page["Cache-Control"] == "no-store"
    assert b"whsec_" in page.content
    # Les règles de l'adresse viennent du service, pas du gabarit.
    assert page.context["points_maximum"] == webhooks.POINTS_MAXIMUM == 10
    assert page.context["ports"] == webhooks.ports_autorises()
    espaces("worker")
    point = PointReception.objects.get(client=compte_client)
    _repartir(_evenement(compte_client))
    espaces("client")
    client.force_login(admin)
    # Le journal ne montre que les livraisons du compte.
    journal = client.get("/compte/webhooks/livraisons")
    assert journal.status_code == 200
    assert list(journal.context["livraisons"]) == list(
        Livraison.objects.using("worker").filter(point=point)
    )
    # Désactivation et réactivation par l'écran.
    client.post(f"/compte/webhooks/{point.id}/desactiver")
    assert not PointReception.objects.using("worker").get(id=point.id).actif
    client.post(f"/compte/webhooks/{point.id}/reactiver")
    assert PointReception.objects.using("worker").get(id=point.id).actif
    # Le point d'un autre compte reste introuvable.
    point_autre = PointReception.objects.using("worker").get(client=autre)
    assert client.post(f"/compte/webhooks/{point_autre.id}/desactiver").status_code == 404
    # Le seuil d'alerte se règle sur la même page.
    client.post("/compte/alerte-solde", {"seuil": "2500"})
    assert Client.objects.using("worker").get(id=compte_client.id).seuil_alerte_solde == 2500


# A5 : en production, un point ne vise que le 443 ou le 8443.

PUBLIQUE = "93.184.216.34"


@pytest.fixture
def production(settings, monkeypatch):
    """Les réglages de production pour l'adresse d'un point : https seulement,
    hôtes publics, ports 443 et 8443. Tout nom se résout vers une adresse
    publique, et aucune connexion ne part."""
    settings.WEBHOOKS_ADRESSES_PRIVEES = False
    settings.WEBHOOKS_PORTS_AUTORISES = (443, 8443)
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda hote, *a, **k: [(socket.AF_INET, 1, 6, "", (PUBLIQUE, 0))]
    )
    connexions = []

    def connecter(adresse, *args, **kwargs):
        connexions.append(adresse)
        raise OSError("connexion interceptée par le test")

    monkeypatch.setattr(socket, "create_connection", connecter)
    return connexions


@pytest.mark.parametrize(
    "url",
    [
        "https://exemple.bf/webhooks",  # port absent : 443 implicite
        "https://exemple.bf:443/webhooks",
        "https://exemple.bf:8443/webhooks",
        "https://exemple.bf:/webhooks",  # deux-points sans port : 443 implicite
        "https://exemple.bf:00443/webhooks",  # zéros en tête, 443 tout de même
        "https://[2606:4700::1111]:8443/webhooks",
        "https://93.184.216.34:443/webhooks",
    ],
)
def test_en_production_le_443_et_le_8443_sont_acceptes(compte, production, url):
    point, _ = _point(compte, url)
    assert point.url == url


@pytest.mark.parametrize(
    "url",
    [
        "http://exemple.bf/webhooks",  # http, port 80 implicite
        "http://exemple.bf:443/webhooks",  # http sur le bon port : refusé quand même
        "http://exemple.bf:8443/webhooks",
        "https://exemple.bf:80/webhooks",
        "https://exemple.bf:8080/webhooks",
        "https://exemple.bf:444/webhooks",
        "https://exemple.bf:4430/webhooks",
        "https://exemple.bf:8444/webhooks",
        "https://exemple.bf:22/webhooks",
        "https://exemple.bf:6379/webhooks",
        "https://exemple.bf:0/webhooks",  # zéro ne devient pas le 443 implicite
        "https://exemple.bf:65536/webhooks",
        "https://exemple.bf:99999999999/webhooks",
        "https://exemple.bf:-443/webhooks",
        "https://exemple.bf:+443/webhooks",
        "https://exemple.bf:abc/webhooks",
        "https://exemple.bf:443:443/webhooks",
        "https://exemple.bf:443x/webhooks",
        "https://exemple.bf: 443/webhooks",
        "https://exemple.bf:４４３/webhooks",  # chiffres pleine chasse, pas du 443
        "https://[2606:4700::1111]:8080/webhooks",
        # Identifiants : refusés avant même d'examiner le port, et un nom
        # d'utilisateur ne fait pas passer un autre port pour le 443.
        "https://exemple.bf:443@exemple.bf:8080/webhooks",
        "https://moi:secret@exemple.bf:8443/webhooks",
        "https://exemple.bf:443@interne.exemple.bf:80/webhooks",
    ],
)
def test_en_production_tout_autre_port_ou_port_illisible_est_refuse(compte, production, url):
    with pytest.raises(webhooks.PointRefuse):
        _point(compte, url)
    assert not PointReception.objects.exists()


def test_en_production_l_ecran_recoit_les_ports_permis(client, compte, production, espaces):
    _, admin = compte
    espaces("client")
    client.force_login(admin)
    assert client.get("/compte/webhooks").context["ports"] == (443, 8443)


def test_le_message_de_refus_nomme_les_ports_permis(compte, production):
    with pytest.raises(webhooks.PointRefuse, match="443 et 8443"):
        _point(compte, "https://exemple.bf:8080/webhooks")


def test_hors_production_aucun_port_n_est_restreint(compte, settings, monkeypatch):
    """Développement et test : la liste est vide, tout port reste permis, y compris
    sur une adresse publique en https."""
    settings.WEBHOOKS_ADRESSES_PRIVEES = False
    assert tuple(settings.WEBHOOKS_PORTS_AUTORISES) == ()
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda hote, *a, **k: [(socket.AF_INET, 1, 6, "", (PUBLIQUE, 0))]
    )
    for url in ("https://exemple.bf:8080/x", "https://exemple.bf:80/x", "https://exemple.bf:9/x"):
        _point(compte, url)


def test_la_livraison_refuse_un_port_hors_liste_sans_se_connecter(compte, production, settings):
    """Un point enregistré avant la règle (ou modifié en base) ne reçoit plus rien :
    la livraison échoue sans ouvrir de connexion, et comme tout échec elle compte
    pour la désactivation du point."""
    client, _ = compte
    settings.WEBHOOKS_PORTS_AUTORISES = ()
    ancien, _ = _point(compte, "https://exemple.bf:8080/webhooks")
    settings.WEBHOOKS_PORTS_AUTORISES = (443, 8443)
    (livraison,) = _repartir(_evenement(client))
    with pytest.raises(webhooks.LivraisonEchouee, match="port non autorisé"):
        webhooks.livrer(livraison.id)
    assert production == []
    livraison.refresh_from_db()
    ancien.refresh_from_db()
    assert livraison.etat == Livraison.Etat.EN_COURS
    assert "port non autorisé" in livraison.derniere_erreur
    assert ancien.echecs_consecutifs == 1


def test_la_livraison_vers_le_8443_se_connecte_a_l_adresse_verifiee(compte, production):
    client, _ = compte
    _point(compte, "https://exemple.bf:8443/webhooks")
    (livraison,) = _repartir(_evenement(client))
    with pytest.raises(webhooks.LivraisonEchouee):
        webhooks.livrer(livraison.id)
    assert production == [(PUBLIQUE, 8443)]


def test_la_reactivation_refuse_un_port_hors_liste(compte, production, settings):
    _, admin = compte
    settings.WEBHOOKS_PORTS_AUTORISES = ()
    ancien, _ = _point(compte, "https://exemple.bf:8080/webhooks")
    webhooks.desactiver_point(ancien, auteur=admin)
    settings.WEBHOOKS_PORTS_AUTORISES = (443, 8443)
    with pytest.raises(webhooks.PointRefuse, match="443 et 8443"):
        webhooks.reactiver_point(ancien, auteur=admin)
    ancien.refresh_from_db()
    assert not ancien.actif


def _evenement_d_essai(client):
    evenement = _evenement(client)
    evenement["donnees"]["environnement"] = "TEST"
    return evenement


def test_les_echecs_d_une_livraison_d_essai_ne_comptent_pas(compte, recepteur):
    """Un tunnel pas encore lancé pendant une première intégration ne désactive
    pas le point : les livraisons d'essai n'y comptent ni en échec ni en
    réussite (choix du 1er décembre 2026, à confirmer)."""
    client, _ = compte
    point, _ = _point(compte, recepteur.url)
    seuil = webhooks.ECHECS_AVANT_DESACTIVATION
    recepteur.statuts = [500] * (seuil + 1)
    essais = [lv for _ in range(seuil + 1) for lv in _repartir(_evenement_d_essai(client))]
    for livraison in essais:
        with pytest.raises(webhooks.LivraisonEchouee):
            webhooks.livrer(livraison.id)
    point.refresh_from_db()
    assert point.actif and point.echecs_consecutifs == 0
    # Une réussite d'essai ne remet pas à zéro les échecs réels.
    recepteur.statuts = [500]
    (reelle,) = _repartir(_evenement(client))
    with pytest.raises(webhooks.LivraisonEchouee):
        webhooks.livrer(reelle.id)
    (essai,) = _repartir(_evenement_d_essai(client))
    assert webhooks.livrer(essai.id).etat == Livraison.Etat.LIVREE
    point.refresh_from_db()
    assert point.echecs_consecutifs == 1


def test_une_livraison_qui_echoue_seule_desactive_le_point_a_la_relance_documentee(
    compte, recepteur
):
    """Ce que dit la documentation (documentation.WEBHOOKS) : la première
    tentative et chaque relance comptent ; une livraison seule atteint le seuil
    à la relance nommée, et la relance suivante la trouve abandonnée."""
    from apps.api import documentation
    from apps.core.files import PALIERS_MS

    client, _ = compte
    point, _ = _point(compte, recepteur.url)
    seuil = webhooks.ECHECS_AVANT_DESACTIVATION
    assert len(PALIERS_MS) >= seuil - 1
    recepteur.statuts = [500] * seuil
    (livraison,) = _repartir(_evenement(client))
    # Tentative initiale, puis une par palier de relance.
    for tentative in range(seuil):
        with pytest.raises(webhooks.LivraisonEchouee):
            webhooks.livrer(livraison.id)
        point.refresh_from_db()
        assert point.actif == (tentative < seuil - 1)
    relance_du_seuil = documentation.RELANCES[seuil - 2]
    assert relance_du_seuil == documentation._duree(PALIERS_MS[seuil - 2])
    assert f"atteint ce seuil à sa relance de {relance_du_seuil}" in documentation.WEBHOOKS
    assert f"au {seuil}e échec de suite" in documentation.WEBHOOKS
    assert ", ".join(documentation.RELANCES[:-1]) in documentation.WEBHOOKS
    # La relance suivante trouve le point désactivé : abandonnée sans tentative.
    assert webhooks.livrer(livraison.id).etat == Livraison.Etat.REBUT
    assert len(recepteur.recus) == seuil
