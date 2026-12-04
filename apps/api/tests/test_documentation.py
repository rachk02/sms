"""Documentation de l'API issue du code (T-110).

La documentation ne peut pas diverger du code : chaque route publique a sa
fiche et chaque fiche sa route, avec les méthodes de la vue ; chaque code
d'erreur rendu par le code est documenté, et aucun code documenté n'est
inventé ; le texte d'en-tête est celui de la politique de version. Chaque
route porte un exemple complet dans les quatre langages.
"""

import dataclasses
import importlib
import inspect
import itertools
import json
import re
import shutil
import subprocess
import sys
import types
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.utils.html import escape

from apps.api import auth, documentation, rendu, views
from apps.api.models import PointReception
from apps.campagnes import services as campagnes
from apps.core.etats import ETATS_TERMINAUX, Etat

RACINE = Path(__file__).resolve().parents[3]


def test_chaque_route_publique_a_sa_fiche_et_chaque_fiche_sa_route():
    routes = documentation.routes_publiques()
    fiches = {fiche.nom for fiche in documentation.FICHES}
    assert fiches == set(routes)
    from apps.api import urls

    vues = {m.name: m.callback for m in urls.urlpatterns if m.name in routes}
    for nom, vue in vues.items():
        documentees = {f.methode for f in documentation.FICHES if f.nom == nom}
        assert documentees == set(vue.methodes), nom


def _codes_rendus(module) -> set[str]:
    source = inspect.getsource(module)
    return set(re.findall(r'erreur\(\s*\d{3},\s*"([A-Z_]+)"', source)) | set(
        re.findall(r'"code": "([A-Z_]+)"', source)
    )


def test_chaque_code_d_erreur_rendu_est_documente_et_aucun_n_est_invente():
    rendus = _codes_rendus(views) | _codes_rendus(auth)
    assert rendus == set(documentation.ERREURS)
    # Le code HTTP documenté est celui que le code rend.
    for module in (views, auth):
        for statut, code in re.findall(
            r'erreur\(\s*(\d{3}),\s*"([A-Z_]+)"', inspect.getsource(module)
        ):
            assert documentation.ERREURS[code][0] == int(statut), code


def test_chaque_refus_d_envoi_est_documente():
    source = inspect.getsource(campagnes)
    rendus = set(re.findall(r'envoi\.code(?:, envoi\.motif)? = "([A-Z_]+)"', source))
    assert rendus == set(documentation.REFUS)


def test_le_bac_a_sable_documente_suit_le_code():
    from apps.api.essais import ISSUES

    # Le tableau des issues écrit dans le texte est celui du code.
    for chiffres, issue in (
        ("0 à 6", "LIVRE"),
        ("7", "NON_LIVRE"),
        ("8", "EXPIRE"),
        ("9", "SANS_ACCUSE"),
    ):
        premier = chiffres[0]
        assert ISSUES[premier] == issue
        assert chiffres in documentation.BAC_A_SABLE
    assert {ISSUES[c] for c in "0123456"} == {"LIVRE"}


def test_les_etats_et_les_evenements_suivent_le_code():
    assert set(documentation.ETATS) == set(Etat.values)
    assert set(documentation.EVENEMENTS) == set(PointReception.Evenement.values)


def test_les_valeurs_des_reponses_d_exemple_suivent_les_modeles():
    """Un exemple ne montre que des valeurs que l'API peut rendre : encodage,
    état d'un expéditeur et état d'un expéditeur sur un réseau."""
    from apps.expediteurs.models import Expediteur, ExpediteurReseau
    from apps.journal.models import Encodage

    fiches = [f for f in vars(documentation).values() if isinstance(f, documentation.Fiche)]
    fiches += list(documentation.FICHES)
    vues = []

    def parcourir(valeur, cle=None, parent=None):
        if isinstance(valeur, dict):
            for nom, sous in valeur.items():
                parcourir(sous, nom, cle)
        elif isinstance(valeur, list):
            for sous in valeur:
                parcourir(sous, cle, parent)
        elif cle == "encodage":
            vues.append(cle)
            assert valeur in Encodage.values, valeur
        elif cle == "etat" and parent in ("ORANGE", "MOOV", "TELECEL"):
            vues.append(parent)
            assert valeur in ExpediteurReseau.Etat.values, valeur
        elif cle == "etat" and parent == "expediteurs":
            vues.append(parent)
            assert valeur in Expediteur.Etat.values, valeur

    for fiche in fiches:
        parcourir(fiche.reponse)
    assert {"encodage", "MOOV", "expediteurs"} <= set(vues)


def test_le_texte_d_en_tete_est_celui_de_la_politique_de_version():
    politique = (RACINE / "docs" / "api" / "politique-de-version.md").read_text(encoding="utf-8")
    citation = " ".join(
        ligne.removeprefix(">").strip() for ligne in politique.splitlines() if ligne.startswith(">")
    )
    citation = re.sub(r"\s+", " ", citation)
    for regle in documentation.REGLES_INTEGRATEUR:
        assert regle in citation, regle[:60]


def test_chaque_route_porte_un_exemple_complet_dans_les_quatre_langages():
    base = "https://api.exemple.bf"
    for fiche in documentation.FICHES:
        exemples = documentation.exemples(fiche, base)
        assert set(exemples) == {"cURL", "PHP", "Python", "JavaScript"}
        adresse = base + documentation.chemin(fiche)
        for nom, valeur in fiche.chemin_exemple.items():
            adresse = adresse.replace("{" + nom + "}", valeur)
        for langage, code in exemples.items():
            assert adresse in code, (fiche.nom, langage)
            assert documentation.CLE_EXEMPLE in code, (fiche.nom, langage)
            assert fiche.methode in code.upper(), (fiche.nom, langage)
            if fiche.methode == "POST":
                assert f"Idempotency-Key: {fiche.idempotence}" in code.replace('"', ""), (
                    fiche.nom,
                    langage,
                )
        assert fiche.reponse, fiche.nom


def test_le_schema_openapi_decrit_chaque_route_et_ses_erreurs():
    schema = documentation.openapi("https://api.exemple.bf")
    assert schema["openapi"] == "3.1.0" and schema["info"]["version"] == auth.VERSION
    for fiche in documentation.FICHES:
        operation = schema["paths"][documentation.chemin(fiche)][fiche.methode.lower()]
        assert str(fiche.statut) in operation["responses"]
        for code in (*fiche.erreurs, *documentation.ERREURS_COMMUNES):
            statut = str(documentation.ERREURS[code][0])
            assert code in operation["responses"][statut]["description"]
    assert set(schema["webhooks"]) == set(PointReception.Evenement.values)
    json.dumps(schema)


@pytest.mark.django_db
def test_la_documentation_et_le_schema_se_lisent_sans_compte(client):
    schema = client.get("/v1/openapi.json")
    assert schema.status_code == 200
    assert schema.json()["paths"].keys() == documentation.openapi()["paths"].keys()
    # La vue d'ensemble nomme chaque route ; la page Erreurs chaque code ; le
    # premier envoi chaque étape ; le dépannage chaque symptôme.
    contenu = _lire(client, "/documentation/api")[1]
    for fiche in documentation.FICHES:
        assert documentation.chemin(fiche) in contenu
    erreurs = _lire(client, "/documentation/api/erreurs")[1]
    for code in (*documentation.ERREURS, *documentation.REFUS):
        assert f'id="{code}"' in erreurs
    parcours = _lire(client, "/documentation/api/premier-envoi")[1]
    for etape in documentation.PARCOURS:
        assert escape(re.sub(r"^\d+\.\s*", "", etape.titre)) in parcours
    depannage = _lire(client, "/documentation/api/depannage")[1]
    for symptome in documentation.DEPANNAGE:
        assert escape(symptome.code or symptome.constat) in depannage


def test_chaque_etape_du_parcours_porte_son_exemple_complet():
    base = "https://api.exemple.bf"
    for etape in documentation.PARCOURS:
        if not etape.fiche:
            continue
        assert etape.fiche.nom in documentation.routes_publiques()
        exemples = documentation.exemples(etape.fiche, base)
        assert set(exemples) == {"cURL", "PHP", "Python", "JavaScript"}
        for code in exemples.values():
            assert documentation.CLE_EXEMPLE in code and base in code
            if etape.fiche.methode == "POST":
                assert "Idempotency-Key" in code


def test_le_tableau_de_depannage_couvre_chaque_code_et_n_en_invente_aucun():
    codes = [symptome.code for symptome in documentation.DEPANNAGE if symptome.code]
    assert len(codes) == len(set(codes))
    assert set(codes) == set(documentation.ERREURS) | set(documentation.REFUS)
    for symptome in documentation.DEPANNAGE:
        statut, constat = documentation.ligne_de_depannage(symptome)
        if symptome.code in documentation.ERREURS:
            assert statut == str(documentation.ERREURS[symptome.code][0])
        assert constat and symptome.cause and symptome.remede
        # Le constat s'écrit à la main pour une ligne sans code, jamais sinon.
        assert bool(symptome.constat) == (symptome.code is None)


def test_les_cas_de_production_seulement_ne_viennent_pas_du_bac_a_sable():
    from apps.api import essais

    controles = inspect.getsource(campagnes.controler_unitaires)
    du_bac_a_sable = set(re.findall(r'envoi\.code(?:, envoi\.motif)? = "([A-Z_]+)"', controles))
    assert du_bac_a_sable == set(documentation.REFUS) - documentation.PRODUCTION_SEULEMENT
    assert documentation.PRODUCTION_SEULEMENT <= set(documentation.ERREURS) | set(
        documentation.REFUS
    )
    # Le bac à sable ne touche pas au solde : il ne peut pas le trouver occupé.
    assert "SoldeOccupe" not in inspect.getsource(essais)


def _fiches_publiees():
    return [*documentation.FICHES, *(e.fiche for e in documentation.PARCOURS if e.fiche)]


def test_chaque_exemple_publie_porte_sa_propre_cle_d_idempotence():
    """Copier deux exemples de la page tels quels ne doit jamais rendre 422
    IDEMPOTENCE_REUTILISEE : une clé d'idempotence ne sert qu'à un seul corps."""
    corps_par_cle = {}
    for fiche in _fiches_publiees():
        if fiche.methode != "POST":
            continue
        assert fiche.idempotence, fiche.resume
        corps = json.dumps(fiche.corps, sort_keys=True)
        assert corps_par_cle.setdefault(fiche.idempotence, corps) == corps, fiche.idempotence


def test_l_etape_zero_dit_qui_ouvre_le_compte_et_qui_cree_les_cles():
    """Pas d'inscription en ligne : un compte ne se crée que par le back-office.
    Les clés et les webhooks sont réservés à l'administrateur du compte."""
    from apps.comptes.models import Utilisateur
    from apps.comptes.permissions import PERMISSIONS

    texte = documentation.PARCOURS[0].texte
    assert documentation.PARCOURS[0].titre.startswith("0. ")
    assert "pas d'inscription en ligne" in texte and "ouvert par EL-IMMEKA" in texte
    for permission in ("cles.gerer", "webhooks.gerer"):
        assert PERMISSIONS[permission] == {Utilisateur.Role.ADMIN}, permission
    assert documentation.ADMINISTRATEUR in texte
    # Hors des tests, seul le back-office (et ses commandes) crée un compte.
    definition = RACINE / "apps" / "comptes" / "services.py"
    appelants = {
        chemin.relative_to(RACINE).parts[1]
        for chemin in (RACINE / "apps").rglob("*.py")
        if "tests" not in chemin.parts
        and chemin != definition
        and "creer_client(" in chemin.read_text(encoding="utf-8")
    }
    assert appelants == {"backoffice"}


VECTEURS = {
    "ascii": documentation.VECTEUR_SIGNATURE,
    "accents": documentation.VECTEUR_SIGNATURE_ACCENTS,
}


@pytest.mark.parametrize("nom", VECTEURS)
def test_le_vecteur_de_signature_publie_est_celui_de_la_plateforme(nom):
    from apps.api import webhooks

    vecteur = VECTEURS[nom]
    corps = vecteur["corps"].encode()
    assert vecteur["entete"] == webhooks.signer(vecteur["secret"], corps, vecteur["t"])
    assert webhooks.verifier_signature(
        vecteur["secret"], corps, vecteur["entete"], maintenant=vecteur["t"]
    )


def test_le_second_vecteur_porte_des_accents_en_utf8_comme_une_livraison():
    """Sérialisé comme à la livraison (`webhooks`, ensure_ascii=False) : les
    octets signés sont de l'UTF-8, jamais des échappements \\uXXXX."""
    from apps.api import webhooks

    corps = documentation.VECTEUR_SIGNATURE_ACCENTS["corps"]
    assert "Prêt à" in corps and "\\u" not in corps
    assert len(corps.encode()) > len(corps)
    assert 'ensure_ascii=False, separators=(",", ":")' in inspect.getsource(webhooks)


def _cas_de_verification(vecteur):
    """En-têtes à éprouver et réponse attendue. Une seule v1 juste suffit, où
    qu'elle soit (`webhooks.verifier_signature`) ; un t qui n'est pas fait de
    chiffres 0 à 9 est refusé sans lever, « ² » compris."""
    juste = vecteur["entete"].split("v1=", 1)[1]
    faux = "0" * len(juste)
    t = vecteur["t"]
    return [
        (vecteur["entete"], True),
        (f"t={t},v1={faux},v1={juste}", True),
        (f"t={t},v1={juste},v1={faux}", True),
        (f"t={t}, v1={juste}", True),
        ("", False),
        (f"t=abc,v1={juste}", False),
        (f"t=²,v1={juste}", False),
        (f"t={t}", False),
        (f"v1={juste}", False),
        (f"t={t},v1={faux}", False),
        (f"t={t},v1=" + "é" * len(juste), False),
        (f"t={t},v1=" + juste[:-1], False),
        (f"t={t + 301},v1={juste}", False),
    ]


@pytest.mark.parametrize("nom", VECTEURS)
def test_l_exemple_python_de_verification_suit_le_vecteur_et_ne_leve_jamais(nom, monkeypatch):
    import time

    vecteur = VECTEURS[nom]
    publie = {}
    exec(documentation.VERIFICATION_SIGNATURE["Python"], publie)
    valide = publie["signature_valide"]
    monkeypatch.setattr(time, "time", lambda: vecteur["t"] + 10)
    corps = vecteur["corps"].encode()
    for entete, attendu in _cas_de_verification(vecteur):
        assert valide(vecteur["secret"], corps, entete) is attendu, entete
    assert not valide(vecteur["secret"], corps + b"\n", vecteur["entete"])
    monkeypatch.setattr(time, "time", lambda: vecteur["t"] + 301)
    assert not valide(vecteur["secret"], corps, vecteur["entete"])


@pytest.mark.parametrize("nom", VECTEURS)
def test_l_exemple_javascript_de_verification_suit_le_vecteur_et_ne_leve_jamais(nom, tmp_path):
    node = shutil.which("node")
    assert node, "node est requis pour exécuter l'exemple JavaScript publié"
    vecteur = VECTEURS[nom]
    cas = _cas_de_verification(vecteur)
    harnais = (
        documentation.VERIFICATION_SIGNATURE["JavaScript"]
        + f"""
Date.now = () => ({vecteur["t"]} + 10) * 1000;
const v = JSON.parse(process.argv[2]);
const corps = Buffer.from(v.corps, "utf8");
const sorties = v.entetes.map((entete) => signatureValide(v.secret, corps, entete));
sorties.push(signatureValide(v.secret, Buffer.concat([corps, Buffer.from("\\n")]), v.entete));
Date.now = () => ({vecteur["t"]} + 301) * 1000;
sorties.push(signatureValide(v.secret, corps, v.entete));
console.log(JSON.stringify(sorties));
"""
    )
    script = tmp_path / "verification.mjs"
    script.write_text(harnais, encoding="utf-8")
    donnees = json.dumps({**vecteur, "entetes": [e for e, _ in cas]}, ensure_ascii=False)
    sortie = subprocess.run(
        [node, str(script), donnees], capture_output=True, text=True, encoding="utf-8", check=True
    )
    assert json.loads(sortie.stdout) == [attendu for _, attendu in cas] + [False, False]


def test_la_prose_nomme_le_corps_brut_dans_chaque_exemple():
    assert "octets du corps tels que reçus" in documentation.WEBHOOKS
    attendus = {
        "Python": "request.body",
        "PHP": "php://input",
        "JavaScript": "express.raw",
        "Shell": "octets reçus",
    }
    for langage, indice in attendus.items():
        assert indice in documentation.VERIFICATION_SIGNATURE[langage], langage


def test_les_exemples_de_verification_commencent_par_shell_et_nomment_le_secret_entier():
    exemples = documentation.VERIFICATION_SIGNATURE
    assert list(exemples) == ["Shell", "PHP", "Python", "JavaScript"]
    for langage, code in exemples.items():
        assert "préfixe whsec_ compris" in code, langage
    # La commande openssl rend « ...= <empreinte> » : l'exemple dit quoi comparer.
    assert "chaque valeur v1" in exemples["Shell"]


def test_l_accuse_simule_part_de_la_reception_comme_le_texte_le_dit():
    from apps.api import essais

    assert "quatre secondes après la réception" in documentation.BAC_A_SABLE
    assert int(essais.DELAI_ACCUSE.total_seconds()) == 4
    assert "message.date_reception + delai" in inspect.getsource(essais._etape_suivante)


@pytest.mark.django_db
def test_une_adresse_inconnue_sous_v1_rend_l_enveloppe_d_erreur(client):
    for adresse in ("/v1/messagez", "/v1/messages/pas-un-uuid", "/v1/"):
        reponse = client.get(adresse)
        assert reponse.status_code == 404, adresse
        erreur = reponse.json()["erreur"]
        assert erreur["code"] == "ROUTE_INCONNUE" and erreur.keys() == {
            "code",
            "message",
            "requete_id",
        }
    assert "ROUTE_INCONNUE" not in documentation.routes_publiques()
    journal = (RACINE / "docs" / "api" / "journal-des-modifications.md").read_text(encoding="utf-8")
    assert "ROUTE_INCONNUE" in journal


def _textes(valeur):
    """Toutes les chaînes d'une valeur de la documentation : chaînes, clés et
    valeurs de dictionnaires, listes, et champs des fiches, étapes, symptômes."""
    if isinstance(valeur, str):
        yield valeur
    elif isinstance(valeur, dict):
        for cle, sous in valeur.items():
            yield from _textes(cle)
            yield from _textes(sous)
    elif isinstance(valeur, list | tuple | set | frozenset):
        for sous in valeur:
            yield from _textes(sous)
    elif dataclasses.is_dataclass(valeur) and not isinstance(valeur, type):
        for champ in dataclasses.fields(valeur):
            yield from _textes(getattr(valeur, champ.name))


ROUTE_CITEE = re.compile(r"\b(?:(GET|POST|PUT|PATCH|DELETE) )?(/v1/[A-Za-z0-9_{}./-]*)")
ECRAN_CITE = re.compile(r"(?<![\w/.])(/(?:compte|documentation)/[A-Za-z0-9_/-]*)")


def _routes_et_ecrans_inconnus(textes) -> list[str]:
    """Les routes de l'API (avec ou sans méthode) et les écrans cités qui
    n'existent pas, ou une méthode que la route ne prend pas."""
    from django.urls import Resolver404, resolve

    from apps.api import urls

    methodes = {m.name: set(getattr(m.callback, "methodes", ("GET",))) for m in urls.urlpatterns}
    routes = {**documentation.routes_publiques(), "api-openapi": "/v1/openapi.json"}
    motifs = {
        nom: re.compile(re.sub(r"\\\{\w+\\\}", "[^/]+", re.escape(c))) for nom, c in routes.items()
    }
    inconnus = []
    for texte in textes:
        for methode, adresse in ROUTE_CITEE.findall(texte):
            adresse = adresse.rstrip(".")
            if adresse == "/v1/":
                continue  # le préfixe de l'API, nommé comme tel, pas une route
            noms = [nom for nom, motif in motifs.items() if motif.fullmatch(adresse)]
            if not noms or (methode and not any(methode in methodes[n] for n in noms)):
                inconnus.append(f"{methode} {adresse}".strip())
        for ecran in ECRAN_CITE.findall(texte):
            try:
                resolve(ecran.rstrip("/") or "/")
            except Resolver404:
                inconnus.append(ecran)
    return inconnus


def _citations(textes) -> int:
    return sum(len(ROUTE_CITEE.findall(t)) + len(ECRAN_CITE.findall(t)) for t in textes)


def test_toute_route_et_tout_ecran_cites_par_la_documentation_existent():
    textes = [
        texte
        for nom, valeur in vars(documentation).items()
        if not nom.startswith("__")
        for texte in _textes(valeur)
    ]
    assert _routes_et_ecrans_inconnus(textes) == []
    # Le test voit bien les citations : il en trouve, et il en refuserait une fausse.
    assert _citations(textes) >= 10
    assert _routes_et_ecrans_inconnus(
        ["GET /v1/inexistant", "DELETE /v1/solde", "rubrique /compte/nulle-part"]
    ) == ["GET /v1/inexistant", "DELETE /v1/solde", "/compte/nulle-part"]


def _codes_avec_retry_after() -> set[str]:
    sources = inspect.getsource(auth) + inspect.getsource(views)
    return set(re.findall(r'erreur\(\s*\d{3},\s*"([A-Z_]+)",[^)]*?"Retry-After"', sources))


def test_la_colonne_reessayer_suit_le_code():
    assert set(documentation.REESSAYER) <= set(documentation.ERREURS) | set(documentation.REFUS)
    # « après Retry-After » : exactement les codes rendus avec cet en-tête.
    apres_retry_after = {c for c, v in documentation.REESSAYER.items() if "Retry-After" in v}
    assert apres_retry_after == _codes_avec_retry_after() == {"QUOTA_CLE_DEPASSE", "SOLDE_OCCUPE"}
    envoyer = inspect.getsource(views._envoyer)
    # Le 503 SOLDE_OCCUPE rend la clé avant de répondre : la même clé repasse.
    occupe = envoyer[envoyer.index("except SoldeOccupe") : envoyer.index('"SOLDE_OCCUPE"')]
    assert "services.liberer(cle)" in occupe
    assert "même Idempotency-Key" in documentation.REESSAYER["SOLDE_OCCUPE"]
    # Toute autre réponse est gardée sous la clé : un refus rejoué reste un refus.
    assert "services.garder(cle, statut, donnees)" in envoyer
    for code, valeur in documentation.REESSAYER.items():
        if code != "SOLDE_OCCUPE" and "Idempotency-Key" in valeur:
            assert "nouvelle Idempotency-Key" in valeur, code
    assert documentation.reessayer("NUMERO_INVALIDE") == documentation.NE_PAS_REESSAYER


def test_le_depannage_dit_quelle_cle_reprendre_comme_la_colonne_reessayer():
    remedes = {s.code: s.remede for s in documentation.DEPANNAGE if s.code}
    for code, valeur in documentation.REESSAYER.items():
        if "nouvelle Idempotency-Key" in valeur:
            assert documentation.NOUVELLE_CLE in remedes[code], code
    assert "même Idempotency-Key" in remedes["SOLDE_OCCUPE"]
    assert documentation.NOUVELLE_CLE not in remedes["SOLDE_OCCUPE"]


def test_en_attente_ne_concerne_que_les_messages_de_campagne():
    """Un message n'entre en EN_ATTENTE que par une retenue
    (`journal.services._appliquer_retenue`), et la seule retenue enregistrée
    est celle des campagnes, qui ne retient jamais un message hors campagne."""
    from apps.campagnes import diffusion
    from apps.core import controles
    from apps.journal import services as journal
    from apps.journal.models import Message

    assert [nom for nom, _ in controles._RETENUES] == ["campagne"]
    assert diffusion.retenue(Message(campagne_id=None)) is None
    source = inspect.getsource(journal)
    assert source.count("Etat.EN_ATTENTE, source=") == 1
    assert "Etat.EN_ATTENTE, source=" in inspect.getsource(journal._appliquer_retenue)
    texte = documentation.ETATS["EN_ATTENTE"]
    assert "campagne" in texte and "pause" in texte and "fenêtre légale" in texte


@pytest.fixture
def cle_quota(espaces):
    from apps.comptes.models import Client
    from apps.comptes.services import creer_cle, creer_client

    espaces("worker")
    compte = creer_client(
        raison_sociale="Faso Riz SA", forme=Client.Forme.SOCIETE, palier=Client.Palier.VERIFIE
    )
    _, jeton = creer_cle(client=compte, nom="Site", auteur=None)
    espaces("client")
    return jeton


@pytest.mark.django_db(transaction=True, databases=["default", "worker"])
def test_les_entetes_de_quota_sont_ceux_que_le_texte_annonce(client, cle_quota, settings):
    """QUOTAS : chaque réponse authentifiée porte les quatre paires, une 429
    seulement celles de la clé, une 401 aucune."""
    settings.ROOT_URLCONF = "apps.api.tests.urls_essai"
    settings.API_QUOTAS = {"rafale_par_seconde": 1, "soutenu_par_minute": 100}

    def quotas(reponse):
        return {nom for nom, _ in reponse.items() if nom.startswith("Quota-")}

    cle = [f"Quota-Cle-{n}-{s}" for n in ("Seconde", "Minute") for s in ("Limite", "Restant")]
    compte = [f"Quota-Compte-{n}-{s}" for n in ("Heure", "Jour") for s in ("Limite", "Restant")]
    anonyme = client.get("/v1/essai")
    assert anonyme.status_code == 401 and quotas(anonyme) == set()
    entetes = {"HTTP_AUTHORIZATION": f"Bearer {cle_quota}"}
    acceptee = client.get("/v1/essai", **entetes)
    assert acceptee.status_code == 200 and quotas(acceptee) == {*cle, *compte}
    refusee = client.get("/v1/essai", **entetes)
    assert refusee.status_code == 429 and quotas(refusee) == set(cle)
    for nom in (*cle, *compte):
        if nom.endswith("-Restant"):
            assert nom in documentation.QUOTAS, nom
    assert "chaque réponse authentifiée" in documentation.QUOTAS
    assert "Une 429 ne porte que ceux de la clé, une 401 aucun." in documentation.QUOTAS


# Pages de la documentation


def _resout(source: str) -> bool:
    """Un chemin pointé (module, puis attributs) ou un fichier du dépôt."""
    if "/" in source:
        return (RACINE / source).is_file()
    parties = source.split(".")
    for coupe in range(len(parties), 0, -1):
        try:
            objet = importlib.import_module(".".join(parties[:coupe]))
        except ModuleNotFoundError:
            continue
        for nom in parties[coupe:]:
            if not hasattr(objet, nom):
                return False
            objet = getattr(objet, nom)
        return True
    return False


def _sections():
    for page in documentation.PAGES:
        for section in page.sections:
            yield page, section


def test_chaque_section_nomme_des_sources_qui_existent():
    inconnues = [
        f"{page.adresse}#{section.ancre} {source}"
        for page, section in _sections()
        for source in section.sources
        if not _resout(source)
    ]
    assert inconnues == []
    assert all(section.sources for _, section in _sections())
    # Le test refuserait une source inventée.
    assert not _resout("apps.api.documentation.INEXISTANT")
    assert not _resout("apps.inexistant.module")
    assert not _resout("docs/api/inexistant.md")


def _ancres() -> dict[str, set[str]]:
    """Les ancres de chaque page : ses sections, les lignes de ses tableaux
    ancrés et les termes du glossaire."""
    ancres = {}
    for page in documentation.PAGES:
        ancres[page.adresse] = {section.ancre for section in page.sections}
        for section in page.sections:
            for bloc in section.blocs:
                if isinstance(bloc, documentation.Tableau):
                    ancres[page.adresse] |= set(bloc.ancres)
    ancres["index"] |= {terme.ancre for terme in documentation.GLOSSAIRE}
    return ancres


def _renvois(textes) -> list[tuple[str, str]]:
    return [(page, ancre) for t in textes for _, page, ancre in rendu.RENVOI.findall(t)]


def test_chaque_renvoi_vise_une_page_et_une_ancre_qui_existent():
    ancres = _ancres()
    renvois = _renvois(_textes(documentation.PAGES))
    assert len(renvois) >= 40
    for page, ancre in renvois:
        assert page in ancres, page
        assert not ancre or ancre in ancres[page], f"{page}#{ancre}"
    # Les codes d'erreur visés ont chacun leur ligne dans la page Erreurs.
    assert set(documentation.ERREURS) | set(documentation.REFUS) <= ancres["erreurs"]


def test_le_plan_range_chaque_page_une_fois_dans_sa_rubrique():
    plan = [(rubrique, page) for rubrique, pages in documentation.PLAN for page in pages]
    adresses = [page for _, page in plan]
    assert len(adresses) == len(set(adresses)) == 27
    assert adresses == [page.adresse for page in documentation.PAGES]
    assert len(documentation.PAGES) == len(documentation.PAGES_PAR_ADRESSE) == 27
    rubriques = dict((page, rubrique) for rubrique, page in plan)
    for page in documentation.PAGES:
        assert rubriques[page.adresse] == page.rubrique, page.adresse
        assert len({s.ancre for s in page.sections}) == len(page.sections), page.adresse
        assert page.disposition in {"concept", "reference", "parcours"}, page.adresse
    # Une page de route porte la fiche de sa route, et son titre.
    for page in documentation.PAGES:
        if page.rubrique == documentation.ROUTES:
            assert page.fiche and page.titre == page.fiche.resume, page.adresse
    routes = {(f.methode, f.nom) for f in documentation.FICHES}
    assert {(p.fiche.methode, p.fiche.nom) for p in documentation.PAGES if p.fiche} == routes


def test_chaque_bloc_est_d_un_type_que_le_rendu_connait():
    types = (
        str,
        documentation.Liste,
        documentation.Tableau,
        documentation.TableauMarkdown,
        documentation.Exemples,
        documentation.Json,
        documentation.Note,
        documentation.Routes,
        documentation.Definitions,
    )
    for page in documentation.PAGES:
        for bloc in page.marge:
            assert isinstance(bloc, types), page.adresse
        for section in page.sections:
            for bloc in (*section.blocs, *section.marge):
                assert isinstance(bloc, types), f"{page.adresse}#{section.ancre}"
                if isinstance(bloc, documentation.Tableau):
                    assert all(len(ligne) == len(bloc.entetes) for ligne in bloc.lignes)
                    assert not bloc.ancres or len(bloc.ancres) == len(bloc.lignes)
                if isinstance(bloc, documentation.Exemples):
                    assert bloc.fiche or bloc.source in {"pagination", "verification", "openapi"}


def test_les_titres_de_document_sont_descriptifs_et_uniques():
    titres = documentation.TITRES_DE_DOCUMENT
    assert set(titres) == set(documentation.PAGES_PAR_ADRESSE)
    assert len(set(titres.values())) == len(titres)
    for adresse, titre in titres.items():
        assert len(f"{titre} | Sira") <= 60, adresse


def _cles_publiees(fonction) -> set[str]:
    return set(re.findall(r'"(\w+)":', inspect.getsource(fonction).split("donnees=")[1]))


def test_les_champs_des_evenements_sont_ceux_que_le_code_publie():
    from apps.credits import services as credits
    from apps.journal import services as journal

    for champs, fonction in (
        (documentation.CHAMPS_SORT, journal._annoncer_sort),
        (documentation.CHAMPS_ENTRANT, journal._annoncer_entrant),
        (documentation.CHAMPS_SOLDE_BAS, credits._surveiller_seuil),
    ):
        documentes = {nom for noms, _ in champs for nom in noms}
        assert documentes == _cles_publiees(fonction), fonction.__name__
    assert len(documentation.EVENEMENTS) == 4  # « Quatre événements », en toutes lettres
    assert set(documentation.WEBHOOK_PARCOURS["donnees"]) == {
        nom for noms, _ in documentation.CHAMPS_SORT for nom in noms
    }


def test_le_texte_des_webhooks_se_decoupe_sans_rien_perdre():
    parties = (
        documentation.WEBHOOKS_DECLARER,
        documentation.WEBHOOKS_RECU,
        documentation.WEBHOOKS_REPONDRE,
        documentation.WEBHOOKS_SIGNATURE,
        documentation.WEBHOOKS_JOURNAL,
    )
    assert documentation.WEBHOOKS == " ".join(parties)
    webhooks = documentation.PAGES_PAR_ADRESSE["webhooks"]
    textes = [t for section in webhooks.sections for t in section.blocs if isinstance(t, str)]
    assert all(partie in textes for partie in parties)


def test_le_texte_en_ligne_echappe_et_lie():
    html = rendu.en_ligne("a <b> `CLE_INVALIDE` et [Erreurs](erreurs#CLE_INVALIDE) {base}", "B")
    assert "&lt;b&gt;" in html and '<code class="insecable">CLE_INVALIDE</code>' in html
    assert '<a href="/documentation/api/erreurs#CLE_INVALIDE">Erreurs</a>' in html
    assert html.endswith(" B")
    coupe = rendu.en_ligne("`SOUMISSION_INTERROMPUE_SORT_INCONNU`", coupable=True)
    assert coupe.startswith('<code class="coupable">SOUMISSION_<wbr>')
    assert rendu.en_ligne("[Vue](index)") == '<a href="/documentation/api">Vue</a>'


class _Lecteur(HTMLParser):
    """Lit une page rendue : titres, identifiants, liens, méta."""

    def __init__(self):
        super().__init__()
        self.titres, self.ids, self.liens, self.metas = [], set(), [], []
        self.canonique = self.title = ""
        self._dans_title = False
        self.balises = set()

    def handle_starttag(self, balise, attributs):
        attributs = dict(attributs)
        self.balises.add(balise)
        if re.fullmatch(r"h[1-6]", balise):
            self.titres.append(int(balise[1]))
        if "id" in attributs:
            self.ids.add(attributs["id"])
        if balise == "a" and "href" in attributs:
            self.liens.append(attributs["href"])
        if balise == "meta":
            self.metas.append(attributs)
        if balise == "link" and attributs.get("rel") == "canonical":
            self.canonique = attributs["href"]
        self._dans_title = balise == "title"

    def handle_endtag(self, balise):
        self._dans_title = False

    def handle_data(self, donnees):
        if self._dans_title:
            self.title += donnees


def _lire(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 200, adresse
    lecteur = _Lecteur()
    contenu = reponse.content.decode()
    lecteur.feed(contenu)
    return lecteur, contenu


@pytest.mark.django_db
def test_chaque_page_rendue_tient_la_liste_du_referencement(client):
    """Toutes les pages, sans compte : un seul h1, titres sans saut, titre et
    description uniques, canonique, aucun noindex, aucune italique ni tiret
    cadratin, et chaque lien interne vers une ancre qui existe."""
    pages = {}
    for page in rendu.ordre():
        adresse = rendu.adresse_de_page(page.adresse)
        pages[adresse] = _lire(client, adresse)
    titres, descriptions = set(), set()
    for adresse, (lecteur, contenu) in pages.items():
        assert lecteur.titres.count(1) == 1, adresse
        assert lecteur.titres[0] == 1, adresse
        for avant, apres in itertools.pairwise(lecteur.titres):
            assert apres <= avant + 1, adresse
        assert lecteur.title.endswith(" | Sira") and len(lecteur.title) <= 60, adresse
        titres.add(lecteur.title)
        description = next(m["content"] for m in lecteur.metas if m.get("name") == "description")
        descriptions.add(description)
        assert lecteur.canonique == f"http://testserver{adresse}", adresse
        assert not any("noindex" in (m.get("content") or "") for m in lecteur.metas), adresse
        partage = {m.get("property") or m.get("name"): m.get("content") for m in lecteur.metas}
        image = "http://testserver/static/img/partage-documentation.png"
        assert partage["og:image"] == partage["twitter:image"] == image, adresse
        assert partage["twitter:card"] == "summary_large_image", adresse
        assert not {"em", "i"} & lecteur.balises, adresse
        assert "\N{EM DASH}" not in contenu and "italic" not in contenu, adresse
        for lien in lecteur.liens:
            cible, _, ancre = lien.partition("#")
            if not cible:
                assert ancre in lecteur.ids, f"{adresse} {lien}"
            elif cible.startswith("/documentation/api"):
                assert cible in pages, f"{adresse} {lien}"
                assert not ancre or ancre in pages[cible][0].ids, f"{adresse} {lien}"
    assert len(titres) == len(descriptions) == len(pages) == 27


@pytest.mark.django_db
def test_une_page_inconnue_rend_404_et_la_vue_d_ensemble_n_a_qu_une_adresse(client):
    assert client.get("/documentation/api/nulle-part").status_code == 404
    assert client.get("/documentation/api/index").status_code == 404


@pytest.mark.django_db
def test_le_plan_du_site_et_robots_ouvrent_la_documentation_seulement(client):
    plan = client.get("/sitemap.xml")
    assert plan.status_code == 200 and plan["Content-Type"].startswith("application/xml")
    adresses = re.findall(r"<loc>([^<]+)</loc>", plan.content.decode())
    assert adresses == [
        f"http://testserver{rendu.adresse_de_page(page.adresse)}" for page in rendu.ordre()
    ]
    robots = client.get("/robots.txt").content.decode().splitlines()
    assert robots[:5] == [
        "User-agent: *",
        "Allow: /documentation/api",
        "Allow: /documentation/",
        "Allow: /sitemap.xml",
        "Disallow: /",
    ]
    assert "Sitemap: http://testserver/sitemap.xml" in robots


MODULES_DES_MOTIFS = (
    "apps.comptes.services",
    "apps.conformite.fraude",
    "apps.contacts.liste_noire",
    "apps.expediteurs.controle",
    "apps.journal.services",
)


def test_le_tableau_des_motifs_suit_les_codes_ecrits_par_le_code():
    from apps.journal import services as journal

    codes = {
        valeur
        for module in MODULES_DES_MOTIFS
        for nom, valeur in vars(importlib.import_module(module)).items()
        if nom.startswith("MOTIF_") and isinstance(valeur, str) and re.fullmatch("[A-Z_]+", valeur)
    }
    # RETENU_PAR_LE_CLIENT ne va que dans les détails de l'événement : aucun
    # message ne le porte en motif_echec.
    assert not re.search(r"motif_echec\s*=\s*MOTIF_RETENU", inspect.getsource(journal))
    assert [m.code for m in documentation.MOTIFS_ECHEC] == list(
        dict.fromkeys(m.code for m in documentation.MOTIFS_ECHEC)
    )
    assert {m.code for m in documentation.MOTIFS_ECHEC} == codes - {journal.MOTIF_RETENU}
    assert all(m.etat in Etat.values for m in documentation.MOTIFS_ECHEC)


def test_les_issues_du_bac_a_sable_suivent_les_essais():
    from apps.api import essais
    from apps.journal.services import WEBHOOK_SORTS

    issues = {}
    for chiffres, etat, delai, evenement in documentation.ISSUES_BAC_A_SABLE:
        debut, _, fin = chiffres.partition(" à ")
        for chiffre in range(int(debut), int(fin or debut) + 1):
            issues[str(chiffre)] = etat
        assert delai == (essais.DELAI_SANS_ACCUSE if etat == "SANS_ACCUSE" else essais.DELAI_ACCUSE)
        assert evenement == WEBHOOK_SORTS.get(Etat(etat)), etat
    assert issues == essais.ISSUES


def test_les_en_tetes_de_quota_du_tableau_sont_ceux_du_texte():
    for limite, restant, _, _ in documentation.EN_TETES_QUOTA:
        assert restant in documentation.QUOTAS
        assert limite == restant.replace("-Restant", "-Limite")


def _feuilles(reponse) -> set[str]:
    """Les champs feuilles d'une réponse : `a.b`, `liste[].c`."""
    feuilles = set()

    def parcourir(valeur, chemin):
        if isinstance(valeur, dict) and valeur:
            for cle, sous in valeur.items():
                parcourir(sous, f"{chemin}.{cle}" if chemin else cle)
        elif isinstance(valeur, list) and valeur:
            for sous in valeur:
                parcourir(sous, f"{chemin}[]")
        else:
            feuilles.add(chemin)

    parcourir(reponse, "")
    return feuilles


def _couvre(nom: str, chemin: str) -> bool:
    motif = re.escape(nom).replace(r"\*", r"[^.\[]+")
    return re.fullmatch(motif + r"(\..+|\[\].*)?", chemin) is not None


def _complets(noms):
    """« messages[].numero, reseau » : le second nom garde le préfixe du premier."""
    prefixe = noms[0][: noms[0].rfind(".") + 1]
    return [noms[0], *(nom if "." in nom else prefixe + nom for nom in noms[1:])]


def test_les_champs_documentes_couvrent_chaque_reponse_sans_en_inventer():
    fiches = {(f.methode, f.nom): f for f in documentation.FICHES}
    assert set(documentation.CHAMPS_REPONSE) | {("POST", "api-messages")} == {
        (page.fiche.methode, page.fiche.nom) for page in documentation.PAGES if page.fiche
    }
    tables = {
        **documentation.CHAMPS_REPONSE,
        ("POST", "api-messages"): documentation.CHAMPS_REPONSE_ENVOI,
    }
    for route, lignes in tables.items():
        feuilles = _feuilles(fiches[route].reponse)
        noms = [nom for noms, _ in lignes for nom in _complets(noms)]
        for feuille in feuilles:
            assert any(_couvre(nom, feuille) for nom in noms), f"{route} {feuille}"
        for nom in noms:
            assert any(_couvre(nom, feuille) for feuille in feuilles), f"{route} {nom}"
    assert _couvre("expediteurs[].reseaux.*.etat", "expediteurs[].reseaux.MOOV.etat")
    assert not _couvre("expediteurs[].reseaux.*.etat", "expediteurs[].reseaux.MOOV.expire_le")


def test_les_nombres_des_pages_suivent_leurs_constantes():
    from apps.comptes.services import RAFRAICHISSEMENT_USAGE
    from apps.journal.selectors import RECHERCHE_JOURS_MAX

    textes = "\n".join(t for valeur in (documentation.PAGES,) for t in _textes(valeur))
    assert RAFRAICHISSEMENT_USAGE.total_seconds() == 60
    assert "une fois par minute au plus" in textes
    assert f"plage de {RECHERCHE_JOURS_MAX} jours au plus" in textes
    assert (
        f"`limite` va de 1 à {views.LIMITE_MAXIMUM}, {views.LIMITE_PAR_DEFAUT} par défaut" in textes
    )
    assert f"limite: int = {views.LIMITE_MAXIMUM}" in inspect.getsource(
        documentation.boucle_de_pagination
    )
    assert set(documentation.ETATS_FINALS) == set(ETATS_TERMINAUX)
    # La page des états écrit leur nombre en toutes lettres.
    etats = next(page for page in documentation.PAGES if page.adresse == "etats")
    assert len(Etat.values) == 10
    assert etats.chapeau.startswith("Dix états") and etats.sections[0].titre == "Les dix états"


@pytest.fixture
def cle_essai(espaces, settings):
    from apps.backoffice.tests.test_clients import _preparer
    from apps.comptes.models import CleApi
    from apps.comptes.services import creer_cle
    from apps.telecom.models import Prefixe

    settings.SMS_PRIX_SEGMENT_PROVISOIRE = 20
    settings.SMS_NUMERO_COURT = "36000"
    espaces("worker")
    _, jeton = creer_cle(
        client=_preparer(), nom="Essais", auteur=None, environnement=CleApi.Environnement.TEST
    )
    espaces("client")
    yield jeton
    espaces("worker")
    Prefixe.objects.filter(pays="BF").delete()


@pytest.mark.django_db(transaction=True, databases=["default", "worker"])
def test_la_boucle_de_pagination_python_lit_toutes_les_pages(
    client, cle_essai, monkeypatch, capsys
):
    """L'exemple Python publié, exécuté tel quel contre la vraie route, avec
    un faux module requests branché sur le client de test."""
    from django.utils import timezone

    corps = {"messages": [{"numero": f"7000000{fin}", "texte": "Bonjour"} for fin in range(5)]}
    entetes = {"HTTP_AUTHORIZATION": f"Bearer {cle_essai}"}
    envoi = client.post(
        "/v1/messages", json.dumps(corps), content_type="application/json", **entetes
    )
    assert envoi.status_code == 202
    envoyes = {m["id"] for m in envoi.json()["messages"]}
    assert len(envoyes) == 5

    base = "https://api.exemple"
    appels = []

    class Reponse:
        def __init__(self, reponse):
            self.reponse = reponse

        def raise_for_status(self):
            assert self.reponse.status_code == 200, self.reponse.content

        def json(self):
            return self.reponse.json()

    def get(adresse, params, headers, timeout):
        assert adresse.startswith(base) and timeout
        appels.append(dict(params))
        jeton = headers["Authorization"].replace(documentation.CLE_EXEMPLE, cle_essai)
        return Reponse(client.get(adresse[len(base) :], params, HTTP_AUTHORIZATION=jeton))

    monkeypatch.setitem(sys.modules, "requests", types.SimpleNamespace(get=get))
    jour = timezone.localdate().isoformat()
    code = documentation.boucle_de_pagination(base, jour, jour, 2)["Python"]
    exec(compile(code, "boucle", "exec"), {})
    lus = [ligne.split()[0] for ligne in capsys.readouterr().out.splitlines()]
    assert sorted(lus) == sorted(envoyes) and len(appels) == 3
    assert "apres" not in appels[0] and appels[1]["apres"] != appels[2]["apres"]


@pytest.mark.django_db(transaction=True, databases=["default", "worker"])
def test_la_boucle_de_pagination_javascript_lit_toutes_les_pages(client, cle_essai, tmp_path):
    """L'exemple JavaScript publié, exécuté tel quel sous node. Son fetch est
    remplacé par un relais des vraies réponses de la route, rangées par
    paramètres de requête : un paramètre mal repassé ne trouve aucune page."""
    from urllib.parse import parse_qsl, urlencode

    from django.utils import timezone

    node = shutil.which("node")
    assert node, "node est requis pour exécuter l'exemple JavaScript publié"
    corps = {"messages": [{"numero": f"7000000{fin}", "texte": "Bonjour"} for fin in range(5)]}
    entetes = {"HTTP_AUTHORIZATION": f"Bearer {cle_essai}"}
    envoi = client.post(
        "/v1/messages", json.dumps(corps), content_type="application/json", **entetes
    )
    assert envoi.status_code == 202
    envoyes = {m["id"] for m in envoi.json()["messages"]}

    jour = timezone.localdate().isoformat()
    parametres = {"debut": jour, "fin": jour, "limite": "2"}
    pages = {}
    while True:
        cle = urlencode(sorted(parametres.items()))
        page = client.get("/v1/messages", parametres, **entetes).json()
        pages[cle] = page
        if not page["a_suivre"]:
            break
        parametres["apres"] = page["suivant"]
    assert len(pages) == 3

    base = "https://api.exemple"
    code = documentation.boucle_de_pagination(base, jour, jour, 2)["JavaScript"]
    harnais = f"""
const pages = {json.dumps(pages)};
const demandes = [];
globalThis.fetch = async (adresse, options) => {{
  if (!adresse.startsWith("{base}/v1/messages?")) throw new Error("adresse " + adresse);
  const jeton = options.headers.Authorization;
  if (jeton !== "Bearer {documentation.CLE_EXEMPLE}") throw new Error("cle");
  const requete = new URLSearchParams(adresse.split("?")[1]);
  const cle = new URLSearchParams([...requete.entries()].sort()).toString();
  demandes.push(cle);
  const page = pages[cle];
  if (!page) throw new Error("page inconnue " + cle);
  return {{ ok: true, json: async () => page }};
}};
{code}
console.error(JSON.stringify(demandes));
"""
    script = tmp_path / "pagination.mjs"
    script.write_text(harnais, encoding="utf-8")
    sortie = subprocess.run(
        [node, str(script)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    lus = [ligne.split()[0] for ligne in sortie.stdout.splitlines()]
    assert sorted(lus) == sorted(envoyes)
    demandes = json.loads(sortie.stderr)
    assert [dict(parse_qsl(d)) for d in demandes] == [dict(parse_qsl(c)) for c in pages]


def test_les_exemples_d_encodage_couvrent_gsm_ucs2_et_l_extension():
    analyses = dict(documentation.exemples_d_encodage())
    assert {a.encodage for a in analyses.values()} == {"GSM7", "UCS2"}
    # Le troisième texte reste en GSM, mais son euro compte double.
    total = documentation.EXEMPLES_ENCODAGE[2]
    assert analyses[total].encodage == "GSM7" and analyses[total].unites == len(total) + 1
    assert "€" in documentation.EXTENSION_GSM and "\f" not in documentation.EXTENSION_GSM


def test_le_journal_des_modifications_ne_publie_que_les_lignes_datees():
    texte = (RACINE / "docs/api/journal-des-modifications.md").read_text(encoding="utf-8")
    lignes = documentation.lignes_datees(texte)
    assert len(lignes) >= 2
    entete, *datees = lignes
    assert entete[0].lower().startswith("date")
    for ligne in datees:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", ligne[0]), ligne
        assert len(ligne) == len(entete)
    essai = "| Date | Changement |\n|---|---|\n| à venir | x |\n| 2026-11-01 | y |\n"
    assert documentation.lignes_datees(essai) == [["Date", "Changement"], ["2026-11-01", "y"]]
