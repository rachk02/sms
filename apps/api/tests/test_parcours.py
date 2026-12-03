"""Premier envoi en bac à sable, rejoué depuis le guide publié (T-110).

Règle : si le guide et ce test divergent, c'est le guide qui a tort. On corrige
le guide (`apps/api/documentation.py`, PARCOURS), jamais ce test pour le faire
passer.

Le test n'écrit pas lui-même ce que le guide annonce : il exécute les exemples
cURL publiés (méthode, adresse, en-têtes, corps) contre les vues réelles, avec
une vraie clé d'essai créée à l'écran du compte, et compare les réponses à
celles que la page affiche. Le compte est neuf, comme celui d'un intégrateur :
son administrateur, aucun crédit, aucun expéditeur approuvé. La grille
publique et la table des préfixes sont posées comme la plateforme les pose,
par ses services, pas par l'intégrateur ; le prix provisoire du poste de
développement est neutralisé. Leurs valeurs sont des données de test.

Ce test ne remplace pas le critère humain de T-110 : un premier envoi réussi
par une personne qui ne connaît pas le projet, sans poser de question.

Ce que ces tests ne couvrent pas, dit honnêtement :
- la livraison du webhook par le vrai ordonnanceur et le worker des webhooks :
  le test appelle `repartir` et `livrer` lui-même ;
- l'avancée du bac à sable par l'ordonnanceur : le test appelle
  `essais.avancer` à chaque seconde simulée ;
- les exemples PHP et cURL de vérification de signature : seuls les exemples
  Python et JavaScript sont exécutés (contre le vecteur de test) ;
- parmi les exemples de référence, seul celui de POST /v1/messages est rejoué ;
  ceux des lectures (journal, solde, expéditeurs) ne le sont pas ;
- un tunnel réel vers un poste de développement, et le https du point.
"""

import json
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser

import pytest
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.api import documentation, essais, webhooks
from apps.api.models import PointReception
from apps.api.tests.test_webhooks import Recepteur
from apps.comptes.models import CleApi, Client, Utilisateur
from apps.comptes.services import MOTIF_BAC_A_SABLE, creer_client, creer_utilisateur
from apps.core.models import EvenementSortant
from apps.credits import services as credits
from apps.credits.models import VersionGrille
from apps.expediteurs.models import Expediteur
from apps.journal.models import Message
from apps.journal.services import WEBHOOK_SORTS
from apps.telecom import prefixes
from apps.telecom.models import Connecteur
from workers.envoi import WorkerEnvoi

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "worker", "backoffice"])

BASE = "http://testserver"
ETAPES = {etape.titre[0]: etape for etape in documentation.PARCOURS}

# Données de test, pas le plan de numérotation ni la grille réelle : elles
# donnent au numéro du guide un réseau et un prix, comme le fichier de l'ARCEP
# et la grille publique publiée le feront sur la plateforme.
PREFIXES_DE_TEST = "# Données de test\nprefixe,operateur\n70,ORANGE\n"
PRIX_DE_TEST = 20


@pytest.fixture
def compte_neuf(espaces, settings):
    """Un compte tel que le back-office l'enregistre : actif, son premier
    utilisateur administrateur, rien d'autre."""
    # Côté plateforme : la table des préfixes et une grille publique en vigueur,
    # posées par leurs services. Aucun prix de secours.
    settings.SMS_PRIX_SEGMENT_PROVISOIRE = None
    # Le récepteur de test écoute sur 127.0.0.1, en http.
    settings.WEBHOOKS_ADRESSES_PRIVEES = True
    prefixes.charger(PREFIXES_DE_TEST, pays="BF")
    espaces("worker")
    agent = creer_utilisateur(
        courriel="tarifs@el-immeka.test", mot_de_passe="x-1234-abcd", nom="T", is_superuser=True
    )
    version = credits.creer_version(credits.creer_grille("Grille publique", auteur=agent))
    credits.fixer_palier(version, pays="BF", operateur="ORANGE", prix_unitaire=PRIX_DE_TEST)
    credits.publier_version(version, auteur=agent)
    client = creer_client(raison_sociale="Intégrateur Neuf SARL", forme=Client.Forme.SOCIETE)
    admin = creer_utilisateur(
        courriel="dev@integrateur.bf",
        mot_de_passe="une-phrase-de-passe-solide",
        nom="Dev",
        client=client,
        role=Utilisateur.Role.ADMIN,
        courriel_verifie_le=timezone.now(),
    )
    assert credits.solde(client.id).disponible == 0
    assert not Expediteur.objects.filter(client=client).exists()
    espaces("client")
    yield client, admin
    prefixes.charger("", pays="BF")


@pytest.fixture
def recepteur():
    serveur = Recepteur()
    yield serveur
    serveur.fermer()


def _requete(code_curl: str) -> tuple[str, str, dict, str]:
    """Méthode, chemin, en-têtes et corps d'un exemple cURL publié."""
    lignes = code_curl.split(" \\\n")
    methode, url = re.fullmatch(r"curl -X (\w+) '([^']+)'", lignes[0]).groups()
    entetes, corps = {}, ""
    for ligne in lignes[1:]:
        ligne = ligne.strip()
        if entete := re.fullmatch(r"-H '([^:]+): (.*)'", ligne):
            entetes[entete[1]] = entete[2]
        elif donnees := re.fullmatch(r"-d '(.*)'", ligne, re.S):
            corps = donnees[1]
        else:
            raise AssertionError(f"Ligne d'exemple non comprise : {ligne}")
    assert url.startswith(BASE)
    return methode, url.removeprefix(BASE), entetes, corps


def _executer(client, fiche, cle: str, **remplacements):
    """Exécute l'exemple cURL de la fiche, la clé de l'exemple remplacée par la
    vraie, et les valeurs d'exemple par celles du parcours."""
    code = documentation.exemples(fiche, BASE)["cURL"].replace(documentation.CLE_EXEMPLE, cle)
    for exemple, valeur in remplacements.items():
        code = code.replace(exemple, valeur)
    methode, chemin, entetes, corps = _requete(code)
    type_contenu = entetes.pop("Content-Type", "application/octet-stream")
    return client.generic(methode, chemin, corps, content_type=type_contenu, headers=entetes)


def _memes_champs(recu, annonce, chemin="") -> None:
    """La réponse a exactement les champs que la page montre, à tous les niveaux."""
    if isinstance(annonce, dict):
        assert isinstance(recu, dict) and recu.keys() == annonce.keys(), chemin
        for cle in annonce:
            _memes_champs(recu[cle], annonce[cle], f"{chemin}.{cle}")
    elif isinstance(annonce, list) and annonce:
        assert isinstance(recu, list) and len(recu) == len(annonce), chemin
        for rang, (a, b) in enumerate(zip(recu, annonce, strict=True)):
            _memes_champs(a, b, f"{chemin}[{rang}]")


def _sauf(objet: dict, *cles) -> dict:
    return {cle: valeur for cle, valeur in objet.items() if cle not in cles}


class _Cases(HTMLParser):
    def __init__(self, nom: str):
        super().__init__()
        self.nom, self.cases = nom, []

    def handle_starttag(self, balise, attributs):
        attributs = dict(attributs)
        if balise == "input" and attributs.get("type") == "checkbox":
            if attributs.get("name") == self.nom:
                self.cases.append((attributs.get("value"), "checked" in attributs))


def _cases_a_cocher(page: str, nom: str) -> list[tuple[str, bool]]:
    """Valeur et état coché de chaque case du formulaire, quel que soit l'ordre
    de ses attributs dans le gabarit."""
    lecteur = _Cases(nom)
    lecteur.feed(page)
    return lecteur.cases


def _declarer_point(client, admin, url: str) -> str:
    """Étape 2, à l'écran, comme le guide la décrit : l'adresse, les événements
    cochés par défaut. Rend le secret affiché."""
    etape = ETAPES["2"]
    assert reverse("webhooks") == documentation.ECRAN_WEBHOOKS
    assert documentation.ECRAN_WEBHOOKS in etape.texte
    assert "tous le sont par défaut" in etape.texte
    client.force_login(admin)
    page = client.get(documentation.ECRAN_WEBHOOKS).content.decode()
    cases = _cases_a_cocher(page, "evenements")
    assert cases and all(cochee for _, cochee in cases)
    evenements = [valeur for valeur, _ in cases]
    assert PointReception.Evenement.LIVRE in evenements
    reponse = client.post(documentation.ECRAN_WEBHOOKS, {"url": url, "evenements": evenements})
    secret = re.search(r"whsec_[A-Za-z0-9_-]+", reponse.content.decode())[0]
    client.logout()
    return secret


def _creer_cle_d_essai(client, admin) -> str:
    """Étape 1, à l'écran, comme le guide la décrit."""
    etape = ETAPES["1"]
    assert reverse("cles-api") == documentation.ECRAN_CLES
    assert documentation.ECRAN_CLES in etape.texte
    client.force_login(admin)
    page = client.get(documentation.ECRAN_CLES).content.decode()
    options = re.findall(
        r'<input type="radio" name="environnement" value="(\w+)"[^>]*><span>([^<]+)<small>', page
    )
    # Le guide dit de garder le bac à sable, proposé par défaut : c'est la
    # première option de la liste, celle que le formulaire envoie sans choix.
    assert f"« {CleApi.Environnement.TEST.label} », proposé par défaut" in etape.texte
    valeur, libelle = options[0]
    assert libelle == CleApi.Environnement.TEST.label
    reponse = client.post(
        documentation.ECRAN_CLES, {"nom": "Premier envoi", "environnement": valeur}
    )
    cle = re.search(r"sk_test_[0-9a-f]{10}_[A-Za-z0-9_-]+", reponse.content.decode())[0]
    client.logout()
    return cle


def test_une_cle_creee_sans_choisir_l_environnement_est_une_cle_d_essai(client, compte_neuf):
    """Une clé de production se choisit ; elle ne s'obtient jamais par défaut,
    pas même d'un formulaire envoyé sans le champ (choix du 1er décembre 2026,
    à confirmer par l'utilisateur)."""
    _, admin = compte_neuf
    client.force_login(admin)
    page = client.post(documentation.ECRAN_CLES, {"nom": "Sans choix"}).content.decode()
    assert re.search(r"sk_test_[0-9a-f]{10}_", page)
    assert "sk_live_" not in page


def _tourner(espaces, depuis: datetime, secondes: int) -> None:
    """L'ordonnanceur fait avancer le bac à sable une fois par seconde."""
    espaces("worker")
    for seconde in range(1, secondes + 1):
        essais.avancer(depuis + timedelta(seconds=seconde))
    espaces("client")


def test_le_premier_envoi_en_bac_a_sable_se_deroule_comme_le_guide_le_dit(
    client, compte_neuf, espaces, recepteur
):
    compte, admin = compte_neuf
    cle = _creer_cle_d_essai(client, admin)

    # Étape 2 : le point de réception, déclaré à l'écran avant l'envoi.
    secret = _declarer_point(client, admin, recepteur.url)
    recepteur.secret = secret

    # Étape 3 : l'envoi publié, puis son rejeu avec la même Idempotency-Key.
    envoi = ETAPES["3"].fiche
    reponse = _executer(client, envoi, cle)
    assert reponse.status_code == envoi.statut, reponse.content
    corps = reponse.json()
    _memes_champs(corps, envoi.reponse)
    (message,) = corps["messages"]
    (annonce,) = envoi.reponse["messages"]
    assert _sauf(corps, "messages") == _sauf(envoi.reponse, "messages")
    assert _sauf(message, "id", "recu_le") == _sauf(annonce, "id", "recu_le")
    rejeu = _executer(client, envoi, cle)
    assert rejeu.json() == corps and rejeu["Idempotent-Rejoue"] == "true"
    espaces("worker")
    assert credits.solde(compte.id).disponible == 0  # rien n'est consommé
    espaces("client")

    # Étape 4 : l'état, après l'attente annoncée.
    _tourner(
        espaces,
        datetime.fromisoformat(message["recu_le"]),
        documentation.ATTENTE_PARCOURS_S,
    )
    statut = ETAPES["4"].fiche
    lecture = _executer(client, statut, cle, **{documentation.MESSAGE_EXEMPLE: message["id"]})
    assert lecture.status_code == statut.statut
    fiche = lecture.json()
    _memes_champs(fiche, statut.reponse)
    assert fiche["etat"] == statut.reponse["etat"] == "LIVRE"
    assert [e["etat"] for e in fiche["historique"]] == [
        e["etat"] for e in statut.reponse["historique"]
    ]
    assert f"{documentation.ATTENTE_PARCOURS_S} secondes" in ETAPES["4"].texte

    # Étape 5 : l'issue part en webhook, signée, marquée TEST.
    espaces("worker")
    (evenement,) = EvenementSortant.objects.filter(
        nom=PointReception.Evenement.LIVRE, objet_id=message["id"]
    ).values("nom", "client_id", "objet_id", "auteur_id", "donnees", "cle_idempotence")
    with transaction.atomic():
        (livraison,) = webhooks.repartir(json.loads(json.dumps(evenement, default=str)))
    webhooks.livrer(livraison.id)
    (entetes, recu, valide), *_ = recepteur.recus
    assert valide
    # La vérification publiée sur la page, exécutée telle quelle.
    publiee = {}
    exec(documentation.VERIFICATION_SIGNATURE["Python"], publiee)
    assert publiee["signature_valide"](secret, recu, entetes["Signature"])
    attendu = ETAPES["5"].exemple
    corps_webhook = json.loads(recu)
    _memes_champs(corps_webhook, attendu)
    assert corps_webhook["type"] == attendu["type"]
    assert corps_webhook["id"] == attendu["id"].replace(
        documentation.MESSAGE_EXEMPLE, message["id"]
    )
    donnees = corps_webhook["donnees"]
    assert donnees["message_id"] == message["id"]
    assert _sauf(donnees, "message_id", "horodatage", "recu_le") == _sauf(
        attendu["donnees"], "message_id", "horodatage", "recu_le"
    )


def test_les_autres_issues_annoncees_a_l_etape_six(client, compte_neuf, espaces):
    compte, admin = compte_neuf
    cle = _creer_cle_d_essai(client, admin)
    texte = ETAPES["6"].texte
    attendues = {"7": "NON_LIVRE", "8": "EXPIRE", "9": "SANS_ACCUSE"}
    assert "7 (non livré), 8 (expiré) ou 9 (sans accusé" in texte
    envoi = ETAPES["3"].fiche
    assert _executer(client, envoi, cle).status_code == envoi.statut
    # Le guide prévient : la même Idempotency-Key avec un autre corps est refusée.
    autre_numero = {documentation.NUMERO_PARCOURS: documentation.NUMERO_PARCOURS[:-1] + "7"}
    refus = _executer(client, envoi, cle, **autre_numero)
    assert refus.status_code == 422
    assert refus.json()["erreur"]["code"] == "IDEMPOTENCE_REUTILISEE"
    assert "nouvelle Idempotency-Key pour chaque envoi" in texte
    assert "IDEMPOTENCE_REUTILISEE" in texte
    ids = {}
    for chiffre in attendues:
        numero = documentation.NUMERO_PARCOURS[:-1] + chiffre
        reponse = _executer(
            client,
            envoi,
            cle,
            **{
                documentation.NUMERO_PARCOURS: numero,
                envoi.idempotence: f"essai-{chiffre}",
            },
        )
        assert reponse.status_code == envoi.statut, reponse.content
        ids[chiffre] = reponse.json()["messages"][0]["id"]
    recu = timezone.now()
    _tourner(espaces, recu, 25)
    for chiffre, etat in attendues.items():
        fiche = client.get(
            f"/v1/messages/{ids[chiffre]}", headers={"Authorization": f"Bearer {cle}"}
        )
        assert fiche.json()["etat"] == etat
    # Le sans accusé n'est annoncé par aucun webhook, comme le dit la page.
    assert "SANS_ACCUSE" not in WEBHOOK_SORTS
    espaces("worker")
    assert not EvenementSortant.objects.filter(objet_id=ids["9"]).exists()


def test_les_constats_du_tableau_de_depannage(client, compte_neuf, espaces):
    compte, admin = compte_neuf
    cle = _creer_cle_d_essai(client, admin)
    entetes = {"Authorization": f"Bearer {cle}"}
    # Une adresse qui n'existe pas sous /v1/ : ROUTE_INCONNUE, dans l'enveloppe.
    absente = client.get("/v1/messagez", headers=entetes)
    assert absente.status_code == 404
    assert absente.json()["erreur"]["code"] == "ROUTE_INCONNUE"
    # Un compte suspendu : ENVOI_REFUSE, dans l'enveloppe commune, requete_id compris.
    espaces("worker")
    Client.objects.filter(id=compte.id).update(etat=Client.Etat.SUSPENDU)
    espaces("client")
    refus = _executer(client, ETAPES["3"].fiche, cle)
    assert refus.status_code == documentation.ERREURS["ENVOI_REFUSE"][0]
    assert refus.json()["erreur"].keys() == {"code", "message", "requete_id"}
    assert refus.json()["erreur"]["code"] == "ENVOI_REFUSE"


def test_sans_le_role_d_administrateur_les_cles_et_les_webhooks_sont_fermes(
    client, compte_neuf, espaces
):
    """Étape 0 : seul un administrateur du compte fait les étapes 1 et 2."""
    compte, _ = compte_neuf
    espaces("worker")
    membre = creer_utilisateur(
        courriel="membre@integrateur.bf",
        mot_de_passe="une-autre-phrase-solide",
        nom="Membre",
        client=compte,
        role=Utilisateur.Role.UTILISATEUR,
        courriel_verifie_le=timezone.now(),
    )
    espaces("client")
    assert "étapes 1 et 2" in ETAPES["0"].texte
    client.force_login(membre)
    for ecran in (documentation.ECRAN_CLES, documentation.ECRAN_WEBHOOKS):
        assert client.get(ecran).status_code == 403, ecran
        assert client.post(ecran, {"nom": "x", "url": "https://exemple.bf/x"}).status_code == 403
    espaces("worker")
    assert not CleApi.objects.filter(client=compte).exists()
    assert not PointReception.objects.filter(client=compte).exists()


def test_l_exemple_de_reference_de_l_envoi_rend_ce_que_la_page_montre(client, compte_neuf):
    """L'exemple de POST /v1/messages, copié tel quel sur un compte neuf avec
    une clé d'essai, rend la réponse que la page affiche : un message accepté,
    un refusé."""
    _, admin = compte_neuf
    cle = _creer_cle_d_essai(client, admin)
    (fiche,) = [f for f in documentation.FICHES if f.nom == "api-messages" and f.methode == "POST"]
    reponse = _executer(client, fiche, cle)
    assert reponse.status_code == fiche.statut, reponse.content
    corps = reponse.json()
    _memes_champs(corps, fiche.reponse)
    assert _sauf(corps, "messages") == _sauf(fiche.reponse, "messages")
    accepte, refuse = corps["messages"]
    annonce_accepte, annonce_refuse = fiche.reponse["messages"]
    assert _sauf(accepte, "id", "recu_le") == _sauf(annonce_accepte, "id", "recu_le")
    assert refuse == annonce_refuse


def test_sans_prefixes_ni_grille_le_premier_envoi_est_refuse(client, compte_neuf, espaces):
    """Ce que dit docs/exploitation/avant-deploiement.md : sans table des
    préfixes, RESEAU_INCONNU ; sans grille publique, TARIF_ABSENT ; bac à
    sable compris."""
    _, admin = compte_neuf
    cle = _creer_cle_d_essai(client, admin)
    envoi = ETAPES["3"].fiche
    espaces("worker")
    # La grille publiée prend fin : plus aucun tarif en vigueur.
    VersionGrille.objects.filter(publiee=True).update(fin=timezone.now())
    espaces("client")
    sans_grille = _executer(client, envoi, cle, **{envoi.idempotence: "sans-grille"})
    assert sans_grille.json()["messages"][0]["erreur"]["code"] == "TARIF_ABSENT"
    prefixes.charger("", pays="BF")
    sans_prefixes = _executer(client, envoi, cle, **{envoi.idempotence: "sans-prefixes"})
    assert sans_prefixes.json()["messages"][0]["erreur"]["code"] == "RESEAU_INCONNU"


def test_une_cle_de_production_sur_un_compte_neuf_fait_ce_que_dit_l_etape_sept(
    client, compte_neuf, espaces
):
    """Étape 7 : sur un compte neuf, au palier Découverte, un envoi avec une clé
    de production est refusé sans crédit, puis, crédité, accepté et rejeté avant
    le réseau par le worker d'envoi réel, sans rien coûter, annoncé en webhook."""
    compte, admin = compte_neuf
    texte = ETAPES["7"].texte
    assert compte.palier == Client.Palier.DECOUVERTE
    assert f"« {Client.Palier.DECOUVERTE.label} »" in texte and MOTIF_BAC_A_SABLE in texte
    assert reverse("numeros-test") == documentation.ECRAN_NUMEROS_TEST
    assert documentation.ECRAN_NUMEROS_TEST in texte
    client.force_login(admin)
    page = client.get(documentation.ECRAN_CLES).content.decode()
    options = dict(
        (libelle, valeur)
        for valeur, libelle in re.findall(
            r'<input type="radio" name="environnement" value="(\w+)"[^>]*><span>([^<]+)<small>',
            page,
        )
    )
    reponse = client.post(
        documentation.ECRAN_CLES,
        {"nom": "Production", "environnement": options[CleApi.Environnement.LIVE.label]},
    )
    cle = re.search(r"sk_live_[0-9a-f]{10}_[A-Za-z0-9_-]+", reponse.content.decode())[0]
    client.logout()
    envoi = ETAPES["3"].fiche
    entetes = {"Authorization": f"Bearer {cle}"}

    # Sans crédit : SOLDE_INSUFFISANT, comme l'étape le dit.
    refus = _executer(client, envoi, cle, **{envoi.idempotence: "production-sans-credit"})
    assert refus.status_code == 422
    assert refus.json()["messages"][0]["erreur"]["code"] == "SOLDE_INSUFFISANT"
    assert "SOLDE_INSUFFISANT" in texte

    # Crédité, avec une liaison : accepté, puis rejeté avant le réseau.
    espaces("worker")
    credits.acheter(compte.id, 1_000, reference="essai-etape-7")
    Connecteur.objects.create(
        nom="simule-etape-7",
        operateur="ORANGE",
        type=Connecteur.Type.SIMULE,
        etat_liaison=Connecteur.EtatLiaison.CONNECTE,
        debit_max=100,
        parametres={"taux_echec": 0, "graine": 7},
    )
    espaces("client")
    accepte = _executer(client, envoi, cle, **{envoi.idempotence: "production-1"})
    assert accepte.status_code == 202, accepte.content
    assert "accepté (202)" in texte
    message_id = accepte.json()["messages"][0]["id"]
    espaces("worker")
    message = Message.objects.get(id=message_id)
    WorkerEnvoi(files=[])._soumettre(
        {"message_id": str(message.id), "date_reception": message.date_reception.isoformat()}
    )
    message.refresh_from_db()
    assert (message.etat, message.motif_echec) == ("REJETE", MOTIF_BAC_A_SABLE)
    assert message.date_soumission is None  # jamais parti vers le réseau
    # Sans rien coûter : rien de réservé, rien de consommé.
    assert credits.solde(compte.id).disponible == 1_000
    assert EvenementSortant.objects.filter(
        nom=PointReception.Evenement.ECHEC, objet_id=message.id
    ).exists()
    assert PointReception.Evenement.ECHEC.value in texte
    espaces("client")
    fiche = client.get(f"/v1/messages/{message_id}", headers=entetes).json()
    assert (fiche["etat"], fiche["motif_echec"]) == ("REJETE", MOTIF_BAC_A_SABLE)
