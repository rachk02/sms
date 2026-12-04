"""Rendu des pages de la documentation (`documentation.PAGES`).

Le contenu vient de `documentation.py` ; ce module le met en forme pour les
gabarits de `templates/api/documentation/` : le code et les renvois écrits
dans les textes, la coloration des exemples, le menu, les pages voisines et
l'index de recherche. Il ne décide rien du contenu.

Dans un texte, `nom` s'écrit en code et [texte](page#ancre) renvoie à une
autre page de la documentation ; « {base} » devient l'adresse de l'API.
"""

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.urls import reverse
from django.utils.safestring import SafeString, mark_safe

from . import documentation as doc

# Un renvoi : [texte](page) ou [texte](page#ancre).
RENVOI = re.compile(r"\[([^\]]+)\]\(([a-z0-9-]+)(?:#([\w-]+))?\)")
CODE = re.compile(r"`([^`]+)`")
JETON = re.compile(f"{RENVOI.pattern}|{CODE.pattern}")


def adresse_de_page(adresse: str, ancre: str = "") -> str:
    url = (
        reverse("api-documentation")
        if adresse == "index"
        else reverse("api-documentation-page", args=[adresse])
    )
    return f"{url}#{ancre}" if ancre else url


def _code(brut: str, coupable: bool = False) -> str:
    """Un nom court sans espace (en-tête, code, état) ne se coupe pas, même à
    un tiret ; une valeur longue garde sa coupure, sans quoi elle déborderait
    sur mobile. Dans le tableau des motifs, un code long se coupe après chaque
    « _ », et là seulement."""
    echappe = html.escape(brut)
    if len(brut) <= 24 and not any(c.isspace() for c in brut):
        return f'<code class="insecable">{echappe}</code>'
    if coupable and not any(c.isspace() for c in brut):
        return '<code class="coupable">' + echappe.replace("_", "_<wbr>") + "</code>"
    return f"<code>{echappe}</code>"


def en_ligne(texte: str, base: str = "", coupable: bool = False) -> SafeString:
    """Un texte de la documentation : échappé, `noms` en code, renvois en liens."""
    texte = texte.replace("{base}", base)
    sortie, fin = [], 0
    for jeton in JETON.finditer(texte):
        sortie.append(html.escape(texte[fin : jeton.start()]))
        libelle, page, ancre, code = jeton.groups()
        if code is not None:
            sortie.append(_code(code, coupable))
        else:
            lien = html.escape(adresse_de_page(page, ancre or ""))
            sortie.append(f'<a href="{lien}">{en_ligne(libelle, base)}</a>')
        fin = jeton.end()
    sortie.append(html.escape(texte[fin:]))
    return mark_safe("".join(sortie))


# Coloration sans bibliothèque, calculée au serveur. Classes : c commentaire,
# s chaîne, k mot-clé, n nombre, v variable, a option, p propriété JSON.
CHAINES = r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''
NOMBRE = r"\b\d[\d_.]*\b"


def _mots(liste: str) -> str:
    return r"\b(?:" + "|".join(liste.split()) + r")\b"


REGLES = {
    "sh": [
        ("c", r"#.*"),
        ("s", CHAINES),
        ("k", r"^\s*(?:curl|openssl|printf|cat)\b|\bcurl\b|\bopenssl\b"),
        ("a", r"(?<=\s)-{1,2}[A-Za-z][\w-]*"),
        ("v", r"\$\w+"),
    ],
    "php": [
        ("c", r"//.*|#.*"),
        ("s", CHAINES),
        ("v", r"\$\w+"),
        ("k", _mots("function return if foreach as true false echo string bool int count explode")),
        ("n", NOMBRE),
    ],
    "py": [
        ("c", r"#.*"),
        ("s", r'[rbfu]?(?:"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\')'),
        ("k", _mots("import from def return try except if not and or in None True False print")),
        ("n", NOMBRE),
    ],
    "js": [
        ("c", r"//.*"),
        ("s", CHAINES + r"|`(?:[^`\\]|\\.)*`"),
        ("k", _mots("import from const let await function return if for of true false null new")),
        ("n", NOMBRE),
    ],
    "json": [
        ("p", r'"(?:[^"\\\n]|\\.)*"(?=\s*:)'),
        ("s", CHAINES),
        ("k", _mots("true false null")),
        ("n", r"-?\b\d[\d.]*\b"),
    ],
}
MOTIFS = {
    langage: (
        [classe for classe, _ in regles],
        re.compile("|".join(f"({m})" for _, m in regles), re.M),
    )
    for langage, regles in REGLES.items()
}
LANGAGES = {"cURL": "sh", "Shell": "sh", "PHP": "php", "Python": "py", "JavaScript": "js"}


def colorer(code: str, langage: str) -> SafeString:
    classes, motif = MOTIFS[langage]
    sortie, fin = [], 0
    for trouve in motif.finditer(code):
        rang = next(k for k, groupe in enumerate(trouve.groups()) if groupe is not None)
        sortie.append(html.escape(code[fin : trouve.start()]))
        sortie.append(f'<span class="{classes[rang]}">{html.escape(trouve.group(0))}</span>')
        fin = trouve.end()
    sortie.append(html.escape(code[fin:]))
    return mark_safe("".join(sortie))


@dataclass
class Code:
    titre: str
    html: SafeString


@dataclass
class Onglet:
    ident: str
    langage: str
    libelle: str
    code: Code


class Rendu:
    """Le rendu d'une page : numérote les groupes d'onglets dans l'ordre de la
    page, comme les maquettes, pour des identifiants uniques et stables."""

    def __init__(self, base: str):
        self.base = base
        self.onglets = 0

    def code(self, code: str, langage: str, titre: str) -> Code:
        return Code(titre, colorer(code, langage))

    def json(self, valeur: dict, titre: str) -> Code:
        return self.code(json.dumps(valeur, ensure_ascii=False, indent=2), "json", titre)

    def exemples(self, bloc: doc.Exemples) -> dict:
        if bloc.fiche:
            exemples = doc.exemples(bloc.fiche, self.base)
        elif bloc.source == "pagination":
            exemples = doc.boucle_de_pagination(self.base)
        elif bloc.source == "verification":
            exemples = doc.VERIFICATION_SIGNATURE
        elif bloc.source == "openapi":
            code = f"curl {self.base}/v1/openapi.json"
            return {"type": "code", "code": self.code(code, "sh", "Requête, cURL")}
        else:
            raise ValueError(bloc.source)
        self.onglets += 1
        groupe = f"o{self.onglets}"
        return {
            "type": "onglets",
            "onglets": [
                Onglet(
                    f"{groupe}-{LANGAGES[nom]}",
                    LANGAGES[nom],
                    nom,
                    self.code(code, LANGAGES[nom], f"{bloc.titre}, {nom}"),
                )
                for nom, code in exemples.items()
            ],
        }

    def tableau(self, bloc: doc.Tableau) -> dict:
        coupable = "motifs" in bloc.classe
        lignes = [
            {
                "ancre": bloc.ancres[rang] if bloc.ancres else "",
                "cellules": [
                    (entete, en_ligne(cellule, self.base, coupable))
                    for entete, cellule in zip(bloc.entetes, ligne, strict=True)
                ],
            }
            for rang, ligne in enumerate(bloc.lignes)
        ]
        return {"type": "tableau", "classe": bloc.classe, "entetes": bloc.entetes, "lignes": lignes}

    def bloc(self, bloc) -> dict:
        if isinstance(bloc, str):
            return {"type": "paragraphe", "html": en_ligne(bloc, self.base)}
        if isinstance(bloc, doc.Note):
            return {"type": "note", "html": en_ligne(bloc.texte, self.base)}
        if isinstance(bloc, doc.Liste):
            return {"type": "liste", "items": [en_ligne(i, self.base) for i in bloc.items]}
        if isinstance(bloc, doc.Tableau):
            return self.tableau(bloc)
        if isinstance(bloc, doc.TableauMarkdown):
            texte = (Path(settings.BASE_DIR) / bloc.fichier).read_text(encoding="utf-8")
            entete, *lignes = doc.lignes_de_tableau(texte, bloc.rang, bloc.datees)
            return self.tableau(doc.Tableau(tuple(entete), tuple(tuple(ligne) for ligne in lignes)))
        if isinstance(bloc, doc.Exemples):
            return self.exemples(bloc)
        if isinstance(bloc, doc.Json):
            return {"type": "code", "code": self.json(bloc.valeur, bloc.titre)}
        if isinstance(bloc, doc.Routes):
            return self.tableau(
                doc.Tableau(
                    ("Méthode", "Chemin", "Ce que fait la route"),
                    tuple(
                        (
                            fiche.methode,
                            f"[`{doc.chemin(fiche)}`]({PAGE_DE_ROUTE[fiche.methode, fiche.nom]})",
                            fiche.resume,
                        )
                        for fiche in doc.FICHES
                    ),
                )
            ) | {"methodes": True}
        if isinstance(bloc, doc.Definitions):
            return {"type": "definitions", "termes": doc.GLOSSAIRE}
        raise TypeError(type(bloc))


PAGE_DE_ROUTE = {
    (page.fiche.methode, page.fiche.nom): page.adresse for page in doc.PAGES if page.fiche
}


def _libelle(page: doc.Page) -> str:
    """Le libellé du menu : une route s'y nomme par sa méthode et son chemin,
    calculés au rendu (les routes ne se lisent pas à l'import)."""
    if page.fiche:
        # Le menu abrège le paramètre de chemin, comme les maquettes : {id}.
        chemin = re.sub(r"\{\w+\}", "{id}", doc.chemin(page.fiche))
        return f"{page.fiche.methode} {chemin}"
    return page.titre


def plan():
    """Le menu : chaque rubrique et ses pages, dans l'ordre de `PLAN`."""
    return [
        (rubrique, [doc.PAGES_PAR_ADRESSE[adresse] for adresse in adresses])
        for rubrique, adresses in doc.PLAN
    ]


def ordre() -> list[doc.Page]:
    return [page for _, pages in plan() for page in pages]


def voisins(page: doc.Page):
    pages = ordre()
    rang = pages.index(page)
    precedente = pages[rang - 1] if rang > 0 else None
    suivante = pages[rang + 1] if rang + 1 < len(pages) else None
    return precedente, suivante


def index_de_recherche() -> SafeString:
    """Index intégré à chaque page : pages, sections et termes du glossaire."""
    entrees = []
    for rubrique, pages in plan():
        for page in pages:
            url = adresse_de_page(page.adresse)
            entrees.append({"t": _libelle(page), "p": rubrique, "u": url, "n": 1})
            for section in page.sections:
                entrees.append(
                    {"t": section.titre, "p": _libelle(page), "u": f"{url}#{section.ancre}", "n": 2}
                )
    for terme in doc.GLOSSAIRE:
        url = adresse_de_page("index", terme.ancre)
        entrees.append({"t": terme.terme, "p": "Glossaire", "u": url, "n": 3})
    return mark_safe(json.dumps(entrees, ensure_ascii=False).replace("</", "<\\/"))


def contexte(page: doc.Page, base: str) -> dict:
    rendu = Rendu(base)
    marge_de_page = [rendu.bloc(bloc) for bloc in page.marge]
    sections = [
        {
            "ancre": section.ancre,
            "titre": section.titre,
            "blocs": [rendu.bloc(bloc) for bloc in section.blocs],
            "marge": [rendu.bloc(bloc) for bloc in section.marge],
        }
        for section in page.sections
    ]
    appel = description = ""
    if page.fiche:
        appel = f"{base}{doc.chemin(page.fiche)}"
        description = en_ligne(page.fiche.description, base)
    precedente, suivante = voisins(page)
    return {
        "page": page,
        "titre_document": doc.TITRES_DE_DOCUMENT[page.adresse],
        "libelle": _libelle(page),
        "sections": sections,
        "marge": marge_de_page,
        "appel": appel,
        "description": description,
        "plan": [
            (rubrique, [(p, _libelle(p), adresse_de_page(p.adresse)) for p in pages])
            for rubrique, pages in plan()
        ],
        "precedente": precedente and (_libelle(precedente), adresse_de_page(precedente.adresse)),
        "suivante": suivante and (_libelle(suivante), adresse_de_page(suivante.adresse)),
        "index_recherche": index_de_recherche(),
        "version": doc.VERSION,
        "titre_api": doc.TITRE,
    }
