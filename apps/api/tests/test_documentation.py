"""Documentation de l'API issue du code (T-110).

La documentation ne peut pas diverger du code : chaque route publique a sa
fiche et chaque fiche sa route, avec les méthodes de la vue ; chaque code
d'erreur rendu par le code est documenté, et aucun code documenté n'est
inventé ; le texte d'en-tête est celui de la politique de version. Chaque
route porte un exemple complet dans les quatre langages.
"""

import inspect
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from django.utils.html import escape

from apps.api import auth, documentation, views
from apps.api.models import PointReception
from apps.campagnes import services as campagnes
from apps.core.etats import Etat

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
    page = client.get("/documentation/api")
    assert page.status_code == 200
    contenu = page.content.decode()
    for fiche in documentation.FICHES:
        assert documentation.chemin(fiche) in contenu
    for code in documentation.ERREURS:
        assert code in contenu
    # Le parcours du premier envoi vient juste après les règles de version,
    # avant la référence des routes ; le tableau de dépannage est publié.
    regles = contenu.index("À lire avant d'écrire une ligne")
    guide = contenu.index('id="premier-envoi"')
    assert regles < guide < contenu.index('id="post-api-messages"')
    for etape in documentation.PARCOURS:
        assert escape(etape.titre) in contenu
    assert 'id="depannage"' in contenu
    for symptome in documentation.DEPANNAGE:
        assert escape(documentation.ligne_de_depannage(symptome)[1]) in contenu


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


def test_le_vecteur_de_signature_publie_est_celui_de_la_plateforme():
    from apps.api import webhooks

    vecteur = documentation.VECTEUR_SIGNATURE
    corps = vecteur["corps"].encode()
    assert vecteur["entete"] == webhooks.signer(vecteur["secret"], corps, vecteur["t"])
    assert webhooks.verifier_signature(
        vecteur["secret"], corps, vecteur["entete"], maintenant=vecteur["t"]
    )


def _entetes_abimes(vecteur):
    empreinte = vecteur["entete"].split("v1=", 1)[1]
    return [
        "",
        "t=abc,v1=" + empreinte,
        f"t={vecteur['t']}",
        f"t={vecteur['t']},v1=" + "é" * len(empreinte),
        f"t={vecteur['t']},v1=" + empreinte[:-1],
    ]


def test_l_exemple_python_de_verification_suit_le_vecteur_et_ne_leve_jamais(monkeypatch):
    import time

    vecteur = documentation.VECTEUR_SIGNATURE
    publie = {}
    exec(documentation.VERIFICATION_SIGNATURE["Python"], publie)
    valide = publie["signature_valide"]
    monkeypatch.setattr(time, "time", lambda: vecteur["t"] + 10)
    corps = vecteur["corps"].encode()
    assert valide(vecteur["secret"], corps, vecteur["entete"])
    assert not valide(vecteur["secret"], corps + b"\n", vecteur["entete"])
    for entete in _entetes_abimes(vecteur):
        assert not valide(vecteur["secret"], corps, entete), entete
    monkeypatch.setattr(time, "time", lambda: vecteur["t"] + 301)
    assert not valide(vecteur["secret"], corps, vecteur["entete"])


def test_l_exemple_javascript_de_verification_suit_le_vecteur_et_ne_leve_jamais(tmp_path):
    node = shutil.which("node")
    assert node, "node est requis pour exécuter l'exemple JavaScript publié"
    vecteur = documentation.VECTEUR_SIGNATURE
    harnais = (
        documentation.VERIFICATION_SIGNATURE["JavaScript"]
        + f"""
Date.now = () => ({vecteur["t"]} + 10) * 1000;
const v = JSON.parse(process.argv[2]);
const corps = Buffer.from(v.corps, "utf8");
const sorties = [signatureValide(v.secret, corps, v.entete)];
sorties.push(signatureValide(v.secret, Buffer.concat([corps, Buffer.from("\\n")]), v.entete));
for (const entete of v.abimes) sorties.push(signatureValide(v.secret, corps, entete));
console.log(JSON.stringify(sorties));
"""
    )
    script = tmp_path / "verification.mjs"
    script.write_text(harnais, encoding="utf-8")
    donnees = json.dumps({**vecteur, "abimes": _entetes_abimes(vecteur)}, ensure_ascii=False)
    sortie = subprocess.run(
        [node, str(script), donnees], capture_output=True, text=True, encoding="utf-8", check=True
    )
    resultats = json.loads(sortie.stdout)
    assert resultats[0] is True
    assert resultats[1:] == [False] * (len(resultats) - 1)


def test_la_prose_nomme_le_corps_brut_dans_chaque_exemple():
    assert "octets du corps tels que reçus" in documentation.WEBHOOKS
    attendus = {
        "Python": "request.body",
        "PHP": "php://input",
        "JavaScript": "express.raw",
        "cURL": "octets reçus",
    }
    for langage, indice in attendus.items():
        assert indice in documentation.VERIFICATION_SIGNATURE[langage], langage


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
