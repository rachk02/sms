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
from apps.comptes.models import CleApi, Client, NumeroTest, Utilisateur
from apps.comptes.services import (
    CODE_VALIDITE,
    MOTIF_BAC_A_SABLE,
    MOTIF_COMPTE_NON_ACTIF,
)
from apps.conformite.fraude import MOTIF_PLAGE_BLOQUEE
from apps.contacts.liste_noire import MOTIF_LISTE_NOIRE
from apps.core import encodage
from apps.core.files import DELAI_RESOUMISSION_MS, PALIERS_MS
from apps.expediteurs.controle import MOTIF_EXPEDITEUR
from apps.expediteurs.models import Expediteur, ExpediteurReseau
from apps.journal.selectors import RECHERCHE_JOURS_MAX
from apps.journal.services import (
    CODES_PAR_JOUR,
    MOTIF_ANNULE,
    MOTIF_REFUS_A_LA_SOUMISSION,
    MOTIF_REFUS_REPETES,
    MOTIF_REFUS_TEMPORAIRE,
    MOTIF_SORT_INCONNU,
    RESOUMISSIONS_MAX,
)
from apps.telecom.numero_court import numero_court

from .auth import VERSION
from .essais import DELAI_ACCUSE, DELAI_SANS_ACCUSE
from .essais import MOTIFS as MOTIFS_ESSAI
from .models import PointReception
from .services import DUREE as DUREE_IDEMPOTENCE
from .webhooks import DELAI_S, ECHECS_AVANT_DESACTIVATION, ENTETE_SIGNATURE, TOLERANCE_S, signer

# Nom public, retenu par l'orchestratrice le 3 décembre 2026 pour les maquettes.
TITRE = "API Sira"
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

# Les en-têtes de quota suivent `auth.route_api` : une 401 n'en porte aucun
# (la clé n'est pas connue), une 429 ne porte que ceux de la clé (le compte
# n'est pas lu), toute autre réponse authentifiée les porte tous.
QUOTAS = (
    "Chaque clé dispose d'une rafale par seconde et d'un débit soutenu par minute ; "
    "le compte, d'un plafond horaire et journalier de messages. Les en-têtes "
    "Quota-Cle-Seconde-Restant, Quota-Cle-Minute-Restant, Quota-Compte-Heure-Restant "
    "et Quota-Compte-Jour-Restant (et leurs pendants -Limite) accompagnent chaque "
    "réponse authentifiée. Une 429 ne porte que ceux de la clé, une 401 aucun. "
    "Au-delà du quota de la clé : 429 QUOTA_CLE_DEPASSE et Retry-After, en secondes."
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
    # Seuls les messages de campagne : `campagnes.diffusion.retenue`.
    "EN_ATTENTE": (
        "Retenu avec sa campagne (pause, ou hors de la fenêtre légale des envois marketing)."
    ),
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

# Une réponse où un refus figure est gardée sous sa clé d'idempotence
# (`views._envoyer`, `services.garder`) : rejouée avec la même clé, elle rend le
# même refus. Le 503 SOLDE_OCCUPE, lui, rend la clé (`services.liberer`).
NOUVELLE_CLE = "Le nouvel envoi prend une nouvelle Idempotency-Key."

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
        "Écrivez au support en joignant requete_id. " + NOUVELLE_CLE,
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
        "Attendez l'heure ou le jour suivant (en-têtes Quota-Compte-*-Restant). " + NOUVELLE_CLE,
    ),
    Symptome(
        "SOLDE_INSUFFISANT",
        "Disponible insuffisant pour ce message.",
        "Rechargez le compte ; le solde se lit par GET /v1/solde. " + NOUVELLE_CLE,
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


# Colonne Réessayer de la page Erreurs. Retry-After n'est posé que par
# `auth.route_api` (429) et `views._envoyer` (503) ; les autres codes ne
# passent pas sans correction, d'où la valeur par défaut. Un test tient ces
# deux listes contre le code.
NE_PAS_REESSAYER = "Non, corrigez d'abord"
REESSAYER = {
    "QUOTA_CLE_DEPASSE": "Oui, après Retry-After",
    "SOLDE_OCCUPE": "Oui, après Retry-After, même Idempotency-Key",
    "PLAFOND_COMPTE": "Oui, à l'heure ou au jour suivant, avec une nouvelle Idempotency-Key",
    "SOLDE_INSUFFISANT": "Oui, après une recharge, avec une nouvelle Idempotency-Key",
    "ENVOI_REFUSE": "Après réouverture du compte, avec une nouvelle Idempotency-Key",
}


def reessayer(code: str) -> str:
    return REESSAYER.get(code, NE_PAS_REESSAYER)


# Webhooks

EVENEMENTS = dict(PointReception.Evenement.choices)


def _duree(ms: int) -> str:
    return f"{ms // 3_600_000} h" if ms >= 3_600_000 else f"{ms // 60_000} min"


RELANCES = [_duree(ms) for ms in PALIERS_MS]
# Rang de la relance à laquelle une livraison qui échoue seule atteint le seuil
# de désactivation (la première tentative compte pour un échec).
RELANCE_DU_SEUIL = RELANCES[ECHECS_AVANT_DESACTIVATION - 2]

# Le texte des webhooks, par sujet : chaque page en reprend la partie qui la
# concerne, et la page unique le tout (`WEBHOOKS`).
WEBHOOKS_DECLARER = (
    "Déclarez un point de réception dans l'espace du compte, rubrique Webhooks : une "
    "adresse https publique, sur le port 443 (celui d'une adresse sans port) ou 8443, "
    "et les événements voulus. Le secret de signature (whsec_...) "
    "n'est montré qu'une fois."
)
WEBHOOKS_RECU = (
    "Chaque événement arrive en POST JSON : id (stable : "
    "dédoublonnez sur lui), type, cree_le, donnees."
)
WEBHOOKS_REPONDRE = (
    f"Répondez 2xx en moins de {DELAI_S} "
    "secondes ; toute autre réponse, une redirection ou un silence est un échec, "
    f"réessayé après {', '.join(RELANCES[:-1])} et {RELANCES[-1]}, puis abandonné. "
    "Chaque échec compte pour le point, toutes livraisons confondues, et une réussite "
    f"remet ce compte à zéro : au {ECHECS_AVANT_DESACTIVATION}e échec de suite, le point "
    "est désactivé, ses livraisons en attente sont abandonnées, et celui qui l'a créé "
    "(à défaut, les administrateurs du compte) est prévenu par courriel. Une livraison "
    f"qui échoue seule atteint ce seuil à sa relance de {RELANCE_DU_SEUIL} : un point "
    "réparé se réactive dans l'écran Webhooks. Les livraisons d'essai (environnement "
    "TEST) ne comptent pas : ni leurs échecs ni leurs réussites ne touchent ce compte."
)
WEBHOOKS_SIGNATURE = (
    'L\'en-tête Signature porte t=<horodatage>,v1=<HMAC-SHA256 hexadécimal de "<t>.<corps>">, '
    "avec votre secret. Calculez-le sur les octets du corps tels que reçus, avant toute "
    "lecture du JSON : un cadre qui relit puis réécrit le JSON (express.json(), "
    "request.data de Django REST, $request->json()) change les octets et fausse la "
    f"signature. Refusez une signature fausse ou un horodatage de plus de "
    f"{TOLERANCE_S // 60} minutes. Un vecteur de test est publié avec les exemples."
)
WEBHOOKS_JOURNAL = (
    "Le journal des livraisons est dans le même écran. "
    "Un message resté sans accusé (SANS_ACCUSE) n'est annoncé par aucun événement : "
    "son statut se lit par GET /v1/messages/{id}."
)
WEBHOOKS = " ".join(
    (WEBHOOKS_DECLARER, WEBHOOKS_RECU, WEBHOOKS_REPONDRE, WEBHOOKS_SIGNATURE, WEBHOOKS_JOURNAL)
)

# Exemples de vérification : chacun accepte toute valeur v1 juste de l'en-tête,
# comme `webhooks.verifier_signature`, et refuse sans lever un t qui n'est pas
# fait de chiffres 0 à 9. L'exemple Shell vient en premier, comme cURL dans les
# exemples des routes. Python et JavaScript sont exécutés par les tests ; PHP
# ne l'est pas, faute d'interpréteur.
VERIFICATION_SIGNATURE = {
    "Shell": """# Contrôle en ligne de commande : corps.json contient les octets reçus, à
# l'identique (fin de ligne comprise) ; $T est la valeur t de l'en-tête ;
# $SECRET est le secret entier, préfixe whsec_ compris.
{ printf '%s.' "$T"; cat corps.json; } | openssl dgst -sha256 -hmac "$SECRET"
# Comparez la partie après « = » à chaque valeur v1 de l'en-tête.""",
    "PHP": """<?php
// $corps : les octets reçus, avant toute lecture du JSON
// (file_get_contents('php://input')).
// $secret : le secret entier, préfixe whsec_ compris.
function signature_valide(string $secret, string $corps, string $entete): bool {
    $t = '';
    $recues = [];
    foreach (explode(',', $entete) as $morceau) {
        $paire = explode('=', trim($morceau), 2);
        if (count($paire) !== 2) { continue; }
        if ($paire[0] === 't') { $t = $paire[1]; }
        if ($paire[0] === 'v1') { $recues[] = $paire[1]; }
    }
    if (!ctype_digit($t) || abs(time() - (int) $t) > 300) { return false; }
    $attendue = hash_hmac('sha256', $t . '.' . $corps, $secret);
    // L'en-tête peut porter plusieurs v1 : une seule juste suffit.
    foreach ($recues as $recue) {
        if (hash_equals($attendue, $recue)) { return true; }
    }
    return false;
}""",
    "Python": """import hashlib, hmac, time

# corps : les octets reçus, avant toute lecture du JSON
# (Django : request.body ; Flask : request.get_data()).
# secret : le secret entier, préfixe whsec_ compris.
def signature_valide(secret: str, corps: bytes, entete: str) -> bool:
    paires = [m.strip().split("=", 1) for m in entete.split(",") if "=" in m]
    t = next((v for k, v in paires if k == "t"), "")
    if not (t.isascii() and t.isdigit()) or abs(time.time() - int(t)) > 300:
        return False
    attendue = hmac.new(secret.encode(), f"{t}.".encode() + corps, hashlib.sha256).hexdigest()
    # L'en-tête peut porter plusieurs v1 : une seule juste suffit.
    recues = [v for k, v in paires if k == "v1"]
    return any(hmac.compare_digest(attendue.encode(), v.encode()) for v in recues)""",
    "JavaScript": """import crypto from "node:crypto";

// corps : les octets reçus, un Buffer, avant toute lecture du JSON
// (Express : express.raw({ type: "application/json" }), puis req.body).
// secret : le secret entier, préfixe whsec_ compris.
function signatureValide(secret, corps, entete) {
  let t = "";
  const recues = [];
  for (const morceau of entete.split(",")) {
    const i = morceau.indexOf("=");
    if (i <= 0) continue;
    const cle = morceau.slice(0, i).trim();
    if (cle === "t") t = morceau.slice(i + 1);
    if (cle === "v1") recues.push(morceau.slice(i + 1));
  }
  if (!/^[0-9]+$/.test(t) || Math.abs(Date.now() / 1000 - Number(t)) > 300) return false;
  const attendue = Buffer.from(
    crypto.createHmac("sha256", secret).update(`${t}.`).update(corps).digest("hex")
  );
  // L'en-tête peut porter plusieurs v1 : une seule juste suffit.
  return recues.some((v) => {
    const recue = Buffer.from(v);
    return recue.length === attendue.length && crypto.timingSafeEqual(attendue, recue);
  });
}""",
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

# Second vecteur, avec des accents : le corps est sérialisé comme à la livraison
# (`webhooks`, ensure_ascii=False et séparateurs sans espace), si bien que ses
# octets sont de l'UTF-8 et non des échappements \uXXXX. Même secret et même
# horodatage que le premier.
_VECTEUR_CORPS_ACCENTS = json.dumps(
    {
        "id": "webhook:vecteur-accents",
        "type": PointReception.Evenement.ENTRANT.value,
        "cree_le": "2025-12-01T00:00:00+00:00",
        "donnees": {"texte": "Prêt à 10 h"},
    },
    ensure_ascii=False,
    separators=(",", ":"),
)
VECTEUR_SIGNATURE_ACCENTS = {
    "secret": _VECTEUR_SECRET,
    "t": _VECTEUR_T,
    "corps": _VECTEUR_CORPS_ACCENTS,
    "entete": signer(_VECTEUR_SECRET, _VECTEUR_CORPS_ACCENTS.encode(), _VECTEUR_T),
}


# Pages de la documentation
#
# Les maquettes validées le 3 décembre 2026 découpent la documentation en
# vingt-sept pages, décrites ici en données (`PAGES`) : le gabarit ne fait que
# les rendre. Une section est une suite de blocs, dans l'ordre de la page : un
# paragraphe (une chaîne), une liste, un tableau, des exemples de code, un
# corps JSON. Dans un texte, `nom` s'écrit en code et [texte](page#ancre)
# renvoie à une autre page ; « {base} » devient l'adresse de l'API au rendu.
# Chaque section nomme ses sources : un chemin pointé vers une constante ou une
# fonction du code, ou un document du dépôt. Les tests résolvent chaque source
# et chaque renvoi, et refusent une route ou un écran cité qui n'existe pas.
# Les nombres viennent des constantes, jamais écrits à la main.


def _minutes(duree) -> int:
    return int(duree.total_seconds() // 60)


def _heures(duree) -> int:
    return int(duree.total_seconds() // 3600)


def _secondes(duree) -> int:
    return int(duree.total_seconds())


# Les nombres que la prose écrit en toutes lettres, comme les maquettes. Un
# nombre absent lève une erreur à l'import : une constante qui change ne
# laisse pas un texte faux.
_LETTRES = {1: "un", 4: "quatre", 5: "cinq", 6: "six", 10: "dix", 20: "vingt", 24: "vingt-quatre"}


def _lettres(nombre: int, feminin: bool = False) -> str:
    return "une" if feminin and nombre == 1 else _LETTRES[nombre]


@dataclass(frozen=True)
class Liste:
    items: tuple[str, ...]


@dataclass(frozen=True)
class Tableau:
    entetes: tuple[str, ...]
    lignes: tuple[tuple[str, ...], ...]
    # Classe de mise en page : « tableau », « tableau parametres »,
    # « tableau erreurs », « tableau motifs », « tableau vecteur ».
    classe: str = "tableau"
    # Une ancre par ligne, pour les tableaux que l'on vise ligne à ligne.
    ancres: tuple[str, ...] = ()


@dataclass(frozen=True)
class TableauMarkdown:
    """Un tableau d'un document de `docs/`, repris tel quel au rendu."""

    fichier: str
    rang: int = 0
    # Seules les lignes datées : une ligne « à venir » annonce l'avenir.
    datees: bool = False


@dataclass(frozen=True)
class Exemples:
    """Des onglets de code : ceux d'une fiche de route, ou une source nommée
    (`pagination`, `verification`, `openapi`), complétés de l'adresse au
    rendu."""

    fiche: Fiche | None = None
    source: str = ""
    titre: str = "Requête"


@dataclass(frozen=True)
class Json:
    valeur: dict
    titre: str


@dataclass(frozen=True)
class Note:
    """Une mention en petit, sous le texte : d'où il vient."""

    texte: str


@dataclass(frozen=True)
class Routes:
    """Le tableau des routes, tiré des fiches."""


@dataclass(frozen=True)
class Definitions:
    """Le glossaire, tiré de `GLOSSAIRE`."""


@dataclass(frozen=True)
class Section:
    ancre: str
    titre: str
    blocs: tuple
    sources: tuple[str, ...]
    # Ce qui se montre à côté du texte, sur grand écran : les exemples d'une
    # étape du premier envoi.
    marge: tuple = ()


@dataclass(frozen=True)
class Page:
    adresse: str
    rubrique: str
    titre: str
    chapeau: str
    sections: tuple[Section, ...]
    # « concept » : sommaire à droite ; « reference » : toute la largeur,
    # sommaire replié en tête ; « parcours » : une étape par bloc, exemples à
    # côté.
    disposition: str = "concept"
    # Une page de route : sa fiche, dont viennent l'appel, les exemples, la
    # réponse et les erreurs, montrés en tête.
    fiche: Fiche | None = None
    marge: tuple = ()


DEMARRER, CONCEPTS, ROUTES, RECEVOIR, REFERENCE = (
    "Démarrer",
    "Concepts",
    "Référence des routes",
    "Webhooks",
    "Référence",
)

PLAN = (
    (DEMARRER, ("index", "a-lire", "premier-envoi", "controle-production")),
    (
        CONCEPTS,
        (
            "authentification",
            "securite-cles",
            "bac-a-sable",
            "production",
            "quotas",
            "idempotence",
            "erreurs",
            "etats",
            "encodage",
            "pagination",
        ),
    ),
    (ROUTES, ("messages-envoyer", "messages-lire", "message-statut", "solde", "expediteurs")),
    (RECEVOIR, ("webhooks", "evenements", "signature")),
    (REFERENCE, ("depannage", "version", "modifications", "openapi", "assistance")),
)

_DEPANNAGE = {symptome.code: symptome for symptome in DEPANNAGE if symptome.code}


def _cause(code: str) -> str:
    return _DEPANNAGE[code].cause


def _remede(code: str) -> str:
    return _DEPANNAGE[code].remede


def _codes(codes) -> str:
    """Des codes d'erreur, chacun lié à sa ligne de la page Erreurs."""
    return ", ".join(f"[`{code}`](erreurs#{code})" for code in codes)


# Exemple d'erreur : le message de `auth.route_api` pour une clé refusée.
ERREUR_EXEMPLE = {
    "erreur": {
        "code": "CLE_INVALIDE",
        "message": "Clé d'API absente, inconnue ou révoquée.",
        "requete_id": "6f1c2b9e0d4a4c8f9b3e7a5d2c1f0e98",
    }
}

# Liste de contrôle avant la production : chaque point renvoie à sa page.
CONTROLE_PRODUCTION = (
    (
        "cle",
        "La clé",
        (
            f"Une clé `{CleApi.Environnement.LIVE.label}` (`sk_live_...`) remplace la clé "
            "d'essai : mêmes routes, mêmes réponses. "
            "[Authentification et clés](authentification)",
            "La clé vit sur votre serveur et ne passe que par un canal sûr. "
            "[Sécurité des clés](securite-cles)",
        ),
    ),
    (
        "compte",
        "Le compte",
        (
            "Le dossier d'ouverture est approuvé, ou le message vise un numéro de test "
            "vérifié. [Passer en production](production)",
            "Le disponible couvre le coût de chaque message, réservé dès l'acceptation : il "
            "se lit par `GET /v1/solde`. [GET /v1/solde](solde)",
            "Un champ `expediteur`, s'il est donné, nomme un identifiant approuvé sur le "
            "réseau du numéro. [GET /v1/expediteurs](expediteurs)",
        ),
    ),
    (
        "envoi",
        "L'envoi",
        (
            "Un 202 ne veut pas dire que tout est parti : lisez `rejetes` et chaque "
            "`messages[].erreur`. [POST /v1/messages](messages-envoyer#reponse)",
            "Chaque envoi porte sa `Idempotency-Key` ; après une coupure réseau, il se rejoue "
            "avec la même. [Idempotence](idempotence)",
            "Un 429 attend le nombre de secondes de `Retry-After` ; un 503 `SOLDE_OCCUPE` "
            "aussi, avec la même clé. [Quotas](quotas)",
            "Un état ou un code d'erreur inconnu passe par une branche par défaut. "
            "[À lire avant d'écrire une ligne](a-lire)",
            f"Un `motif_echec` inconnu aussi ; un numéro en `{MOTIF_LISTE_NOIRE}` ne reçoit "
            "plus vos envois. [Motifs d'échec](etats#motifs)",
        ),
    ),
    (
        "webhooks",
        "Les webhooks",
        (
            "La signature se vérifie sur le corps brut, horodatage de "
            f"{TOLERANCE_S // 60} minutes au plus. [Vérifier la signature](signature)",
            "Chaque événement se dédoublonne sur son `id`. "
            "[Recevoir des webhooks](webhooks#requete)",
            f"Le point répond 2xx en moins de {DELAI_S} secondes. "
            "[Répondre et relances](webhooks#repondre)",
            "Un message `SANS_ACCUSE` se lit par son statut : aucun événement ne l'annonce. "
            "[GET /v1/messages/{id}](message-statut)",
        ),
    ),
)

# Bac à sable : l'issue simulée selon le dernier chiffre du numéro.
ISSUES_BAC_A_SABLE = (
    ("0 à 6", "LIVRE", DELAI_ACCUSE, PointReception.Evenement.LIVRE.value),
    ("7", "NON_LIVRE", DELAI_ACCUSE, PointReception.Evenement.ECHEC.value),
    ("8", "EXPIRE", DELAI_ACCUSE, PointReception.Evenement.ECHEC.value),
    ("9", "SANS_ACCUSE", DELAI_SANS_ACCUSE, None),
)

# Quotas : les quatre paires d'en-têtes.
EN_TETES_QUOTA = (
    ("Quota-Cle-Seconde-Limite", "Quota-Cle-Seconde-Restant", "La clé", "Rafale par seconde"),
    ("Quota-Cle-Minute-Limite", "Quota-Cle-Minute-Restant", "La clé", "Débit soutenu par minute"),
    ("Quota-Compte-Heure-Limite", "Quota-Compte-Heure-Restant", "Le compte", "Messages par heure"),
    ("Quota-Compte-Jour-Limite", "Quota-Compte-Jour-Restant", "Le compte", "Messages par jour"),
)


@dataclass(frozen=True)
class Motif:
    code: str
    etat: str
    sens: str
    conduite: str


# Motifs d'échec : les codes que le code écrit au début de `motif_echec`. Un
# test les tient contre les constantes. Après un refus du réseau, la réponse
# de l'opérateur suit le code.
MOTIFS_ECHEC = (
    Motif(
        MOTIF_LISTE_NOIRE,
        "REJETE",
        "Le numéro est sur la liste noire du compte ou de la plateforme : la personne s'est "
        "désinscrite, ou le numéro a été bloqué. Le message n'est pas parti.",
        "N'écrivez plus à ce numéro.",
    ),
    Motif(
        MOTIF_COMPTE_NON_ACTIF,
        "REJETE",
        "Le compte est suspendu ou clos : le message ne part pas.",
        "Écrivez au support.",
    ),
    Motif(
        MOTIF_PLAGE_BLOQUEE,
        "REJETE",
        "Le numéro appartient à une plage sous alerte de fraude critique, non traitée : le "
        "message ne part pas.",
        "Écrivez au support.",
    ),
    Motif(
        MOTIF_EXPEDITEUR,
        "REJETE",
        "L'expéditeur n'était pas approuvé pour ce réseau au moment de l'envoi. Le message "
        "n'est pas parti.",
        "Vérifiez l'identifiant par `GET /v1/expediteurs`, ou envoyez sans `expediteur`.",
    ),
    Motif(
        MOTIF_BAC_A_SABLE,
        "REJETE",
        "Compte en bac à sable : seuls vos numéros de test vérifiés reçoivent les envois. Le "
        "message n'est pas parti.",
        "[Passer en production](production)",
    ),
    Motif(
        MOTIF_REFUS_A_LA_SOUMISSION,
        "REJETE",
        "Le réseau a refusé le message à sa soumission. Il n'a rien coûté.",
        "Lisez la réponse de l'opérateur qui suit le code.",
    ),
    Motif(
        MOTIF_REFUS_TEMPORAIRE,
        "EN_FILE",
        "Le réseau a refusé le message pour un temps : la plateforme le soumet de nouveau "
        f"{_lettres(DELAI_RESOUMISSION_MS // 60_000, feminin=True)} minute plus tard, "
        f"{_lettres(RESOUMISSIONS_MAX)} fois au plus.",
        "Rien : attendez l'état final.",
    ),
    Motif(
        MOTIF_REFUS_REPETES,
        "REJETE",
        f"Après {_lettres(RESOUMISSIONS_MAX)} nouvelles soumissions refusées pour un temps, la "
        "plateforme "
        "renonce. Le message n'a rien coûté.",
        "Renvoyez plus tard, avec une nouvelle Idempotency-Key.",
    ),
    Motif(
        MOTIF_SORT_INCONNU,
        "EN_FILE",
        "La soumission a été interrompue et la passerelle n'a pas pu dire si le message était "
        "parti. Il n'est pas renvoyé, pour ne pas risquer un doublon : l'exploitation le vérifie.",
        "Ne le renvoyez pas.",
    ),
    Motif(
        MOTIF_ANNULE,
        "ANNULE",
        "Annulé avec sa campagne avant de partir.",
        "Rien.",
    ),
)

# Encodage : les textes d'exemple ; leur analyse vient de `encodage.analyser`.
EXEMPLES_ENCODAGE = (
    "Votre code de connexion est 482913.",
    "Votre colis est prêt au retrait.",
    "Total : 2 500 FCFA, soit 3,81 €.",
)


def exemples_d_encodage() -> list[tuple[str, encodage.Analyse]]:
    return [(texte, encodage.analyser(texte)) for texte in EXEMPLES_ENCODAGE]


EXTENSION_GSM = "".join(sorted(encodage.EXTENSION_GSM - {"\f"}))

# Champs des réponses des quatre lectures (`views._ligne_du_journal`,
# `views.message`, `views.solde`, `views.expediteurs`). Un test vérifie que
# chaque champ de la réponse d'exemple a sa ligne.
_CHAMPS_LIGNE = (
    (("id",), "Identifiant du message."),
    (("etat",), "Son état ; voir [États d'un message](etats)."),
    (("numero", "reseau"), "Le numéro au format international et son réseau."),
    (("expediteur",), "L'expéditeur retenu."),
    (("cout",), "Coût du message, en FCFA entiers."),
    (("motif_echec",), "Le motif d'un échec, null sinon."),
    (("campagne_id",), "La campagne du message, null pour un envoi hors campagne."),
    (("recu_le",), "Instant de réception, ISO 8601."),
)


def _prefixer(prefixe: str, champs):
    return tuple((tuple(prefixe + nom for nom in noms), texte) for noms, texte in champs)


CHAMPS_REPONSE = {
    ("GET", "api-messages"): (
        *_prefixer("messages[].", _CHAMPS_LIGNE),
        (
            ("suivant",),
            "Le curseur de la page suivante, à repasser tel quel dans `apres` ; null en fin de "
            "parcours.",
        ),
        (("a_suivre",), "`true` tant qu'une page suit."),
    ),
    ("GET", "api-message"): (
        *_CHAMPS_LIGNE,
        (("segments",), "Nombre de segments du message."),
        (("encodage",), "L'encodage retenu : `GSM7` ou `UCS2`."),
        (("soumis_le",), "Instant de remise à l'opérateur, null avant."),
        (("accuse_le",), "Instant de l'accusé de l'opérateur, null avant."),
        (
            ("diagnostic",),
            "Pourquoi le message en est là, en une ou deux phrases ; null sans diagnostic.",
        ),
        (("historique[]",), "Chaque état franchi, avec `etat` et `horodatage`."),
    ),
    ("GET", "api-solde"): (
        (
            ("acquis",),
            "Le solde acquis du compte, en FCFA entiers : la somme de ses écritures de crédit.",
        ),
        (("reserve",), "La part réservée par les envois en cours, en FCFA entiers."),
        (("disponible",), "L'acquis moins le réservé : ce que couvre un nouvel envoi."),
        (("devise",), "`XOF`, le franc CFA."),
    ),
    ("GET", "api-expediteurs"): (
        (("expediteurs[].libelle",), "L'identifiant, tel qu'il s'affiche au destinataire."),
        (
            ("expediteurs[].etat",),
            " ; ".join(f"`{etat}`" for etat in Expediteur.Etat.values) + ".",
        ),
        (("expediteurs[].par_defaut",), "Vrai pour l'identifiant par défaut du compte."),
        (
            ("expediteurs[].reseaux",),
            "Par réseau (`ORANGE`, `MOOV`, `TELECEL`) : `etat` et `expire_le`, ou null s'il n'y "
            "a jamais été soumis.",
        ),
        (
            ("expediteurs[].reseaux.*.etat",),
            " ; ".join(f"`{etat}`" for etat in ExpediteurReseau.Etat.values) + ".",
        ),
    ),
}

# Corps et réponse de POST /v1/messages (`views._envoyer`,
# `campagnes.services.accepter_unitaires`, `views._sort`).
CHAMPS_CORPS_ENVOI = (
    (
        "messages",
        "liste d'objets",
        "non",
        f"Un lot, {LOT_MAXIMUM} messages au plus. Sans lui, le corps est un message seul.",
    ),
    ("numero", "chaîne", "oui", "Huit chiffres, ou +226 suivi des huit chiffres."),
    ("texte", "chaîne", "oui", f"Le message, {SEGMENTS_MAXIMUM} segments au plus."),
    (
        "expediteur",
        "chaîne",
        "non",
        "Un identifiant approuvé sur le réseau du numéro. Sans lui, le numéro court de la "
        "plateforme.",
    ),
)

CHAMPS_REPONSE_ENVOI = (
    (("acceptes", "rejetes"), "Nombre de messages acceptés et refusés."),
    (("messages[].rang",), "Rang de la demande dans le lot, à partir de 0."),
    (("messages[].id",), "Identifiant du message, à garder pour lire son état."),
    (("messages[].etat",), "`RECU` à l'acceptation."),
    (("messages[].numero", "reseau"), "Le numéro au format international et son réseau."),
    (("messages[].expediteur",), "L'expéditeur retenu."),
    (("messages[].segments", "cout"), "Segments du message et coût réservé, en FCFA entiers."),
    (("messages[].recu_le",), "Instant de réception, ISO 8601."),
    (
        ("messages[].erreur",),
        "Pour une demande refusée : `code` et `message`, à la place des champs ci-dessus.",
    ),
)

# En-têtes de réponse : `auth.reponse`, `auth.route_api`, `quotas`,
# `views._envoyer`, `core.journalisation.ENTETE_REQUETE`.
EN_TETES_REPONSE = (
    ("Api-Version", "Chaque réponse", f"`{VERSION}`, la version qui a répondu"),
    (
        "X-Request-ID",
        "Chaque réponse",
        "Identifiant de la requête, le même que requete_id dans une erreur. Joignez-le à toute "
        "demande au support.",
    ),
    ("Cache-Control", "Chaque réponse", "`no-store`"),
    (
        "Quota-Cle-Seconde-Limite` et `-Restant",
        "Chaque réponse authentifiée, 429 comprise",
        "Rafale par seconde de la clé",
    ),
    (
        "Quota-Cle-Minute-Limite` et `-Restant",
        "Chaque réponse authentifiée, 429 comprise",
        "Débit soutenu par minute de la clé",
    ),
    (
        "Quota-Compte-Heure-Limite` et `-Restant",
        "Chaque réponse authentifiée, sauf une 429",
        "Plafond horaire de messages du compte",
    ),
    (
        "Quota-Compte-Jour-Limite` et `-Restant",
        "Chaque réponse authentifiée, sauf une 429",
        "Plafond journalier de messages du compte",
    ),
    ("Retry-After", "429 et 503", "Secondes à attendre avant de réessayer"),
    ("Idempotent-Rejoue", "Rejeu d'un envoi avec la même Idempotency-Key", "`true`"),
    ("WWW-Authenticate", "401", "`Bearer`"),
    ("Allow", "405", "Méthodes acceptées par la route"),
)

# Données des événements : `journal.services._annoncer_sort`,
# `journal.services._annoncer_entrant`, `credits.services._surveiller_seuil`.
# Un test les tient contre les clés que ces fonctions publient.
CHAMPS_SORT = (
    (("message_id",), "Identifiant du message, celui rendu à l'envoi."),
    (
        ("etat",),
        "LIVRE pour client.message.livre ; NON_LIVRE, EXPIRE ou REJETE pour client.message.echec.",
    ),
    (("numero", "reseau"), "Le destinataire et son réseau."),
    (
        ("motif_echec",),
        "Le motif donné par le réseau ou la plateforme, null pour un message livré.",
    ),
    (("horodatage",), "Instant du changement d'état."),
    (("recu_le",), "Instant de réception du message."),
    (("environnement",), "LIVE en production, TEST en bac à sable."),
)
CHAMPS_ENTRANT = (
    (("entrant_id",), "Identifiant du SMS reçu."),
    (("numero",), "Le numéro qui a écrit."),
    (("texte",), "Le texte reçu."),
    (("mot_cle",), "Le mot-clé reconnu par la plateforme, null s'il n'y en a pas."),
    (("recu_le",), "Instant de réception."),
)
CHAMPS_SOLDE_BAS = (
    (("disponible",), "Le disponible du compte, en FCFA entiers."),
    (("seuil",), "Le seuil d'alerte réglé par le compte, en FCFA entiers."),
)


def _tableau_de_champs(champs, entete: str = "Champ") -> Tableau:
    return Tableau(
        (entete, "Description"),
        tuple((", ".join(f"`{nom}`" for nom in noms), texte) for noms, texte in champs),
    )


def boucle_de_pagination(
    base: str, debut: str = "2026-11-01", fin: str = "2026-11-08", limite: int = 200
) -> dict[str, str]:
    """Lire toutes les pages de GET /v1/messages : `suivant` se repasse tel
    quel dans `apres` tant que `a_suivre` vaut true. Les exemples Python et
    JavaScript sont exécutés par les tests sur les réponses de la vraie route ;
    PHP ne l'est pas, faute d'interpréteur sur le poste."""
    requete = f"debut={debut}&fin={fin}&limite={limite}"
    return {
        "cURL": (
            "# Première page, puis la suivante : la valeur de « suivant » se repasse telle\n"
            "# quelle dans apres, tant que « a_suivre » vaut true.\n"
            f'curl "{base}/v1/messages?{requete}" \\\n'
            f"  -H 'Authorization: Bearer {CLE_EXEMPLE}'\n"
            f'curl "{base}/v1/messages?{requete}&apres=$SUIVANT" \\\n'
            f"  -H 'Authorization: Bearer {CLE_EXEMPLE}'"
        ),
        "PHP": (
            "<?php\n"
            f"$parametres = ['debut' => '{debut}', 'fin' => '{fin}', 'limite' => {limite}];\n"
            "do {\n"
            f"    $ch = curl_init('{base}/v1/messages?' . http_build_query($parametres));\n"
            "    curl_setopt_array($ch, [\n"
            "        CURLOPT_RETURNTRANSFER => true,\n"
            f"        CURLOPT_HTTPHEADER => ['Authorization: Bearer {CLE_EXEMPLE}'],\n"
            "    ]);\n"
            "    $page = json_decode(curl_exec($ch), true);\n"
            "    if (curl_getinfo($ch, CURLINFO_HTTP_CODE) !== 200) {\n"
            "        throw new RuntimeException($page['erreur']['code']);\n"
            "    }\n"
            "    foreach ($page['messages'] as $message) {\n"
            "        echo $message['id'], ' ', $message['etat'], PHP_EOL;\n"
            "    }\n"
            "    $parametres['apres'] = $page['suivant'];\n"
            "} while ($page['a_suivre']);"
        ),
        "Python": (
            "import requests\n"
            "\n"
            f'parametres = {{"debut": "{debut}", "fin": "{fin}", "limite": {limite}}}\n'
            "while True:\n"
            "    reponse = requests.get(\n"
            f'        "{base}/v1/messages",\n'
            "        params=parametres,\n"
            f'        headers={{"Authorization": "Bearer {CLE_EXEMPLE}"}},\n'
            "        timeout=30,\n"
            "    )\n"
            "    reponse.raise_for_status()\n"
            "    page = reponse.json()\n"
            '    for message in page["messages"]:\n'
            '        print(message["id"], message["etat"])\n'
            '    if not page["a_suivre"]:\n'
            "        break\n"
            '    parametres["apres"] = page["suivant"]'
        ),
        "JavaScript": (
            "const parametres = new URLSearchParams({ "
            f'debut: "{debut}", fin: "{fin}", limite: "{limite}" }});\n'
            "let page;\n"
            "do {\n"
            f"  const reponse = await fetch(`{base}/v1/messages?${{parametres}}`, {{\n"
            f'    headers: {{ "Authorization": "Bearer {CLE_EXEMPLE}" }},\n'
            "  });\n"
            "  page = await reponse.json();\n"
            "  if (!reponse.ok) throw new Error(page.erreur.code);\n"
            "  for (const message of page.messages) console.log(message.id, message.etat);\n"
            '  parametres.set("apres", page.suivant);\n'
            "} while (page.a_suivre);"
        ),
    }


@dataclass(frozen=True)
class Terme:
    ancre: str
    terme: str
    definition: str


ETATS_FINALS = tuple(etat for etat, texte in ETATS.items() if "(final)" in texte)

GLOSSAIRE = (
    Terme(
        "cle-api",
        "Clé d'API",
        "Ce qui authentifie chaque appel, dans l'en-tête Authorization: Bearer. Une clé sk_live_ "
        "vise de vrais destinataires, une clé sk_test_ ouvre le bac à sable. Un administrateur "
        "la crée dans l'espace du compte ; elle n'est montrée qu'une fois.",
    ),
    Terme(
        "bac-a-sable",
        "Bac à sable",
        "L'environnement d'une clé sk_test_ : mêmes routes, mêmes contrôles, réponses de même "
        "forme qu'en production, mais aucun message ne part et aucun crédit n'est consommé.",
    ),
    Terme(
        "idempotence",
        "Idempotency-Key",
        "En-tête d'un POST /v1/messages. Rejoué avec la même clé et le même corps dans les "
        f"{_lettres(_heures(DUREE_IDEMPOTENCE))} heures, l'envoi rend la même réponse sans partir "
        "une "
        "seconde fois. La clé vaut pour un compte et un environnement : une clé d'essai ne "
        "rejoue jamais une réponse de production. Une requête qui porte la même clé qu'une "
        "requête en cours attend la fin de celle-ci, puis rejoue sa réponse.",
    ),
    Terme(
        "segment",
        "Segment",
        "Ce qui se compte et se paie dans un SMS : "
        f"{encodage.GSM_SIMPLE} caractères de l'alphabet GSM pour un message simple, "
        f"{encodage.GSM_SEGMENT} par segment pour un message long ; {encodage.UCS2_SIMPLE} et "
        f"{encodage.UCS2_SEGMENT} dès qu'un caractère sort de cet alphabet (UCS-2). Un message "
        f"compte {SEGMENTS_MAXIMUM} segments au plus.",
    ),
    Terme(
        "expediteur",
        "Expéditeur",
        "Le nom affiché au destinataire, approuvé réseau par réseau. Sans champ expediteur, le "
        "message part du numéro court de la plateforme.",
    ),
    Terme(
        "etat-final",
        "État final",
        "Un état qui ne change plus : " + ", ".join(ETATS_FINALS) + ".",
    ),
    Terme(
        "point-de-reception",
        "Point de réception",
        "L'adresse https publique de votre serveur qui reçoit les webhooks, déclarée dans "
        "l'espace du compte.",
    ),
    Terme(
        "campagne",
        "Campagne",
        "Un envoi préparé dans l'espace du compte, pas par l'API. Ses messages figurent au "
        "journal de l'API, avec leur campagne_id, et se filtrent par le paramètre campagne ; ils "
        "ne produisent aucun webhook.",
    ),
    Terme(
        "curseur",
        "Curseur",
        "La valeur suivant rendue par GET /v1/messages, à repasser dans apres pour lire la page "
        "suivante.",
    ),
    Terme(
        "requete-id",
        "requete_id",
        "L'identifiant de la requête porté par chaque erreur. Joignez-le à toute demande au "
        "support.",
    ),
)

TITRES_REGLES = (
    "Ignorez les champs inconnus",
    "Prévoyez une branche par défaut",
    "Ne dépendez d'aucun ordre",
)

# Webhooks : `api.webhooks.signer` signe avec le secret entier, préfixe
# compris ; `api.webhooks.reactiver_point` ne renvoie pas les livraisons
# abandonnées entretemps ; aucune vue de renvoi, aucune route des messages
# entrants.
SECRET_TEL_QUEL = (
    "Employez le secret tel qu'affiché, préfixe `whsec_` compris : c'est lui, entier, qui "
    "sert de clé HMAC."
)
RATTRAPAGE = (
    "Une livraison abandonnée ne repart pas, et un point réactivé ne reçoit pas les "
    "livraisons abandonnées entretemps. Aucun renvoi ne se commande depuis l'espace du compte.",
    "Pour vous remettre à niveau, relisez l'état de vos messages par `GET /v1/messages` sur la "
    f"plage concernée, {RECHERCHE_JOURS_MAX} jours au plus par recherche, et votre solde par "
    "`GET /v1/solde`, puis réactivez le point. Un message entrant n'a pas de route de "
    "lecture : celui dont la livraison est abandonnée ne se relit pas par l'API.",
)

_ETAPES = {etape.titre[0]: etape for etape in PARCOURS}
_FICHES = {(fiche.methode, fiche.nom): fiche for fiche in FICHES}
ENVOI = _FICHES[("POST", "api-messages")]
_LIRE = _FICHES[("GET", "api-messages")]
_STATUT = _FICHES[("GET", "api-message")]
_SOLDE = _FICHES[("GET", "api-solde")]
_EXPEDITEURS = _FICHES[("GET", "api-expediteurs")]

_OU = {"query": "requête", "path": "chemin", "header": "en-tête"}
_TYPE = {"string": "chaîne", "integer": "entier"}


def _parametres(fiche: Fiche) -> Tableau:
    return Tableau(
        ("Nom", "Où", "Type", "Requis", "Description"),
        tuple(
            (
                f"`{p.nom}`",
                _OU.get(p.ou, p.ou),
                _TYPE.get(p.type, p.type),
                "oui" if p.obligatoire else "non",
                p.description,
            )
            for p in fiche.parametres
        ),
        classe="tableau parametres",
    )


def _erreurs_de_route(fiche: Fiche) -> str:
    propres = f"Erreurs de la route : {_codes(fiche.erreurs)}. " if fiche.erreurs else ""
    return propres + f"Erreurs de toute route : {_codes(ERREURS_COMMUNES)}."


def _page_de_route(adresse, fiche, chapeau, reponse, *, corps=(), refus="", apres=(), marge=()):
    """Une page de route : l'appel et sa description en tête, les exemples et
    la réponse à côté, puis les paramètres, la réponse et les erreurs."""
    sections = []
    if fiche.parametres:
        sections.append(
            Section(
                "parametres",
                "Paramètres",
                (_parametres(fiche),),
                ("apps.api.documentation.FICHES", "apps.api.urls"),
            )
        )
    sections.extend(corps)
    sections.append(reponse)
    sections.append(
        Section(
            "erreurs",
            "Erreurs",
            (_erreurs_de_route(fiche),) + ((refus,) if refus else ()),
            ("apps.api.documentation.ERREURS", "apps.api.documentation.ERREURS_COMMUNES"),
        )
    )
    sections.extend(apres)
    return Page(
        adresse,
        ROUTES,
        fiche.resume,
        chapeau,
        tuple(sections),
        disposition="reference",
        fiche=fiche,
        marge=(Exemples(fiche), Json(fiche.reponse, f"Réponse {fiche.statut}"), *marge),
    )


def _reponse_de_lecture(fiche: Fiche, sources) -> Section:
    return Section(
        "reponse",
        f"Réponse {fiche.statut}",
        (_tableau_de_champs(CHAMPS_REPONSE[(fiche.methode, fiche.nom)]),),
        sources,
    )


def _etape(rang: int, etape: Etape) -> Section:
    marge = ()
    if etape.fiche:
        marge = (
            Exemples(etape.fiche),
            Json(etape.fiche.reponse, f"Réponse {etape.fiche.statut}"),
        )
    elif etape.exemple:
        marge = (Json(etape.exemple, "Reçu par votre point de réception"),)
    return Section(
        f"etape-{rang}",
        re.sub(r"^\d+\.\s*", "", etape.titre),
        (etape.texte,),
        ("apps.api.documentation.PARCOURS", "apps/api/tests/test_parcours.py"),
        marge=marge,
    )


# Réponse 422 d'un envoi où rien n'est accepté : la forme de `views._sort`,
# avec le refus de l'exemple 202.
_REFUS_EXEMPLE = next(message for message in ENVOI.reponse["messages"] if "erreur" in message)
REPONSE_RIEN_ACCEPTE = {"acceptes": 0, "rejetes": 1, "messages": [dict(_REFUS_EXEMPLE, rang=0)]}

PAGES = (
    Page(
        "index",
        DEMARRER,
        "Vue d'ensemble",
        "L'API Sira envoie vos SMS et vous rend leur sort, message par message. Une adresse, "
        "une clé, des réponses en JSON.",
        (
            Section(
                "adresse",
                "Adresse et version",
                (
                    "Toutes les routes partent de `{base}` et commencent par leur version : "
                    f"`/v1/`. Chaque réponse porte l'en-tête `Api-Version: {VERSION}`.",
                    "Les corps sont en JSON. Les montants sont des francs CFA entiers (XOF), sans "
                    "virgule. Les identifiants sont des UUID.",
                ),
                ("apps.api.auth.VERSION", "docs/api/politique-de-version.md"),
            ),
            Section(
                "routes",
                "Les routes",
                (Routes(),),
                ("apps.api.documentation.FICHES", "apps.api.urls"),
            ),
            Section(
                "regles",
                "À lire avant d'écrire une ligne",
                (
                    "Trois règles, pour que votre intégration tienne quand l'API gagne un champ ou "
                    "un état. [Les lire](a-lire).",
                ),
                ("apps.api.documentation.REGLES_INTEGRATEUR",),
            ),
            Section(
                "entetes",
                "En-têtes de réponse",
                (
                    Tableau(
                        ("En-tête", "Quand", "Valeur"),
                        tuple(
                            (f"`{nom}`", quand, valeur) for nom, quand, valeur in EN_TETES_REPONSE
                        ),
                    ),
                ),
                (
                    "apps.api.auth.reponse",
                    "apps.api.auth.route_api",
                    "apps.api.quotas",
                    "apps.api.views._envoyer",
                    "apps.core.journalisation.ENTETE_REQUETE",
                ),
            ),
            Section(
                "sans-sdk",
                "Sans SDK",
                (
                    "Il n'y a pas de SDK : l'API se parle en HTTP simple. Chaque route porte ses "
                    "exemples en cURL, PHP, Python et JavaScript, et le "
                    "[schéma OpenAPI 3.1](openapi) se charge dans tout outil qui le lit.",
                ),
                ("apps.api.documentation.exemples", "apps.api.documentation.openapi"),
            ),
            Section(
                "glossaire",
                "Glossaire",
                (Definitions(),),
                ("apps.api.documentation.GLOSSAIRE",),
            ),
        ),
    ),
    Page(
        "a-lire",
        DEMARRER,
        "À lire avant d'écrire une ligne",
        "Une réponse peut gagner un champ, une liste un état. Votre code doit continuer de "
        "tourner.",
        tuple(
            Section(
                f"regle-{rang + 1}",
                titre,
                (regle,)
                + (
                    (
                        Note(
                            "Texte repris tel quel de la politique de version ; un test vérifie "
                            "qu'il n'en diverge pas."
                        ),
                    )
                    if rang == len(REGLES_INTEGRATEUR) - 1
                    else ()
                ),
                ("apps.api.documentation.REGLES_INTEGRATEUR", "docs/api/politique-de-version.md"),
            )
            for rang, (titre, regle) in enumerate(
                zip(TITRES_REGLES, REGLES_INTEGRATEUR, strict=True)
            )
        ),
    ),
    Page(
        "premier-envoi",
        DEMARRER,
        "Premier envoi en bac à sable",
        "De la clé au premier message livré, sans crédit et sans aucun vrai message. Ce "
        "parcours est rejoué tel quel par un test de la plateforme à chaque modification.",
        tuple(_etape(rang, etape) for rang, etape in enumerate(PARCOURS)),
        disposition="parcours",
    ),
    Page(
        "controle-production",
        DEMARRER,
        "Liste de contrôle avant la production",
        "Ce que vérifie une intégration avant sa première clé de production. Chaque point "
        "renvoie à sa page.",
        tuple(
            Section(
                ancre,
                titre,
                (Liste(points),),
                (
                    "apps.api.documentation.PARCOURS",
                    "apps.api.documentation.AUTHENTIFICATION",
                    "apps.api.documentation.IDEMPOTENCE",
                    "apps.api.documentation.QUOTAS",
                    "apps.api.documentation.REGLES_INTEGRATEUR",
                    "apps.api.documentation.WEBHOOKS",
                    "apps.api.documentation.DEPANNAGE",
                ),
            )
            for ancre, titre, points in CONTROLE_PRODUCTION
        ),
    ),
    Page(
        "authentification",
        CONCEPTS,
        "Authentification et clés",
        "Chaque appel porte une clé du compte, dans l'en-tête Authorization.",
        (
            Section(
                "bearer",
                "L'en-tête Authorization",
                (AUTHENTIFICATION, Exemples(_SOLDE)),
                ("apps.api.documentation.AUTHENTIFICATION", "apps.api.auth.route_api"),
            ),
            Section(
                "forme",
                "La forme d'une clé",
                (
                    Tableau(
                        ("Préfixe", "Environnement", "Effet"),
                        (
                            (
                                "`sk_live_`",
                                CleApi.Environnement.LIVE.label,
                                "Vise de vrais destinataires et consomme du crédit.",
                            ),
                            (
                                "`sk_test_`",
                                "Bac à sable",
                                "Aucun message ne part, aucun crédit n'est consommé.",
                            ),
                        ),
                    ),
                    "Une clé s'écrit `sk_test_0a1b2c3d4e_...` : l'environnement, puis un préfixe "
                    "de dix caractères qui la désigne dans l'espace du compte, puis son secret.",
                ),
                ("apps.comptes.services.creer_cle", "apps.comptes.models.CleApi"),
            ),
            Section(
                "creer",
                "Créer une clé",
                (_ETAPES["1"].texte, _ETAPES["0"].texte),
                ("apps.api.documentation.PARCOURS",),
            ),
            Section(
                "refus",
                "Clé refusée",
                (
                    "Une clé absente, inconnue ou révoquée rend 401 `CLE_INVALIDE`, avec l'en-tête "
                    "`WWW-Authenticate: Bearer`.",
                    Json(ERREUR_EXEMPLE, "Réponse 401"),
                    _remede("CLE_INVALIDE"),
                ),
                ("apps.api.auth.route_api", "apps.api.documentation.DEPANNAGE"),
            ),
        ),
    ),
    Page(
        "securite-cles",
        CONCEPTS,
        "Sécurité des clés",
        "Une clé ouvre toutes les routes de son compte, sans droit à régler. Elle se garde comme "
        "un mot de passe.",
        (
            Section(
                "serveur",
                "Côté serveur",
                # Texte des maquettes validées, déduit de l'étape 1 : une clé
                # ouvre toutes les routes, sans droit à régler.
                (
                    "Gardez la clé côté serveur, jamais dans une application mobile ou une "
                    "page web.",
                ),
                ("apps.api.documentation.PARCOURS",),
            ),
            Section(
                "une-fois",
                "Montrée une fois",
                (
                    "Une clé n'est montrée qu'une fois, à sa création : seule son empreinte est "
                    "conservée. Elle se transmet par un canal sûr, jamais par courriel en clair.",
                ),
                ("apps.comptes.services.creer_cle", "apps.api.documentation.PARCOURS"),
            ),
            Section(
                "revoquer",
                "Révoquer et remplacer",
                (
                    "Une clé révoquée est refusée aussitôt. Une clé perdue ne se relit pas : "
                    "révoquez-la et créez-en une autre.",
                    "Un compte peut tenir plusieurs clés actives. Pour remplacer une clé sans "
                    "coupure, créez la nouvelle, déployez-la, puis révoquez l'ancienne. La colonne "
                    "Dernière utilisation de l'écran Clés d'API montre si l'ancienne sert encore ; "
                    # Une minute : RAFRAICHISSEMENT_USAGE, tenu par un test.
                    "elle se met à jour une fois par minute au plus : attendez quelques minutes "
                    "après le déploiement avant de révoquer.",
                ),
                (
                    "apps.api.documentation.AUTHENTIFICATION",
                    "apps.comptes.services.creer_cle",
                    "apps.comptes.services.RAFRAICHISSEMENT_USAGE",
                ),
            ),
        ),
    ),
    Page(
        "bac-a-sable",
        CONCEPTS,
        "Bac à sable",
        "Une clé sk_test_ essaie tout, sans envoyer un seul message ni consommer un franc.",
        (
            Section(
                "principe",
                "Mêmes routes, aucun envoi",
                (BAC_A_SABLE,),
                ("apps.api.documentation.BAC_A_SABLE", "apps.api.essais.CONSERVATION"),
            ),
            Section(
                "issues",
                "Choisir l'issue par le numéro",
                (
                    Tableau(
                        ("Dernier chiffre", "État final", "Accusé simulé", "Webhook"),
                        tuple(
                            (
                                chiffres,
                                f"`{etat}`",
                                f"Après {_lettres(_secondes(delai))} secondes",
                                f"`{evenement}`" if evenement else "Aucun",
                            )
                            for chiffres, etat, delai, evenement in ISSUES_BAC_A_SABLE
                        ),
                    ),
                ),
                ("apps.api.essais.ISSUES", "apps.api.essais.DELAI_ACCUSE"),
            ),
            Section(
                "limites",
                "Ce que le bac à sable ne produit pas",
                (
                    "Les cas "
                    + ", ".join(f"`{code}`" for code in sorted(PRODUCTION_SEULEMENT))
                    + " viennent du crédit et du plafond du compte, que le bac à sable ne touche "
                    "pas : ils ne s'y produisent jamais.",
                    "Un message d'essai ne se lit qu'avec une clé d'essai, un message réel qu'avec "
                    "une clé de production : lu avec la clé de l'autre environnement, il rend 404 "
                    "`MESSAGE_INCONNU`.",
                ),
                ("apps.api.documentation.PRODUCTION_SEULEMENT", "apps.api.views.message"),
            ),
        ),
    ),
    Page(
        "production",
        CONCEPTS,
        "Passer en production",
        "Une clé sk_live_, puis trois conditions pour qu'un message parte vraiment.",
        (
            Section(
                "conditions",
                "Les trois conditions",
                (_ETAPES["7"].texte,),
                ("apps.api.documentation.PARCOURS",),
            ),
            Section(
                "numeros-test",
                "Numéros de test",
                (
                    "Tant que le dossier d'ouverture n'est pas approuvé, un compte envoie vers "
                    "ses numéros de test vérifiés. Un administrateur les déclare dans l'espace du "
                    f"compte, rubrique Numéros de test : {NumeroTest.MAXIMUM_PAR_CLIENT} numéros "
                    f"au plus, un code gratuit par SMS, valable {_minutes(CODE_VALIDITE)} "
                    f"minutes, {CODES_PAR_JOUR} codes par jour au plus.",
                ),
                (
                    "apps.comptes.models.NumeroTest.MAXIMUM_PAR_CLIENT",
                    "apps.comptes.services.CODE_VALIDITE",
                    "apps.journal.services.CODES_PAR_JOUR",
                ),
            ),
            Section(
                "rejet",
                "Un envoi rejeté sans rien coûter",
                (
                    Tableau(
                        ("Symptôme", "Cause", "Que faire"),
                        ((DEPANNAGE[-1].constat, DEPANNAGE[-1].cause, DEPANNAGE[-1].remede),),
                    ),
                    "Avant la première clé de production : "
                    "[la liste de contrôle](controle-production).",
                ),
                ("apps.api.documentation.DEPANNAGE",),
            ),
        ),
    ),
    Page(
        "quotas",
        CONCEPTS,
        "Quotas",
        "Deux niveaux : la clé limite le rythme des appels, le compte le nombre de messages.",
        (
            Section(
                "niveaux",
                "Deux niveaux",
                (
                    QUOTAS,
                    Tableau(
                        ("En-têtes", "Porte sur", "Mesure"),
                        tuple(
                            (f"`{limite}`, `-Restant`", niveau, mesure)
                            for limite, _, niveau, mesure in EN_TETES_QUOTA
                        ),
                    ),
                ),
                ("apps.api.documentation.QUOTAS", "apps.api.auth.route_api", "apps.api.quotas"),
            ),
            Section(
                "cle",
                "Quota de la clé dépassé",
                (_cause("QUOTA_CLE_DEPASSE") + " " + _remede("QUOTA_CLE_DEPASSE"),),
                ("apps.api.documentation.DEPANNAGE",),
            ),
            Section(
                "compte",
                "Plafond du compte atteint",
                (
                    "Le plafond du compte se compte en messages. Atteint, il refuse les messages "
                    "un par un, code `PLAFOND_COMPTE`, sans annuler les autres messages du lot. "
                    + _remede("PLAFOND_COMPTE"),
                ),
                ("apps.api.documentation.REFUS", "apps.api.documentation.DEPANNAGE"),
            ),
        ),
    ),
    Page(
        "idempotence",
        CONCEPTS,
        "Idempotence",
        "Une même clé, un même corps : un seul envoi, quel que soit le nombre d'essais.",
        (
            Section(
                "principe",
                "Rejouer sans envoyer deux fois",
                (IDEMPOTENCE, Exemples(ENVOI)),
                ("apps.api.documentation.IDEMPOTENCE", "apps.api.services.DUREE"),
            ),
            Section(
                "portee",
                "Portée d'une clé",
                (
                    "La clé vaut pour un compte et un environnement : une clé d'essai ne rejoue "
                    "jamais une réponse de production. Une requête qui porte la même clé qu'une "
                    "requête en cours attend la fin de celle-ci, puis rejoue sa réponse : aucun "
                    "état « en cours » n'est exposé.",
                    f"Au-delà de {_lettres(_heures(DUREE_IDEMPOTENCE))} heures, la clé repart "
                    "pour une nouvelle requête.",
                ),
                (
                    "apps.api.views._envoyer",
                    "apps.api.services.reserver",
                    "apps.api.services.DUREE",
                ),
            ),
            Section(
                "gardee",
                "La réponse gardée",
                (
                    "La réponse gardée est celle du 202 comme celle du 422 où rien n'est accepté : "
                    "un lot refusé, ou les messages refusés d'un 202, se renvoient après "
                    "correction dans une nouvelle requête, avec une nouvelle `Idempotency-Key`. "
                    "Seul un 503 `SOLDE_OCCUPE` rend la clé : réessayez alors avec la même.",
                ),
                (
                    "apps.api.views._envoyer",
                    "apps.api.services.garder",
                    "apps.api.services.liberer",
                ),
            ),
            Section(
                "refus",
                "Clé refusée",
                (
                    Tableau(
                        ("Code", "Cause", "Que faire"),
                        tuple(
                            (f"`{code}`", _cause(code), _remede(code))
                            for code in ("IDEMPOTENCE_INVALIDE", "IDEMPOTENCE_REUTILISEE")
                        ),
                    ),
                ),
                ("apps.api.documentation.DEPANNAGE",),
            ),
        ),
    ),
    Page(
        "erreurs",
        CONCEPTS,
        "Erreurs",
        "Toute erreur a la même forme, avec un code et son statut HTTP.",
        (
            Section(
                "forme",
                "La forme d'une erreur",
                (
                    "Toute erreur rend un objet `erreur` avec `code`, `message` et `requete_id`. "
                    "Joignez `requete_id` à toute demande au support.",
                    Json(ERREUR_EXEMPLE, "Réponse 401"),
                    "Un code inconnu de votre code se traite selon son statut HTTP.",
                ),
                ("apps.api.auth.erreur", "apps.api.documentation.REGLES_INTEGRATEUR"),
            ),
            Section(
                "codes",
                "Codes d'erreur",
                (
                    Tableau(
                        ("Code", "Statut", "Ce que cela veut dire", "Quoi faire", "Réessayer"),
                        tuple(
                            (
                                f"`{code}`",
                                str(statut),
                                _cause(code) if code in _DEPANNAGE else sens,
                                _remede(code) if code in _DEPANNAGE else "",
                                reessayer(code),
                            )
                            for code, (statut, sens) in ERREURS.items()
                        ),
                        classe="tableau erreurs",
                        ancres=tuple(ERREURS),
                    ),
                ),
                (
                    "apps.api.documentation.ERREURS",
                    "apps.api.documentation.DEPANNAGE",
                    "apps.api.documentation.reessayer",
                ),
            ),
            Section(
                "refus",
                "Refus message par message",
                (
                    "Dans un envoi, chaque demande refusée porte son code dans "
                    "`messages[].erreur.code`. Un refus n'annule pas les autres messages du lot. "
                    "Le lot rend 202 si au moins un message est accepté, 422 sinon. L'un et "
                    "l'autre sont gardés sous leur `Idempotency-Key` : renvoyez les messages "
                    "refusés dans une nouvelle requête, avec une nouvelle clé.",
                    Tableau(
                        ("Code", "Statut", "Ce que cela veut dire", "Quoi faire", "Réessayer"),
                        tuple(
                            (
                                f"`{code}`",
                                "202 ou 422",
                                _cause(code) if code in _DEPANNAGE else sens,
                                _remede(code) if code in _DEPANNAGE else "",
                                reessayer(code),
                            )
                            for code, sens in REFUS.items()
                        ),
                        classe="tableau erreurs",
                        ancres=tuple(REFUS),
                    ),
                ),
                (
                    "apps.api.documentation.REFUS",
                    "apps.campagnes.services.accepter_unitaires",
                    "apps.api.views._envoyer",
                ),
            ),
        ),
        disposition="reference",
    ),
    Page(
        "etats",
        CONCEPTS,
        "États d'un message",
        f"Dix états, dont {_lettres(len(ETATS_FINALS))} finals. Un état final ne change plus.",
        (
            Section(
                "liste",
                "Les dix états",
                (
                    Tableau(
                        ("État", "Ce qu'il veut dire", "Final"),
                        tuple(
                            (
                                f"`{etat}`",
                                texte.replace(" (final)", ""),
                                "oui" if etat in ETATS_FINALS else "non",
                            )
                            for etat, texte in ETATS.items()
                        ),
                    ),
                ),
                ("apps.api.documentation.ETATS", "apps.core.etats.Etat"),
            ),
            Section(
                "suivre",
                "Suivre un message",
                (
                    "Un message part de `RECU` et finit dans un état final. Son historique daté se "
                    "lit par [GET /v1/messages/{id}](message-statut). Pour un envoi hors campagne, "
                    "`LIVRE` arrive aussi par le webhook `client.message.livre`, et `NON_LIVRE`, "
                    "`EXPIRE` et `REJETE` par `client.message.echec` ; aucun autre état n'est "
                    "annoncé. [Événements](evenements).",
                    "Un état non final peut revenir en arrière : un message `SOUMIS` que le réseau "
                    "refuse pour un temps repasse `EN_FILE` et la plateforme le soumet de nouveau. "
                    "Ne supposez pas des états qui ne font qu'avancer. `EN_ATTENTE` ne concerne "
                    "que les messages de campagne : campagne en pause, ou hors de la fenêtre "
                    "légale des envois marketing.",
                ),
                (
                    "apps.journal.services.WEBHOOK_SORTS",
                    "apps.core.etats.TRANSITIONS",
                    "apps.campagnes.diffusion.retenue",
                ),
            ),
            Section(
                "motifs",
                "Motifs d'échec",
                (
                    "`motif_echec` commence par un code. Après les refus du réseau, la réponse de "
                    "l'opérateur suit le code. Un motif peut accompagner un état non final.",
                    Tableau(
                        ("Motif", "État", "Ce qu'il veut dire", "Que faire"),
                        tuple(
                            (f"`{m.code}`", f"`{m.etat}`", m.sens, m.conduite) for m in MOTIFS_ECHEC
                        ),
                        classe="tableau motifs",
                    ),
                    "Un message non livré ou expiré en production peut ne porter aucun motif : "
                    "son `diagnostic` donne la réponse de l'opérateur. En bac à sable, "
                    f"`{MOTIFS_ESSAI['NON_LIVRE']}` accompagne `NON_LIVRE` et "
                    f"`{MOTIFS_ESSAI['EXPIRE']}` accompagne `EXPIRE`.",
                ),
                (
                    "apps.journal.services",
                    "apps.core.controles.refus",
                    "apps.api.essais.MOTIFS",
                ),
            ),
            Section(
                "inconnu",
                "Un état ou un motif inconnu",
                (
                    "Traitez un état inconnu comme un état non final, et un motif inconnu par une "
                    "branche par défaut.",
                ),
                ("apps.api.documentation.REGLES_INTEGRATEUR",),
            ),
        ),
    ),
    Page(
        "encodage",
        CONCEPTS,
        "Numéros, segments et encodage",
        f"Un SMS se paie au segment. Un seul caractère peut faire tomber sa capacité de "
        f"{encodage.GSM_SIMPLE} à {encodage.UCS2_SIMPLE} caractères.",
        (
            Section(
                "numero",
                "Le numéro",
                (
                    "Huit chiffres, ou `+226` suivi des huit chiffres. Le préfixe désigne le "
                    "réseau : `ORANGE`, `MOOV` ou `TELECEL`. " + _remede("RESEAU_INCONNU"),
                ),
                ("apps.api.documentation.DEPANNAGE", "apps.telecom.prefixes"),
            ),
            Section(
                "segments",
                "Segments",
                (
                    Tableau(
                        ("Encodage", "Message simple", "Par segment d'un message long"),
                        (
                            (
                                "`GSM7`",
                                f"{encodage.GSM_SIMPLE} caractères",
                                f"{encodage.GSM_SEGMENT} caractères",
                            ),
                            (
                                "`UCS2`",
                                f"{encodage.UCS2_SIMPLE} caractères",
                                f"{encodage.UCS2_SEGMENT} caractères",
                            ),
                        ),
                    ),
                    "Un message long perd quelques caractères par segment, pris par l'en-tête qui "
                    f"le recompose. Un message compte {SEGMENTS_MAXIMUM} segments au plus ; "
                    "au-delà, refus `TEXTE_TROP_LONG`.",
                ),
                (
                    "apps.core.encodage.GSM_SIMPLE",
                    "apps.core.encodage.UCS2_SIMPLE",
                    "apps.campagnes.services.SEGMENTS_MAXIMUM",
                ),
            ),
            Section(
                "encodage",
                "GSM ou UCS-2",
                (
                    "Un texte écrit dans l'alphabet GSM part en GSM 7 bits. Les accents é, è, à, "
                    "ù, ì, ò, ä, ö, ü et ñ en font partie et ne coûtent rien de plus. Un seul "
                    "caractère hors de cet alphabet fait passer tout le message en UCS-2 : ê, â, "
                    "î, ô, û, ë, ï, ç minuscule, œ, les guillemets typographiques, les tirets "
                    "longs, les points de suspension en un caractère, les emoji.",
                    "Les caractères "
                    + ", ".join(f"`{caractere}`" for caractere in EXTENSION_GSM)
                    + " comptent double en GSM. En UCS-2, un emoji compte double.",
                    "L'API ne remplace aucun caractère : le texte part tel qu'il est envoyé. Pour "
                    "rester en GSM, remplacez vous-même ç, ê ou les guillemets typographiques "
                    "avant l'envoi.",
                    Tableau(
                        ("Texte", "Encodage", "Unités", "Segments"),
                        tuple(
                            (
                                texte,
                                f"`{analyse.encodage}`",
                                str(analyse.unites),
                                str(analyse.segments),
                            )
                            for texte, analyse in exemples_d_encodage()
                        ),
                    ),
                    "Le champ `encodage` de [GET /v1/messages/{id}](message-statut) rend "
                    "l'encodage retenu, `GSM7` ou `UCS2`, et `segments` leur nombre.",
                ),
                (
                    "apps.core.encodage.analyser",
                    "apps.core.encodage.EXTENSION_GSM",
                    "apps.journal.models.Encodage",
                ),
            ),
        ),
    ),
    Page(
        "pagination",
        CONCEPTS,
        "Plage de dates et pagination",
        "Toute lecture du journal porte une plage de dates et se pagine par curseur.",
        (
            Section(
                "plage",
                "La plage de dates",
                (
                    _LIRE.description,
                    "Une seule des deux dates, ou une plage à l'envers, est refusée : "
                    "`RECHERCHE_REFUSEE`.",
                ),
                ("apps.journal.selectors.lire_filtres",),
            ),
            Section(
                "curseur",
                "Le curseur",
                (
                    "Chaque page rend `suivant` et `a_suivre`. Tant que `a_suivre` vaut `true`, "
                    "repassez `suivant` tel quel dans `apres`, avec la même plage et les mêmes "
                    "filtres. `limite` va de 1 à 200, 50 par défaut.",
                    Json(_LIRE.reponse, "Réponse 200"),
                ),
                ("apps.api.views._journal", "apps.journal.selectors._curseur"),
            ),
            Section(
                "boucle",
                "Lire toutes les pages",
                (Exemples(source="pagination", titre="Toutes les pages"),),
                ("apps.api.documentation.boucle_de_pagination",),
            ),
            Section(
                "refus",
                "Recherche refusée",
                (
                    Tableau(
                        ("Cause", "Que faire"),
                        ((_cause("RECHERCHE_REFUSEE"), _remede("RECHERCHE_REFUSEE")),),
                    ),
                ),
                ("apps.api.documentation.DEPANNAGE",),
            ),
        ),
    ),
    _page_de_route(
        "messages-envoyer",
        ENVOI,
        "Un message ou un lot, accepté aussitôt. Le sort de chaque message se lit ensuite par "
        "son identifiant ou arrive par webhook.",
        Section(
            "reponse",
            f"Réponse {ENVOI.statut}",
            (_tableau_de_champs(CHAMPS_REPONSE_ENVOI),),
            ("apps.api.views._sort",),
        ),
        corps=(
            Section(
                "corps",
                "Corps",
                (
                    Tableau(
                        ("Champ", "Type", "Requis", "Description"),
                        tuple((f"`{nom}`", *reste) for nom, *reste in CHAMPS_CORPS_ENVOI),
                    ),
                ),
                ("apps.api.views._envoyer", "apps.campagnes.services.accepter_unitaires"),
            ),
        ),
        refus=f"Refus message par message, dans `messages[].erreur.code` : {_codes(REFUS)}.",
        apres=(
            Section(
                "idempotence",
                "Idempotence",
                (
                    IDEMPOTENCE,
                    "La clé vaut pour un compte et un environnement : une clé d'essai ne rejoue "
                    "jamais une réponse de production. Une requête qui porte la même clé qu'une "
                    "requête en cours attend la fin de celle-ci, puis rejoue sa réponse.",
                    "La réponse gardée est celle du 202 comme celle du 422 où rien n'est accepté : "
                    "un lot refusé, ou les messages refusés d'un 202, se renvoient après "
                    "correction dans une nouvelle requête, avec une nouvelle `Idempotency-Key`. "
                    "Seul un 503 `SOLDE_OCCUPE` rend la clé : réessayez alors avec la même.",
                ),
                (
                    "apps.api.documentation.IDEMPOTENCE",
                    "apps.api.views._envoyer",
                    "apps.api.services.reserver",
                ),
            ),
            Section(
                "entetes",
                "En-têtes de la réponse",
                (
                    "Chaque réponse authentifiée porte les en-têtes `Quota-*` de la clé et du "
                    "compte, avec leur limite et leur reste ; une 429 ne porte que ceux de la "
                    "clé. Un rejeu porte `Idempotent-Rejoue: true` ; un 503 porte `Retry-After`. "
                    "[Tous les en-têtes de réponse](index#entetes).",
                ),
                ("apps.api.auth.route_api", "apps.api.quotas", "apps.api.views._envoyer"),
            ),
        ),
        marge=(Json(REPONSE_RIEN_ACCEPTE, "Réponse 422, rien d'accepté"),),
    ),
    _page_de_route(
        "messages-lire",
        _LIRE,
        f"Le journal de vos messages, page par page, sur une plage de {RECHERCHE_JOURS_MAX} "
        "jours au plus.",
        _reponse_de_lecture(_LIRE, ("apps.api.views._journal", "apps.api.views._ligne_du_journal")),
        marge=(Exemples(source="pagination", titre="Toutes les pages"),),
    ),
    _page_de_route(
        "message-statut",
        _STATUT,
        "Où en est un message, et pourquoi, avec chaque état franchi et son heure.",
        _reponse_de_lecture(
            _STATUT, ("apps.api.views.message", "apps.api.views._ligne_du_journal")
        ),
    ),
    _page_de_route(
        "solde",
        _SOLDE,
        "Ce que le compte a acquis, ce qu'il a réservé, et ce qu'il peut encore engager.",
        _reponse_de_lecture(_SOLDE, ("apps.api.views.solde", "apps.credits.services.solde")),
    ),
    _page_de_route(
        "expediteurs",
        _EXPEDITEURS,
        "Vos identifiants d'expéditeur, et leur approbation réseau par réseau.",
        _reponse_de_lecture(
            _EXPEDITEURS,
            (
                "apps.api.views.expediteurs",
                "apps.expediteurs.models.Expediteur",
                "apps.expediteurs.models.ExpediteurReseau",
            ),
        ),
    ),
    Page(
        "webhooks",
        RECEVOIR,
        "Recevoir des webhooks",
        "Sira annonce le sort de vos messages à votre serveur, en POST signé. Vérifiez la "
        "signature sur le corps brut, avant toute lecture du JSON.",
        (
            Section(
                "corps-brut",
                "La signature se vérifie sur le corps brut",
                (
                    WEBHOOKS_SIGNATURE,
                    "[Vérifier la signature](signature) donne le code dans quatre langages et un "
                    "vecteur de test.",
                ),
                ("apps.api.documentation.WEBHOOKS", "apps.api.webhooks.verifier_signature"),
            ),
            Section(
                "declarer",
                "Déclarer un point de réception",
                (WEBHOOKS_DECLARER, SECRET_TEL_QUEL),
                ("apps.api.documentation.WEBHOOKS", "apps.api.webhooks.signer"),
            ),
            Section(
                "requete",
                "Ce que reçoit votre point",
                (
                    WEBHOOKS_RECU,
                    Tableau(
                        ("En-tête", "Valeur"),
                        (
                            (
                                f"`{ENTETE_SIGNATURE}`",
                                '`t=<horodatage>,v1=<HMAC-SHA256 hexadécimal de "<t>.<corps>">`',
                            ),
                            ("`Webhook-Id`", "Le même que le champ `id` du corps."),
                            ("`Webhook-Evenement`", "Le même que le champ `type`."),
                        ),
                    ),
                ),
                ("apps.api.documentation.WEBHOOKS", "apps.api.webhooks.livrer"),
            ),
            Section(
                "repondre",
                "Répondre et relances",
                (WEBHOOKS_REPONDRE,),
                (
                    "apps.api.documentation.WEBHOOKS",
                    "apps.core.files.PALIERS_MS",
                    "apps.api.webhooks.ECHECS_AVANT_DESACTIVATION",
                ),
            ),
            Section(
                "rattrapage",
                "Après un abandon",
                RATTRAPAGE,
                (
                    "apps.api.webhooks.reactiver_point",
                    "apps.journal.selectors.RECHERCHE_JOURS_MAX",
                ),
            ),
            Section(
                "journal",
                "Journal des livraisons",
                (WEBHOOKS_JOURNAL,),
                ("apps.api.documentation.WEBHOOKS", "apps.api.views.livraisons"),
            ),
        ),
    ),
    Page(
        "evenements",
        RECEVOIR,
        "Événements",
        "Quatre événements. Un point de réception ne reçoit que ceux qu'il a choisis.",
        (
            Section(
                "liste",
                "Les quatre événements",
                (
                    Tableau(
                        ("Type", "Ce qu'il annonce"),
                        tuple((f"`{nom}`", libelle) for nom, libelle in EVENEMENTS.items()),
                    ),
                ),
                ("apps.api.models.PointReception.Evenement",),
            ),
            Section(
                "sort",
                "Sort d'un message",
                (
                    f"`{PointReception.Evenement.LIVRE.value}` et "
                    f"`{PointReception.Evenement.ECHEC.value}` annoncent l'état final d'un envoi "
                    "hors campagne, une seule fois, même si l'accusé du réseau arrive deux fois. "
                    "Un message de campagne n'en produit pas. Un message resté sans accusé n'est "
                    "annoncé par aucun événement.",
                    _tableau_de_champs(CHAMPS_SORT, "Champ de donnees"),
                    Json(WEBHOOK_PARCOURS, "Exemple reçu en bac à sable"),
                ),
                ("apps.journal.services._annoncer_sort", "apps.api.essais"),
            ),
            Section(
                "entrant",
                "Message entrant",
                (
                    f"`{PointReception.Evenement.ENTRANT.value}` annonce un SMS reçu, au client "
                    "qui a écrit à ce numéro dans les soixante-douze heures, s'il est seul. Une "
                    "désinscription (STOP) est annoncée à chacun des clients qui ont écrit à ce "
                    "numéro.",
                    _tableau_de_champs(CHAMPS_ENTRANT, "Champ de donnees"),
                ),
                ("apps.journal.services._annoncer_entrant", "apps.contacts.liste_noire"),
            ),
            Section(
                "solde-bas",
                "Solde bas",
                (
                    f"`{PointReception.Evenement.SOLDE_BAS.value}` part une fois quand le "
                    "disponible passe sous le seuil réglé dans l'écran Webhooks. Il se réarme "
                    "quand le disponible repasse au-dessus du seuil majoré de vingt pour cent. Un "
                    "seuil nul ne surveille rien.",
                    _tableau_de_champs(CHAMPS_SOLDE_BAS, "Champ de donnees"),
                ),
                ("apps.credits.services._surveiller_seuil",),
            ),
        ),
    ),
    Page(
        "signature",
        RECEVOIR,
        "Vérifier la signature",
        "Recalculez l'empreinte sur les octets reçus, comparez-la en temps constant, refusez un "
        f"horodatage de plus de {TOLERANCE_S // 60} minutes.",
        (
            Section(
                "code",
                "Le code",
                (
                    "Chaque fonction prend votre secret, le corps tel que reçu et l'en-tête "
                    "Signature. Elle rend vrai si la signature est juste et l'horodatage frais. "
                    "L'en-tête peut porter plusieurs valeurs v1 : une seule juste suffit.",
                    SECRET_TEL_QUEL,
                    Exemples(source="verification", titre="Vérification"),
                ),
                (
                    "apps.api.documentation.VERIFICATION_SIGNATURE",
                    "apps.api.webhooks.verifier_signature",
                ),
            ),
            Section(
                "vecteur",
                "Vecteur de test",
                (
                    "Avec ce secret, cet horodatage et ce corps, au caractère près, votre code "
                    "doit trouver l'empreinte v1 de cet en-tête. L'horodatage est ancien : "
                    "comparez l'empreinte sans le contrôle de la fenêtre de "
                    f"{_lettres(TOLERANCE_S // 60)} minutes.",
                    Tableau(
                        ("", "Valeur"),
                        (
                            ("Secret", f"`{VECTEUR_SIGNATURE['secret']}`"),
                            ("t", f"`{VECTEUR_SIGNATURE['t']}`"),
                            ("Corps", f"`{VECTEUR_SIGNATURE['corps']}`"),
                            ("En-tête Signature", f"`{VECTEUR_SIGNATURE['entete']}`"),
                        ),
                        classe="tableau vecteur",
                    ),
                ),
                ("apps.api.documentation.VECTEUR_SIGNATURE", "apps.api.webhooks.signer"),
            ),
            Section(
                "vecteur-utf8",
                "Vecteur avec accents",
                (
                    "Le corps arrive en UTF-8, accents tels quels, sans échappement. Signez les "
                    "octets reçus : un corps relu puis réécrit en JSON avec des accents échappés "
                    "ne donne plus la même empreinte. Avec ce corps, encodé en UTF-8, votre code "
                    "doit trouver l'empreinte v1 de cet en-tête.",
                    Tableau(
                        ("", "Valeur"),
                        (
                            ("Secret", f"`{VECTEUR_SIGNATURE_ACCENTS['secret']}`"),
                            ("t", f"`{VECTEUR_SIGNATURE_ACCENTS['t']}`"),
                            ("Corps", f"`{VECTEUR_SIGNATURE_ACCENTS['corps']}`"),
                            ("En-tête Signature", f"`{VECTEUR_SIGNATURE_ACCENTS['entete']}`"),
                        ),
                        classe="tableau vecteur",
                    ),
                ),
                ("apps.api.documentation.VECTEUR_SIGNATURE_ACCENTS", "apps.api.webhooks.signer"),
            ),
        ),
    ),
    Page(
        "depannage",
        REFERENCE,
        "Symptôme et cause",
        "Ce que vous voyez, ce qui le cause, ce qui le règle.",
        (
            Section(
                "table",
                "Du symptôme au remède",
                (
                    Tableau(
                        ("Statut", "Symptôme", "Cause", "Que faire"),
                        tuple(
                            (
                                ligne_de_depannage(symptome)[0],
                                f"[`{symptome.code}`](erreurs#{symptome.code})"
                                if symptome.code
                                else symptome.constat,
                                symptome.cause,
                                symptome.remede,
                            )
                            for symptome in DEPANNAGE
                        ),
                        classe="tableau erreurs",
                    ),
                ),
                ("apps.api.documentation.DEPANNAGE",),
            ),
        ),
        disposition="reference",
    ),
    Page(
        "version",
        REFERENCE,
        "Politique de version",
        "La version est dans le chemin. Une rupture attend la version majeure suivante.",
        (
            Section(
                "chemin",
                "La version est dans le chemin",
                (
                    "Toute route publique commence par sa version majeure : `/v1/messages`, "
                    "`/v1/solde`. Il n'existe pas d'en-tête de version en requête, pas de version "
                    "par compte, pas de version datée. Une seule version majeure est en service à "
                    "la fois, hors période de transition. Chaque réponse porte "
                    f"`Api-Version: {VERSION}`.",
                ),
                ("docs/api/politique-de-version.md", "apps.api.auth.VERSION"),
            ),
            Section(
                "rupture",
                "Ce qui est une rupture",
                (
                    "Une rupture est un changement qui peut faire échouer une intégration écrite "
                    "correctement contre la documentation de la version. Elle ne se publie jamais "
                    "dans une version en service.",
                    TableauMarkdown("docs/api/politique-de-version.md"),
                    "Un champ qui apparaît n'est pas une rupture, à la condition que votre code "
                    "ignore les champs qu'il ne connaît pas. "
                    "[À lire avant d'écrire une ligne](a-lire). Un champ inconnu dans le corps "
                    "d'une requête est ignoré, il ne fait pas échouer l'appel.",
                ),
                ("docs/api/politique-de-version.md",),
            ),
            Section(
                "suivante",
                "La version suivante",
                (
                    "Une rupture attend la version majeure suivante, annoncée au journal des "
                    "modifications. [Journal des modifications](modifications).",
                ),
                ("docs/api/politique-de-version.md",),
            ),
            Section(
                "bac-a-sable",
                "Bac à sable",
                ("Le bac à sable répond exactement comme la production, version comprise.",),
                ("apps.api.auth.route_api", "apps.api.essais"),
            ),
        ),
    ),
    Page(
        "modifications",
        REFERENCE,
        "Journal des modifications",
        "Une ligne par changement visible d'un intégrateur, la plus récente en haut.",
        (
            Section(
                "journal",
                "Les changements",
                (
                    "Classes : non cassant, annoncé, rupture. [Politique de version](version).",
                    TableauMarkdown("docs/api/journal-des-modifications.md", datees=True),
                ),
                ("docs/api/journal-des-modifications.md",),
            ),
        ),
    ),
    Page(
        "openapi",
        REFERENCE,
        "Schéma OpenAPI",
        "Le schéma OpenAPI 3.1 de l'API, tiré du même code que cette documentation.",
        (
            Section(
                "adresse",
                "L'adresse",
                (
                    "`{base}/v1/openapi.json` rend le schéma OpenAPI 3.1, sans clé : routes, "
                    "paramètres, réponses et exemples. Il se charge dans tout outil qui lit "
                    "OpenAPI.",
                    Exemples(source="openapi"),
                ),
                ("apps.api.views.schema_openapi", "apps.api.documentation.openapi"),
            ),
        ),
    ),
    Page(
        "assistance",
        REFERENCE,
        "Assistance",
        "Une question, un incident : écrivez au support depuis l'espace du compte, avec le "
        "requete_id.",
        (
            Section(
                "demande",
                "Écrire au support",
                (
                    "Dans l'espace du compte, rubrique Support, ouvrez une Nouvelle demande et "
                    "décrivez ce que vous voyez. Chaque demande se suit dans la même rubrique.",
                ),
                ("apps.support.urls", "templates/support/nouveau.html"),
            ),
            Section(
                "requete-id",
                "Joindre le requete_id",
                (
                    "Toute réponse de l'API porte l'en-tête `X-Request-ID`, et toute erreur le "
                    "même identifiant dans `requete_id`. Joignez-le à votre demande : il désigne "
                    "l'appel exact.",
                ),
                ("apps.api.auth.erreur", "apps.core.journalisation"),
            ),
        ),
    ),
)

PAGES_PAR_ADRESSE = {page.adresse: page for page in PAGES}

# Titre de document de chaque page, « Page | Sira » : descriptif et unique,
# soixante caractères au plus avec le nom (demande de l'orchestratrice du
# 3 décembre 2026, liste de contrôle du référencement).
TITRES_DE_DOCUMENT = {
    "index": "Documentation de l'API SMS",
    "a-lire": "Trois règles avant d'intégrer l'API SMS",
    "premier-envoi": "Premier envoi de SMS en bac à sable",
    "controle-production": "Liste de contrôle avant la production",
    "authentification": "Authentification et clés de l'API",
    "securite-cles": "Sécurité des clés de l'API",
    "bac-a-sable": "Bac à sable de l'API SMS",
    "production": "Passer l'API SMS en production",
    "quotas": "Quotas de l'API",
    "idempotence": "Idempotence des envois de SMS",
    "erreurs": "Codes d'erreur de l'API",
    "etats": "États et motifs d'échec d'un SMS",
    "encodage": "Numéros, segments et encodage des SMS",
    "pagination": "Plage de dates et pagination du journal",
    "messages-envoyer": "Envoyer des SMS : POST /v1/messages",
    "messages-lire": "Lire le journal des SMS : GET /v1/messages",
    "message-statut": "Statut d'un SMS : GET /v1/messages/{id}",
    "solde": "Solde du compte : GET /v1/solde",
    "expediteurs": "Expéditeurs du compte : GET /v1/expediteurs",
    "webhooks": "Recevoir les webhooks de l'API SMS",
    "evenements": "Événements des webhooks",
    "signature": "Vérifier la signature d'un webhook",
    "depannage": "Dépannage de l'API : symptôme et cause",
    "version": "Politique de version de l'API",
    "modifications": "Journal des modifications de l'API",
    "openapi": "Schéma OpenAPI de l'API SMS",
    "assistance": "Assistance de l'API SMS",
}


def lignes_de_tableau(markdown: str, rang: int = 0, datees: bool = False) -> list[list[str]]:
    """Les lignes du tableau de rang `rang` d'un document Markdown, en-tête
    compris, sans la ligne de séparation. Avec `datees`, seules les lignes qui
    commencent par une date : une ligne « à venir » annonce l'avenir et ne se
    publie pas."""
    tableaux, courant = [], []
    for ligne in [*markdown.splitlines(), ""]:
        if ligne.startswith("|"):
            cellules = [cellule.strip() for cellule in ligne.strip().strip("|").split("|")]
            if not all(cellule and set(cellule) <= set("- :") for cellule in cellules):
                courant.append(cellules)
        elif courant:
            tableaux.append(courant)
            courant = []
    entete, *lignes = tableaux[rang]
    if datees:
        lignes = [ligne for ligne in lignes if ligne[0][:1].isdigit()]
    return [entete, *lignes]


def lignes_datees(journal_markdown: str) -> list[list[str]]:
    """Les lignes publiées du journal des modifications, en-tête compris."""
    return lignes_de_tableau(journal_markdown, datees=True)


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
