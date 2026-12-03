"""Documentation de l'API publique, issue du code (T-110).

Une seule source : ce module. Le schéma OpenAPI (`/v1/openapi.json`) et la
page de documentation (`/documentation/api`) en sont tirés, comme les exemples
dans les quatre langages. Les chemins viennent des routes déclarées dans
`apps/api/urls.py`, les codes de refus des envois de
`campagnes.services.accepter_unitaires`, les événements de webhook du modèle
`PointReception`. Les tests (`apps/api/tests/test_documentation.py`) refusent
une route sans fiche, une fiche sans route, des méthodes qui diffèrent de
celles de la vue, un code d'erreur rendu par le code mais absent d'ici ou
documenté ici mais jamais rendu, et un texte d'en-tête qui s'écarterait de la
politique de version.

La page commence par un parcours de premier envoi en bac à sable (`PARCOURS`),
que `apps/api/tests/test_parcours.py` rejoue contre les vues réelles, et porte
un tableau symptôme et cause (`DEPANNAGE`) qui couvre chaque code rendu.
"""

import json
import re
from dataclasses import dataclass, field

from django.urls import URLPattern

from apps.campagnes.services import LOT_MAXIMUM, SEGMENTS_MAXIMUM
from apps.comptes.models import CleApi, Client, Utilisateur
from apps.comptes.services import MOTIF_BAC_A_SABLE
from apps.core.files import PALIERS_MS
from apps.telecom.numero_court import numero_court

from .auth import VERSION
from .essais import DELAI_ACCUSE
from .models import PointReception
from .webhooks import DELAI_S, ECHECS_AVANT_DESACTIVATION, TOLERANCE_S, signer

TITRE = "API EL-IMMEKA SMS"
CLE_EXEMPLE = "sk_test_0a1b2c3d4e_VotreSecretIci"
MESSAGE_EXEMPLE = "019a5f3e-7c2b-7d41-9a8e-3f2b1c0d4e5a"
# Le numéro court de la plateforme est un réglage, factice jusqu'à son
# attribution : les exemples le lisent, ils ne l'écrivent pas.
NUMERO_COURT = numero_court()

# Texte repris tel quel de docs/api/politique-de-version.md (T-105) ; un test
# vérifie qu'il n'en diverge pas.
REGLES_INTEGRATEUR = (
    "Ignorez les champs que vous ne connaissez pas. Une réponse peut gagner un "
    "champ à tout moment, sans changement de version : ne validez pas les réponses "
    "contre un schéma strict qui refuserait un champ supplémentaire, et ne "
    "reconstruisez pas un objet en exigeant qu'il n'ait que les champs documentés.",
    "Prévoyez une branche par défaut pour toute liste fermée. Un état de message "
    "ou un code d'erreur nouveau peut apparaître ; il est annoncé à l'avance au "
    "journal des modifications, mais votre code ne doit pas tomber s'il le reçoit "
    "avant d'avoir été mis à jour. Traitez un état inconnu comme un état non final, "
    "et un code d'erreur inconnu selon son code HTTP.",
    "Ne dépendez pas de l'ordre des champs dans une réponse, ni de l'ordre des en-têtes.",
)

AUTHENTIFICATION = (
    "Chaque appel porte la clé du compte dans l'en-tête Authorization: Bearer <clé>. "
    "Une clé se crée dans l'espace du compte, rubrique Clés d'API, par un "
    "administrateur ; elle n'est montrée qu'une fois. Une clé révoquée est refusée "
    "aussitôt. Les clés sk_live_ visent de vrais destinataires et consomment du "
    "crédit, une fois le dossier d'ouverture du compte approuvé (voir Premier envoi, "
    "étape 7)."
)

BAC_A_SABLE = (
    "Une clé sk_test_ ouvre le bac à sable : mêmes routes, mêmes contrôles, réponses "
    "de même forme qu'en production, mais aucun message ne part, aucun crédit n'est "
    "consommé et le plafond du compte n'est pas décompté. Le dernier chiffre du numéro "
    "choisit l'accusé simulé : 0 à 6 livré, 7 non livré, 8 expiré, 9 sans accusé. Le "
    "message est soumis une seconde après sa réception, son accusé arrive quatre "
    "secondes après la réception (vingt pour le sans accusé), et l'issue livrée, non livrée ou "
    "expirée part en webhook avec environnement TEST dans les données ; le sans accusé "
    "n'est annoncé par aucun webhook, en production non plus : lisez son statut. Les "
    "messages d'essai restent lisibles trente "
    "jours, uniquement avec une clé d'essai ; une clé d'idempotence d'essai ne sert "
    "jamais en production."
)

QUOTAS = (
    "Chaque clé dispose d'une rafale par seconde et d'un débit soutenu par minute ; "
    "le compte, d'un plafond horaire et journalier de messages. Les en-têtes "
    "Quota-Cle-Seconde-Restant, Quota-Cle-Minute-Restant, Quota-Compte-Heure-Restant "
    "et Quota-Compte-Jour-Restant (et leurs pendants -Limite) accompagnent chaque "
    "réponse. Au-delà du quota de la clé : 429 QUOTA_CLE_DEPASSE et Retry-After, en "
    "secondes."
)

IDEMPOTENCE = (
    "Un POST /v1/messages peut porter l'en-tête Idempotency-Key (255 caractères au "
    "plus), recommandé : rejoué avec la même clé et le même corps dans les "
    "vingt-quatre heures, il rend la même réponse, avec Idempotent-Rejoue: true, sans "
    "envoyer une seconde fois. Après une coupure réseau, rejouez toujours avec la "
    "même clé."
)

# Codes d'erreur de l'enveloppe {"erreur": {"code", "message", "requete_id"}}.
ERREURS = {
    "CLE_INVALIDE": (401, "Clé absente, inconnue, mal formée ou révoquée."),
    "METHODE_REFUSEE": (405, "Méthode HTTP non prise en charge par cette route."),
    "QUOTA_CLE_DEPASSE": (429, "Quota de la clé atteint ; réessayer après Retry-After."),
    "CORPS_INVALIDE": (400, "Corps illisible, pas un objet JSON, ou liste de messages vide."),
    "LOT_TROP_GRAND": (400, f"Plus de {LOT_MAXIMUM} messages dans un lot."),
    "IDEMPOTENCE_INVALIDE": (400, "Clé d'idempotence de plus de 255 caractères."),
    "IDEMPOTENCE_REUTILISEE": (422, "Clé d'idempotence déjà servie pour un autre corps."),
    "ENVOI_REFUSE": (422, "Envoi refusé pour tout le compte (compte suspendu, par exemple)."),
    "SOLDE_OCCUPE": (503, "Solde occupé par une autre opération ; réessayer après Retry-After."),
    "RECHERCHE_REFUSEE": (400, "Plage de dates, filtre, curseur ou limite invalide."),
    "MESSAGE_INCONNU": (404, "Aucun message de ce compte ne porte cet identifiant."),
    "ROUTE_INCONNUE": (404, "Aucune route de l'API à cette adresse sous /v1/."),
}

# Refus message par message d'un envoi, dans `messages[].erreur.code`.
REFUS = {
    "NUMERO_INVALIDE": "Numéro illisible ou hors du plan de numérotation.",
    "RESEAU_INCONNU": "Le préfixe du numéro ne correspond à aucun réseau servi.",
    "TEXTE_VIDE": "Texte absent ou blanc.",
    "TEXTE_TROP_LONG": f"Plus de {SEGMENTS_MAXIMUM} segments.",
    "EXPEDITEUR_NON_AUTORISE": "Expéditeur non approuvé sur le réseau du numéro.",
    "TARIF_ABSENT": "Aucun tarif en vigueur pour ce réseau.",
    "PLAFOND_COMPTE": "Plafond horaire ou journalier du compte atteint.",
    "SOLDE_INSUFFISANT": "Disponible insuffisant pour ce message.",
}

ETATS = {
    "RECU": "Accepté, en attente de traitement.",
    "EN_ATTENTE": "Retenu (fenêtre légale d'envoi, par exemple).",
    "EN_FILE": "Dans la file de son réseau.",
    "SOUMIS": "Remis à l'opérateur ; l'accusé est attendu.",
    "LIVRE": "Livré au téléphone (final).",
    "NON_LIVRE": "Non livré selon l'opérateur (final).",
    "EXPIRE": "Expiré chez l'opérateur sans livraison (final).",
    "SANS_ACCUSE": "Aucun accusé reçu dans le délai (final).",
    "REJETE": "Refusé avant ou à la soumission ; le crédit est rendu (final).",
    "ANNULE": "Annulé avant la soumission (final).",
}


@dataclass(frozen=True)
class Parametre:
    nom: str
    ou: str  # path, query, header
    description: str
    obligatoire: bool = False
    type: str = "string"


@dataclass(frozen=True)
class Fiche:
    nom: str  # nom de la route dans apps/api/urls.py
    methode: str
    resume: str
    description: str
    reponse: dict
    statut: int = 200
    parametres: tuple[Parametre, ...] = ()
    corps: dict | None = None
    erreurs: tuple[str, ...] = ()
    chemin_exemple: dict = field(default_factory=dict)
    requete_exemple: str = ""
    # Idempotency-Key des exemples d'un POST : une par fiche, jamais la même
    # pour deux corps publiés, sinon l'exemple copié tel quel serait refusé
    # (422 IDEMPOTENCE_REUTILISEE). Un test y veille.
    idempotence: str = ""


ENVOI_REPONSE = {
    "acceptes": 1,
    "rejetes": 1,
    "messages": [
        {
            "rang": 0,
            "id": MESSAGE_EXEMPLE,
            "etat": "RECU",
            "numero": "+22670000001",
            "reseau": "ORANGE",
            "expediteur": NUMERO_COURT,
            "segments": 1,
            "cout": 20,
            "recu_le": "2026-11-08T09:15:02.481+00:00",
        },
        {
            "rang": 1,
            "erreur": {
                "code": "NUMERO_INVALIDE",
                "message": "Numéro invalide : caractères non numériques.",
            },
        },
    ],
}

LIGNE_JOURNAL = {
    "id": MESSAGE_EXEMPLE,
    "etat": "LIVRE",
    "numero": "+22670000001",
    "reseau": "ORANGE",
    "expediteur": NUMERO_COURT,
    "cout": 20,
    "motif_echec": None,
    "campagne_id": None,
    "recu_le": "2026-11-08T09:15:02.481+00:00",
}

FICHES = (
    Fiche(
        nom="api-messages",
        methode="POST",
        resume="Envoyer un message ou un lot",
        description=(
            "Un message (l'objet seul) ou un lot sous `messages`, "
            f"{LOT_MAXIMUM} au plus. Réponse 202 dès l'acceptation, un identifiant par "
            "message accepté et un refus nommé pour chaque autre, dans l'ordre et par "
            "rang ; un refus n'annule pas les autres. Rien d'accepté : 422 avec le même "
            "détail. Le suivi est asynchrone : statut par message ou webhook. "
            "`expediteur` est facultatif (numéro court par défaut) ; un champ inconnu "
            "est ignoré."
        ),
        statut=202,
        parametres=(
            Parametre("Idempotency-Key", "header", "Clé d'idempotence, 255 caractères au plus."),
        ),
        corps={
            "messages": [
                {"numero": "70000001", "texte": "Votre commande est prête."},
                {"numero": "abc", "texte": "Votre commande est prête."},
            ]
        },
        reponse=ENVOI_REPONSE,
        idempotence="commande-42",
        erreurs=(
            "CORPS_INVALIDE",
            "LOT_TROP_GRAND",
            "IDEMPOTENCE_INVALIDE",
            "IDEMPOTENCE_REUTILISEE",
            "ENVOI_REFUSE",
            "SOLDE_OCCUPE",
        ),
    ),
    Fiche(
        nom="api-messages",
        methode="GET",
        resume="Lire le journal des messages",
        description=(
            "Des plus récents aux plus anciens, bornés par une plage de dates : `debut` "
            "et `fin` (AAAA-MM-JJ), 31 jours au plus ; sans aucune des deux, les sept "
            "derniers jours. Pagination par curseur : `suivant` se repasse tel quel "
            "dans `apres`, stable même si des messages arrivent pendant le parcours."
        ),
        parametres=(
            Parametre("debut", "query", "Premier jour inclus, AAAA-MM-JJ."),
            Parametre("fin", "query", "Dernier jour inclus, AAAA-MM-JJ."),
            Parametre("etat", "query", "Un état de message."),
            Parametre("numero", "query", "Numéro du destinataire."),
            Parametre("campagne", "query", "Identifiant de campagne."),
            Parametre("limite", "query", "De 1 à 200, 50 par défaut.", type="integer"),
            Parametre("apres", "query", "Curseur rendu dans `suivant`."),
        ),
        reponse={
            "messages": [LIGNE_JOURNAL],
            "suivant": (
                "MjAyNi0xMS0wOFQwOToxNTowMi40ODEwMDArMDA6MDBfMDE5YTVmM2UtN2MyYi03ZDQx"
                "LTlhOGUtM2YyYjFjMGQ0ZTVh"
            ),
            "a_suivre": True,
        },
        erreurs=("RECHERCHE_REFUSEE",),
        requete_exemple="?debut=2026-11-01&fin=2026-11-08&limite=50",
    ),
    Fiche(
        nom="api-message",
        methode="GET",
        resume="Statut d'un message",
        description="Le statut d'un message, son coût, ses instants et son historique daté.",
        parametres=(
            Parametre("message_id", "path", "Identifiant rendu à l'envoi.", obligatoire=True),
        ),
        reponse={
            **LIGNE_JOURNAL,
            "segments": 1,
            "encodage": "GSM7",
            "soumis_le": "2026-11-08T09:15:03.120+00:00",
            "accuse_le": "2026-11-08T09:15:07.954+00:00",
            "diagnostic": None,
            "historique": [
                {"etat": "RECU", "horodatage": "2026-11-08T09:15:02.481+00:00"},
                {"etat": "SOUMIS", "horodatage": "2026-11-08T09:15:03.120+00:00"},
                {"etat": "LIVRE", "horodatage": "2026-11-08T09:15:07.954+00:00"},
            ],
        },
        erreurs=("MESSAGE_INCONNU",),
        chemin_exemple={"message_id": MESSAGE_EXEMPLE},
    ),
    Fiche(
        nom="api-solde",
        methode="GET",
        resume="Solde du compte",
        description="Acquis, réservé et disponible, en FCFA entiers.",
        reponse={"acquis": 150000, "reserve": 2400, "disponible": 147600, "devise": "XOF"},
    ),
    Fiche(
        nom="api-expediteurs",
        methode="GET",
        resume="Identifiants d'expéditeur",
        description=(
            "Chaque identifiant, son état et son état sur chaque réseau (`null` : jamais "
            "soumis sur ce réseau)."
        ),
        reponse={
            "expediteurs": [
                {
                    "libelle": "BOUTIQUE",
                    "etat": "ACTIF",
                    "par_defaut": True,
                    "reseaux": {
                        "ORANGE": {"etat": "APPROUVE", "expire_le": None},
                        "MOOV": {"etat": "EN_INSTRUCTION", "expire_le": None},
                        "TELECEL": None,
                    },
                }
            ]
        },
    ),
)

# Erreurs communes à toute route authentifiée.
ERREURS_COMMUNES = ("CLE_INVALIDE", "METHODE_REFUSEE", "QUOTA_CLE_DEPASSE")


def routes_publiques() -> dict[str, str]:
    """Nom de route vers chemin OpenAPI, tirés de `apps/api/urls.py`."""
    from . import urls

    return {
        motif.name: "/" + re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", str(motif.pattern))
        for motif in urls.urlpatterns
        if isinstance(motif, URLPattern)
        and str(motif.pattern).startswith("v1/")
        and motif.name not in ("api-openapi", "api-route-inconnue")
    }


def chemin(fiche: Fiche) -> str:
    return routes_publiques()[fiche.nom]


def _url_exemple(fiche: Fiche, base: str) -> str:
    adresse = chemin(fiche)
    for nom, valeur in fiche.chemin_exemple.items():
        adresse = adresse.replace("{" + nom + "}", valeur)
    return f"{base}{adresse}{fiche.requete_exemple}"


def exemples(fiche: Fiche, base: str) -> dict[str, str]:
    """Un appel complet dans chaque langage, tiré de la fiche."""
    url = _url_exemple(fiche, base)
    corps = json.dumps(fiche.corps, ensure_ascii=False, indent=2) if fiche.corps else ""
    idempotence = fiche.methode == "POST"
    curl = [f"curl -X {fiche.methode} '{url}'", f"  -H 'Authorization: Bearer {CLE_EXEMPLE}'"]
    if idempotence:
        curl.append(f"  -H 'Idempotency-Key: {fiche.idempotence}'")
    if corps:
        en_ligne = json.dumps(fiche.corps, ensure_ascii=False)
        curl += ["  -H 'Content-Type: application/json'", f"  -d '{en_ligne}'"]
    python = [
        "import requests",
        "",
        f"reponse = requests.{fiche.methode.lower()}(",
        f'    "{url}",',
        f'    headers={{"Authorization": "Bearer {CLE_EXEMPLE}"'
        + (f', "Idempotency-Key": "{fiche.idempotence}"' if idempotence else "")
        + "},",
    ]
    if corps:
        python.append(f"    json={corps.replace(chr(10), chr(10) + '    ')},")
    python += ["    timeout=30,", ")", "print(reponse.status_code, reponse.json())"]
    entetes_js = [f'"Authorization": "Bearer {CLE_EXEMPLE}"']
    if idempotence:
        entetes_js.append(f'"Idempotency-Key": "{fiche.idempotence}"')
    if corps:
        entetes_js.append('"Content-Type": "application/json"')
    javascript = [
        f'const reponse = await fetch("{url}", {{',
        f'  method: "{fiche.methode}",',
        "  headers: { " + ", ".join(entetes_js) + " },",
    ]
    if corps:
        javascript.append(f"  body: JSON.stringify({corps.replace(chr(10), chr(10) + '  ')}),")
    javascript += ["});", "console.log(reponse.status, await reponse.json());"]
    entetes_php = [f"'Authorization: Bearer {CLE_EXEMPLE}'"]
    if idempotence:
        entetes_php.append(f"'Idempotency-Key: {fiche.idempotence}'")
    if corps:
        entetes_php.append("'Content-Type: application/json'")
    php = [
        "<?php",
        f"$ch = curl_init('{url}');",
        "curl_setopt_array($ch, [",
        f"    CURLOPT_CUSTOMREQUEST => '{fiche.methode}',",
        "    CURLOPT_RETURNTRANSFER => true,",
        "    CURLOPT_HTTPHEADER => [" + ", ".join(entetes_php) + "],",
    ]
    if corps:
        php.append(
            "    CURLOPT_POSTFIELDS => json_encode("
            + _php(fiche.corps)
            + ", JSON_UNESCAPED_UNICODE),"
        )
    php += [
        "]);",
        "$corps = json_decode(curl_exec($ch), true);",
        "echo curl_getinfo($ch, CURLINFO_HTTP_CODE), PHP_EOL;",
        "print_r($corps);",
    ]
    return {
        "cURL": " \\\n".join(curl),
        "PHP": "\n".join(php),
        "Python": "\n".join(python),
        "JavaScript": "\n".join(javascript),
    }


def _php(valeur) -> str:
    if isinstance(valeur, dict):
        return "[" + ", ".join(f"'{cle}' => {_php(v)}" for cle, v in valeur.items()) + "]"
    if isinstance(valeur, list):
        return "[" + ", ".join(_php(v) for v in valeur) + "]"
    if isinstance(valeur, bool):
        return "true" if valeur else "false"
    if isinstance(valeur, int | float):
        return str(valeur)
    return "'" + str(valeur).replace("\\", "\\\\").replace("'", "\\'") + "'"


# Premier envoi en bac à sable, en tête de la page.
#
# `apps/api/tests/test_parcours.py` rejoue ce parcours contre les vues réelles,
# avec une vraie clé d'essai créée à l'écran du compte, en exécutant les
# exemples cURL tels qu'ils sont publiés. Si le guide et le test divergent,
# c'est le guide qui a tort : on corrige le guide, jamais le test pour le faire
# passer.

ECRAN_CLES = "/compte/cles-api"
ECRAN_WEBHOOKS = "/compte/webhooks"
ECRAN_NUMEROS_TEST = "/compte/numeros-test"
# Finit par 1 : accusé simulé « livré ». Le réseau affiché (ORANGE) n'est
# qu'un exemple : le réseau d'un préfixe vient du fichier de l'ARCEP chargé par
# l'exploitation (`charger_prefixes`), jamais du code.
NUMERO_PARCOURS = "70000001"
# Accusé quatre secondes après la réception, constaté au tour suivant de
# l'ordonnanceur, qui tourne chaque seconde.
ATTENTE_PARCOURS_S = int(DELAI_ACCUSE.total_seconds()) + 1


@dataclass(frozen=True)
class Etape:
    titre: str
    texte: str
    fiche: Fiche | None = None
    # Ce que l'intégrateur reçoit à cette étape, quand ce n'est pas la réponse
    # d'une route (le webhook).
    exemple: dict | None = None


ENVOI_PARCOURS = Fiche(
    nom="api-messages",
    methode="POST",
    resume="Envoyer un message d'essai",
    description="",
    statut=202,
    corps={"numero": NUMERO_PARCOURS, "texte": "Bonjour depuis le bac à sable."},
    idempotence="premier-envoi-1",
    reponse={
        "acceptes": 1,
        "rejetes": 0,
        "messages": [
            {
                "rang": 0,
                "id": MESSAGE_EXEMPLE,
                "etat": "RECU",
                "numero": "+226" + NUMERO_PARCOURS,
                "reseau": "ORANGE",
                "expediteur": NUMERO_COURT,
                "segments": 1,
                "cout": 20,
                "recu_le": "2026-11-08T09:15:02.481+00:00",
            }
        ],
    },
)

STATUT_PARCOURS = Fiche(
    nom="api-message",
    methode="GET",
    resume="Lire l'état du message",
    description="",
    reponse={
        "id": MESSAGE_EXEMPLE,
        "etat": "LIVRE",
        "numero": "+226" + NUMERO_PARCOURS,
        "reseau": "ORANGE",
        "expediteur": NUMERO_COURT,
        "cout": 20,
        "motif_echec": None,
        "campagne_id": None,
        "recu_le": "2026-11-08T09:15:02.481+00:00",
        "segments": 1,
        "encodage": "GSM7",
        "soumis_le": "2026-11-08T09:15:03.502+00:00",
        "accuse_le": "2026-11-08T09:15:06.517+00:00",
        "diagnostic": None,
        "historique": [
            {"etat": "RECU", "horodatage": "2026-11-08T09:15:02.481+00:00"},
            {"etat": "SOUMIS", "horodatage": "2026-11-08T09:15:03.502+00:00"},
            {"etat": "LIVRE", "horodatage": "2026-11-08T09:15:06.517+00:00"},
        ],
    },
    chemin_exemple={"message_id": MESSAGE_EXEMPLE},
)

WEBHOOK_PARCOURS = {
    "id": f"webhook:essai:{MESSAGE_EXEMPLE}:LIVRE",
    "type": PointReception.Evenement.LIVRE.value,
    "cree_le": "2026-11-08T09:15:06.531+00:00",
    "donnees": {
        "message_id": MESSAGE_EXEMPLE,
        "etat": "LIVRE",
        "numero": "+226" + NUMERO_PARCOURS,
        "reseau": "ORANGE",
        "motif_echec": None,
        "horodatage": "2026-11-08T09:15:06.517+00:00",
        "recu_le": "2026-11-08T09:15:02.481+00:00",
        "environnement": "TEST",
    },
}

ADMINISTRATEUR = Utilisateur.Role.ADMIN.label.lower()

PARCOURS = (
    Etape(
        "0. Avant de commencer",
        "Il n'y a pas d'inscription en ligne : le compte est ouvert par EL-IMMEKA, qui "
        f"en enregistre le premier utilisateur, {ADMINISTRATEUR}. Les clés d'API et "
        f"les points de réception des webhooks se gèrent par un {ADMINISTRATEUR}, et "
        "par lui seul : sans ce rôle, demandez à un administrateur du compte de faire "
        "les étapes 1 et 2 pour vous, ou de vous donner son rôle. La clé et le secret "
        "de signature ne s'affichent qu'une fois : il vous les transmet par un canal "
        "sûr, jamais par courriel en clair.",
    ),
    Etape(
        "1. Obtenir une clé d'essai",
        f"Dans l'espace du compte, rubrique Clés d'API ({ECRAN_CLES}), donnez un nom à "
        f"la clé et gardez l'environnement « {CleApi.Environnement.TEST.label} », "
        f"proposé par défaut (une clé « {CleApi.Environnement.LIVE.label} » vise de "
        "vrais destinataires, voir l'étape 7). Copiez la clé sk_test_... affichée : "
        "elle ne sera plus jamais montrée. Une clé ouvre toutes les routes de son "
        "compte, sans droit à régler, et le bac à sable ne demande ni crédit ni "
        "expéditeur approuvé.",
    ),
    Etape(
        "2. Déclarer un point de réception (facultatif)",
        "Pour recevoir l'issue du message sans la demander, déclarez avant l'envoi, "
        f"rubrique Webhooks ({ECRAN_WEBHOOKS}), l'adresse qui la recevra, l'événement "
        f"{PointReception.Evenement.LIVRE.value} coché (tous le sont par défaut). Copiez "
        "le secret de signature whsec_... affiché : il ne sera plus jamais montré. Le "
        "point doit être une adresse https publique : depuis un poste de développement, "
        "passez par un tunnel vers votre machine. Sans point de réception, passez à "
        "l'étape 3 : l'étape 4 suffit pour connaître l'issue.",
    ),
    Etape(
        "3. Envoyer un message",
        "Un POST /v1/messages avec la clé, un en-tête Idempotency-Key et le message. "
        "Sans champ expediteur, le message part du numéro court de la plateforme, "
        "toujours autorisé. Le numéro finit par 1 : son accusé simulé sera « livré ». "
        "La réponse 202 donne l'identifiant du message dans messages[0].id ; gardez-le. "
        "Après une coupure réseau, renvoyez la même requête avec la même "
        "Idempotency-Key : vous recevez la même réponse, avec l'en-tête "
        "Idempotent-Rejoue: true, et rien n'est envoyé deux fois.",
        fiche=ENVOI_PARCOURS,
    ),
    Etape(
        "4. Lire son état",
        f"Environ {ATTENTE_PARCOURS_S} secondes plus tard, GET /v1/messages/{{id}} "
        "rend l'état LIVRE et son historique daté : RECU, SOUMIS, LIVRE. Avant, "
        "l'état est RECU ou SOUMIS : relisez jusqu'à un état final.",
        fiche=STATUT_PARCOURS,
    ),
    Etape(
        "5. Recevoir le webhook (facultatif)",
        "Si vous avez déclaré un point de réception à l'étape 2, il reçoit l'issue du "
        "message en POST, signée comme en production, avec environnement TEST dans les "
        "données. Vérifiez la signature avec le secret de l'étape 2 (voir Vérifier la "
        "signature, plus bas).",
        exemple=WEBHOOK_PARCOURS,
    ),
    Etape(
        "6. Essayer les autres issues",
        "Recommencez avec un numéro qui finit par 7 (non livré), 8 (expiré) ou 9 (sans "
        "accusé, constaté après vingt secondes, sans webhook), et une nouvelle "
        "Idempotency-Key pour chaque envoi : la même clé avec un autre corps est "
        "refusée (422 IDEMPOTENCE_REUTILISEE).",
    ),
    Etape(
        "7. Passer en production",
        "Remplacez la clé d'essai par une clé "
        f"« {CleApi.Environnement.LIVE.label} » (sk_live_...) : mêmes routes, mêmes "
        "réponses. Pour qu'un message parte vraiment, trois conditions. Le compte a "
        f"quitté le palier « {Client.Palier.DECOUVERTE.label} », celui de tout compte "
        "neuf, par l'approbation de son dossier d'ouverture par EL-IMMEKA, ou bien "
        "le numéro est l'un de ses numéros de test vérifiés (rubrique Numéros de test, "
        f"{ECRAN_NUMEROS_TEST}, réservée aux administrateurs : chaque numéro y reçoit "
        "un code gratuit par SMS, à saisir). Sinon, "
        "l'envoi est accepté (202) puis rejeté avant le réseau, état REJETE, "
        f"motif_echec {MOTIF_BAC_A_SABLE}, sans rien coûter, annoncé par le webhook "
        f"{PointReception.Evenement.ECHEC.value}. Le disponible du compte couvre le coût "
        "du message, réservé dès l'acceptation : sinon, refus SOLDE_INSUFFISANT. Un "
        "champ expediteur, s'il est donné, nomme un identifiant approuvé sur le réseau "
        "du numéro : sans lui, le message part du numéro court.",
    ),
)


# Symptôme et cause : une ligne par code d'erreur et par refus, plus les cas
# sans code. Le code HTTP n'est pas écrit ici, il est lu dans ERREURS ; un test
# vérifie que chaque code a sa ligne et qu'aucune ligne n'invente de code.


@dataclass(frozen=True)
class Symptome:
    code: str | None
    cause: str
    remede: str
    # Le constat, pour une ligne sans code d'erreur.
    constat: str = ""


# Ces cas viennent du crédit et du plafond du compte, que le bac à sable ne
# touche pas.
PRODUCTION_SEULEMENT = frozenset({"SOLDE_OCCUPE", "PLAFOND_COMPTE", "SOLDE_INSUFFISANT"})

DEPANNAGE = (
    Symptome(
        "CLE_INVALIDE",
        "En-tête Authorization absent ou sans le mot Bearer, clé tronquée à la copie, "
        "ou clé révoquée.",
        "Envoyez Authorization: Bearer suivi de la clé entière. Une clé perdue ne se "
        "relit pas : révoquez-la et créez-en une autre.",
    ),
    Symptome(
        "METHODE_REFUSEE",
        "Méthode HTTP que la route ne prend pas.",
        "L'en-tête Allow de la réponse liste les méthodes acceptées.",
    ),
    Symptome(
        "QUOTA_CLE_DEPASSE",
        "Trop d'appels par seconde ou par minute avec cette clé.",
        "Attendez le nombre de secondes de Retry-After ; regroupez les envois en lots.",
    ),
    Symptome(
        "CORPS_INVALIDE",
        "Corps qui n'est pas un objet JSON, messages qui n'est pas une liste d'objets, "
        "ou liste vide.",
        'Envoyez un objet JSON : un message seul, ou {"messages": [...]}.',
    ),
    Symptome(
        "LOT_TROP_GRAND",
        f"Plus de {LOT_MAXIMUM} messages dans un même appel.",
        "Découpez le lot en plusieurs appels.",
    ),
    Symptome(
        "IDEMPOTENCE_INVALIDE",
        "Idempotency-Key de plus de 255 caractères.",
        "Prenez une clé plus courte, un identifiant de commande par exemple.",
    ),
    Symptome(
        "IDEMPOTENCE_REUTILISEE",
        "La même Idempotency-Key a déjà servi, dans les vingt-quatre heures, pour un autre corps.",
        "Une clé par envoi distinct ; ne réutilisez une clé que pour rejouer le même "
        "envoi à l'identique.",
    ),
    Symptome(
        "ENVOI_REFUSE",
        "Le compte n'envoie plus rien : suspendu ou clos.",
        "Écrivez au support en joignant requete_id.",
    ),
    Symptome(
        "SOLDE_OCCUPE",
        "Le solde est verrouillé par une autre opération en cours.",
        "Réessayez après Retry-After, avec la même Idempotency-Key.",
    ),
    Symptome(
        "RECHERCHE_REFUSEE",
        "Plage de plus de 31 jours, date qui n'est pas au format AAAA-MM-JJ, limite "
        "hors de 1 à 200, ou curseur abîmé.",
        "Corrigez le paramètre nommé dans le message d'erreur.",
    ),
    Symptome(
        "MESSAGE_INCONNU",
        "Identifiant d'un autre compte, mal copié, ou lu avec la clé de l'autre "
        "environnement : un message d'essai ne se lit qu'avec une clé d'essai, un "
        "message réel qu'avec une clé de production.",
        "Relisez avec une clé du même environnement que l'envoi.",
    ),
    Symptome(
        "ROUTE_INCONNUE",
        "Adresse sous /v1/ qui ne correspond à aucune route : chemin mal écrit, ou "
        "identifiant qui n'est pas un UUID.",
        "Reprenez l'adresse de la route dans cette page. Sans le préfixe /v1/, la réponse "
        "ne vient pas de l'API.",
    ),
    Symptome(
        "NUMERO_INVALIDE",
        "Numéro illisible, trop court ou trop long.",
        "Huit chiffres, ou le format international +226 suivi des huit chiffres.",
    ),
    Symptome(
        "RESEAU_INCONNU",
        "Le préfixe du numéro ne correspond à aucun réseau servi.",
        "Vérifiez le numéro ; un numéro hors du pays n'est pas servi.",
    ),
    Symptome("TEXTE_VIDE", "Champ texte absent ou blanc.", "Renseignez texte."),
    Symptome(
        "TEXTE_TROP_LONG",
        f"Le texte dépasse {SEGMENTS_MAXIMUM} segments.",
        "Raccourcissez le texte ; un caractère hors de l'alphabet GSM réduit chaque "
        "segment à 70 caractères.",
    ),
    Symptome(
        "EXPEDITEUR_NON_AUTORISE",
        "Le champ expediteur nomme un identifiant non approuvé sur le réseau du numéro, "
        "en bac à sable comme en production.",
        "Retirez expediteur pour partir du numéro court, ou attendez l'approbation de "
        "l'identifiant (GET /v1/expediteurs).",
    ),
    Symptome(
        "TARIF_ABSENT",
        "Aucun tarif en vigueur pour ce réseau.",
        "Écrivez au support : le tarif se règle du côté de la plateforme.",
    ),
    Symptome(
        "PLAFOND_COMPTE",
        "Plafond horaire ou journalier de messages du compte atteint.",
        "Attendez l'heure ou le jour suivant (en-têtes Quota-Compte-*-Restant).",
    ),
    Symptome(
        "SOLDE_INSUFFISANT",
        "Disponible insuffisant pour ce message.",
        "Rechargez le compte ; le solde se lit par GET /v1/solde.",
    ),
    Symptome(
        None,
        "Numéro qui finit par 9 en bac à sable : l'issue simulée est le sans accusé, "
        "constaté après vingt secondes et annoncé par aucun webhook.",
        "Lisez le statut ; prenez un numéro qui finit par 0 à 6 pour un message livré.",
        constat="Le message reste SOUMIS, puis passe SANS_ACCUSE, sans webhook.",
    ),
    Symptome(
        None,
        "Clé de production sur un compte encore au palier "
        f"« {Client.Palier.DECOUVERTE.label} » : son dossier d'ouverture n'est pas "
        "encore approuvé, et le numéro n'est pas un numéro de test vérifié. Le message "
        "n'a rien coûté.",
        "Faites approuver le dossier d'ouverture par EL-IMMEKA ; d'ici là, envoyez vers "
        f"un numéro de test vérifié ({ECRAN_NUMEROS_TEST}) ou essayez avec une clé "
        "d'essai.",
        constat=f"202, puis le message passe REJETE, motif_echec {MOTIF_BAC_A_SABLE}.",
    ),
)


def ligne_de_depannage(symptome: Symptome) -> tuple[str, str]:
    """Le constat d'une ligne : code HTTP et code d'erreur, tirés d'ERREURS ou
    de REFUS, ou le constat écrit pour une ligne sans code."""
    if symptome.code in ERREURS:
        return str(ERREURS[symptome.code][0]), symptome.code
    if symptome.code in REFUS:
        return "202 ou 422", f"messages[].erreur.code = {symptome.code}"
    return "", symptome.constat


# Webhooks

EVENEMENTS = dict(PointReception.Evenement.choices)


def _duree(ms: int) -> str:
    return f"{ms // 3_600_000} h" if ms >= 3_600_000 else f"{ms // 60_000} min"


RELANCES = [_duree(ms) for ms in PALIERS_MS]
# Rang de la relance à laquelle une livraison qui échoue seule atteint le seuil
# de désactivation (la première tentative compte pour un échec).
RELANCE_DU_SEUIL = RELANCES[ECHECS_AVANT_DESACTIVATION - 2]

WEBHOOKS = (
    "Déclarez un point de réception dans l'espace du compte, rubrique Webhooks : une "
    "adresse https publique, sur le port 443 (celui d'une adresse sans port) ou 8443, "
    "et les événements voulus. Le secret de signature (whsec_...) "
    "n'est montré qu'une fois. Chaque événement arrive en POST JSON : id (stable : "
    f"dédoublonnez sur lui), type, cree_le, donnees. Répondez 2xx en moins de {DELAI_S} "
    "secondes ; toute autre réponse, une redirection ou un silence est un échec, "
    f"réessayé après {', '.join(RELANCES[:-1])} et {RELANCES[-1]}, puis abandonné. "
    "Chaque échec compte pour le point, toutes livraisons confondues, et une réussite "
    f"remet ce compte à zéro : au {ECHECS_AVANT_DESACTIVATION}e échec de suite, le point "
    "est désactivé, ses livraisons en attente sont abandonnées, et celui qui l'a créé "
    "(à défaut, les administrateurs du compte) est prévenu par courriel. Une livraison "
    f"qui échoue seule atteint ce seuil à sa relance de {RELANCE_DU_SEUIL} : un point "
    "réparé se réactive dans l'écran Webhooks. Les livraisons d'essai (environnement "
    "TEST) ne comptent pas : ni leurs échecs ni leurs réussites ne touchent ce compte. "
    'L\'en-tête Signature porte t=<horodatage>,v1=<HMAC-SHA256 hexadécimal de "<t>.<corps>">, '
    "avec votre secret. Calculez-le sur les octets du corps tels que reçus, avant toute "
    "lecture du JSON : un cadre qui relit puis réécrit le JSON (express.json(), "
    "request.data de Django REST, $request->json()) change les octets et fausse la "
    f"signature. Refusez une signature fausse ou un horodatage de plus de "
    f"{TOLERANCE_S // 60} minutes. Un vecteur de test est publié avec les exemples. Le "
    "journal des livraisons est dans le même écran. "
    "Un message resté sans accusé (SANS_ACCUSE) n'est annoncé par aucun événement : "
    "son statut se lit par GET /v1/messages/{id}."
)

VERIFICATION_SIGNATURE = {
    "Python": """import hashlib, hmac, time

# corps : les octets reçus, avant toute lecture du JSON
# (Django : request.body ; Flask : request.get_data()).
def signature_valide(secret: str, corps: bytes, entete: str) -> bool:
    champs = dict(m.strip().split("=", 1) for m in entete.split(",") if "=" in m)
    try:
        t = int(champs.get("t", ""))
    except ValueError:
        return False
    if abs(time.time() - t) > 300:
        return False
    attendue = hmac.new(secret.encode(), f"{t}.".encode() + corps, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendue.encode(), champs.get("v1", "").encode())""",
    "PHP": """<?php
// $corps : les octets reçus, avant toute lecture du JSON
// (file_get_contents('php://input')).
function signature_valide(string $secret, string $corps, string $entete): bool {
    $champs = [];
    foreach (explode(',', $entete) as $morceau) {
        $paire = explode('=', trim($morceau), 2);
        if (count($paire) === 2) { $champs[$paire[0]] = $paire[1]; }
    }
    if (!ctype_digit($champs['t'] ?? '')) { return false; }
    $t = (int) $champs['t'];
    if (abs(time() - $t) > 300) { return false; }
    $attendue = hash_hmac('sha256', $t . '.' . $corps, $secret);
    return hash_equals($attendue, $champs['v1'] ?? '');
}""",
    "JavaScript": """import crypto from "node:crypto";

// corps : les octets reçus, un Buffer, avant toute lecture du JSON
// (Express : express.raw({ type: "application/json" }), puis req.body).
function signatureValide(secret, corps, entete) {
  const champs = {};
  for (const morceau of entete.split(",")) {
    const i = morceau.indexOf("=");
    if (i > 0) champs[morceau.slice(0, i).trim()] = morceau.slice(i + 1);
  }
  if (!/^[0-9]+$/.test(champs.t || "")) return false;
  const t = Number(champs.t);
  if (Math.abs(Date.now() / 1000 - t) > 300) return false;
  const attendue = Buffer.from(
    crypto.createHmac("sha256", secret).update(`${t}.`).update(corps).digest("hex")
  );
  const recue = Buffer.from(String(champs.v1 || ""));
  return recue.length === attendue.length && crypto.timingSafeEqual(attendue, recue);
}""",
    "cURL": (
        "# Contrôle en ligne de commande : corps.json contient les octets reçus, à\n"
        "# l'identique (fin de ligne comprise) ; $T est la valeur t de l'en-tête.\n"
        '{ printf \'%s.\' "$T"; cat corps.json; } | openssl dgst -sha256 -hmac "$SECRET"'
    ),
}

# Vecteur de test : avec ce secret, cet horodatage et ce corps, au caractère
# près, votre code doit trouver cette signature. Hors de la fenêtre de cinq
# minutes : comparez l'empreinte, sans le contrôle de l'horodatage.
_VECTEUR_SECRET = "whsec_vecteur_de_test_ne_sert_nulle_part"
_VECTEUR_T = 1764547200
_VECTEUR_CORPS = (
    '{"id":"webhook:vecteur","type":"client.message.livre",'
    '"cree_le":"2025-12-01T00:00:00+00:00","donnees":{"etat":"LIVRE","reseau":"ORANGE"}}'
)
VECTEUR_SIGNATURE = {
    "secret": _VECTEUR_SECRET,
    "t": _VECTEUR_T,
    "corps": _VECTEUR_CORPS,
    "entete": signer(_VECTEUR_SECRET, _VECTEUR_CORPS.encode(), _VECTEUR_T),
}


# Schéma OpenAPI


def _schema_valeur(valeur) -> dict:
    if isinstance(valeur, bool):
        return {"type": "boolean"}
    if isinstance(valeur, int):
        return {"type": "integer"}
    if isinstance(valeur, float):
        return {"type": "number"}
    if valeur is None:
        return {}
    if isinstance(valeur, list):
        return {"type": "array", "items": _schema_valeur(valeur[0]) if valeur else {}}
    if isinstance(valeur, dict):
        return {"type": "object", "properties": {c: _schema_valeur(v) for c, v in valeur.items()}}
    return {"type": "string"}


def openapi(base: str = "") -> dict:
    chemins: dict = {}
    for fiche in FICHES:
        operation = {
            "operationId": f"{fiche.methode.lower()}_{fiche.nom.replace('-', '_')}",
            "summary": fiche.resume,
            "description": fiche.description,
            "parameters": [
                {
                    "name": p.nom,
                    "in": p.ou,
                    "required": p.obligatoire or p.ou == "path",
                    "description": p.description,
                    "schema": {"type": p.type},
                }
                for p in fiche.parametres
            ],
            "responses": {
                str(fiche.statut): {
                    "description": "Succès",
                    "content": {
                        "application/json": {
                            "schema": _schema_valeur(fiche.reponse),
                            "example": fiche.reponse,
                        }
                    },
                }
            },
            "x-exemples": exemples(fiche, base),
        }
        if fiche.corps:
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": _schema_valeur(fiche.corps),
                        "example": fiche.corps,
                    }
                },
            }
        for code in (*fiche.erreurs, *ERREURS_COMMUNES):
            statut, description = ERREURS[code]
            entree = operation["responses"].setdefault(
                str(statut),
                {
                    "description": "",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Erreur"}}
                    },
                },
            )
            entree["description"] = (entree["description"] + f" {code} : {description}").strip()
        chemins.setdefault(chemin(fiche), {})[fiche.methode.lower()] = operation
    return {
        "openapi": "3.1.0",
        "info": {
            "title": TITRE,
            "version": VERSION,
            "description": "\n\n".join(
                (*REGLES_INTEGRATEUR, AUTHENTIFICATION, BAC_A_SABLE, QUOTAS, IDEMPOTENCE)
            ),
        },
        "servers": [{"url": base or "/"}],
        "security": [{"cle": []}],
        "paths": chemins,
        "components": {
            "securitySchemes": {"cle": {"type": "http", "scheme": "bearer"}},
            "schemas": {
                "Erreur": {
                    "type": "object",
                    "properties": {
                        "erreur": {
                            "type": "object",
                            "properties": {
                                "code": {"type": "string", "enum": sorted(ERREURS)},
                                "message": {"type": "string"},
                                "requete_id": {"type": "string"},
                            },
                        }
                    },
                },
                "Refus": {"type": "string", "enum": sorted(REFUS)},
                "Etat": {"type": "string", "enum": list(ETATS)},
            },
        },
        "webhooks": {
            nom: {
                "post": {
                    "summary": libelle,
                    "description": WEBHOOKS,
                    "responses": {"200": {"description": "Reçu"}},
                }
            }
            for nom, libelle in EVENEMENTS.items()
        },
    }
