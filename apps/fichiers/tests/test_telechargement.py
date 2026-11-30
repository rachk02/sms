"""A6 : une pièce déposée par un client et ouverte par un agent se télécharge, elle
ne s'affiche pas dans le navigateur. Sans stockage : le lien se signe en local."""

import re
from datetime import timedelta
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from minio import Minio

from apps.fichiers import services
from apps.fichiers.models import Fichier


@pytest.fixture(autouse=True)
def stockage_local(monkeypatch):
    """Un client MinIO qui signe sans réseau : la région est donnée."""
    local = Minio(
        "minio.test:9000", access_key="essai", secret_key="essai-secret", region="us-east-1"
    )
    monkeypatch.setattr(services, "_stockage", lambda: local)


def _fichier(nom, chemin="clients/c/piece/9f.pdf"):
    return Fichier(chemin=chemin, nom_origine=nom, type_mime="application/pdf")


def _en_tete(nom, **options):
    return services.en_tete_de_telechargement(_fichier(nom, **options))


@pytest.mark.parametrize(
    ("nom", "attendu"),
    [
        ("rccm.pdf", "attachment; filename=\"rccm.pdf\"; filename*=UTF-8''rccm.pdf"),
        (
            "rccm de l'entreprise.pdf",
            'attachment; filename="rccm de l\'entreprise.pdf"; '
            "filename*=UTF-8''rccm%20de%20l%27entreprise.pdf",
        ),
        (
            "Pièce d'identité é.pdf",
            'attachment; filename="Piece d\'identite e.pdf"; '
            "filename*=UTF-8''Pi%C3%A8ce%20d%27identit%C3%A9%20%C3%A9.pdf",
        ),
    ],
)
def test_le_nom_est_donne_en_ascii_et_en_utf8_encode(nom, attendu):
    assert _en_tete(nom) == attendu


def test_les_guillemets_et_la_barre_oblique_inverse_ne_sortent_pas_de_leur_valeur():
    en_tete = _en_tete(r'a"b\c;d%e.pdf')
    ascii_ = re.search(r'filename="([^"]*)"', en_tete)
    # Une seule paire de guillemets autour du nom, rien d'autre qui ressemble à un
    # paramètre : le nom ASCII ne contient ni guillemet, ni barre, ni point-virgule.
    assert ascii_.group(1) == "a_b_c_d_e.pdf"
    assert en_tete.count('"') == 2
    assert unquote(en_tete.split("filename*=UTF-8''", 1)[1]) == 'a"b_c;d%e.pdf'


@pytest.mark.parametrize(
    "nom",
    [
        "a\r\nSet-Cookie: session=vole\r\n.pdf",
        "a\nb.pdf",
        "a\rb.pdf",
        "a\x00b.pdf",
        "a\x1bb.pdf",
        "a\x7fb.pdf",
        "a b.pdf",  # séparateur de ligne
        "a‮b.pdf",  # inversion du sens d'écriture
        "a​b.pdf",  # espace de largeur nulle
    ],
)
def test_aucun_caractere_de_controle_ne_passe_dans_l_en_tete(nom):
    en_tete = _en_tete(nom)
    assert en_tete.isprintable() and "\r" not in en_tete and "\n" not in en_tete
    assert en_tete.startswith("attachment; filename=")
    # Le nom décodé n'en porte pas non plus.
    decode = unquote(en_tete.split("filename*=UTF-8''", 1)[1])
    assert decode.isprintable()


def test_une_injection_d_en_tete_reste_dans_le_nom():
    en_tete = _en_tete("x.pdf\r\nContent-Type: text/html\r\n\r\n<script>alert(1)</script>")
    assert "\r" not in en_tete and "\n" not in en_tete
    assert en_tete.startswith("attachment; filename=")


@pytest.mark.parametrize(
    ("nom", "extension", "attendu"),
    [
        ("page.html", "pdf", "page.html.pdf"),  # le type reconnu fait foi, pas le nom
        ("page.svg", "png", "page.svg.png"),
        ("sans-extension", "pdf", "sans-extension.pdf"),
        ("SCAN.PDF", "pdf", "SCAN.PDF"),
        ("photo.jpeg", "jpg", "photo.jpeg"),
        ("photo.JPG", "jpg", "photo.JPG"),
        ("photo.png", "jpg", "photo.png.jpg"),
        ("", "pdf", "piece.pdf"),
        ("   ", "pdf", "piece.pdf"),
        ("...", "png", "piece.png"),
        (".pdf", "pdf", "pdf.pdf"),
        ("../../etc/passwd", "pdf", "_.._etc_passwd.pdf"),
        (r"..\..\windows\system32", "pdf", "_.._windows_system32.pdf"),
        ("a\nb", "pdf", "a_b.pdf"),
    ],
)
def test_le_nom_garde_l_extension_du_type_reconnu(nom, extension, attendu):
    fichier = _fichier(nom, chemin=f"clients/c/piece/9f.{extension}")
    assert services._nom_de_telechargement(fichier) == attendu


def test_un_nom_absent_donne_un_nom_neutre():
    fichier = Fichier(chemin="clients/c/piece/9f.pdf", nom_origine="", type_mime="application/pdf")
    assert services._nom_de_telechargement(fichier) == "piece.pdf"


def test_un_nom_tout_en_caracteres_non_ascii_garde_un_nom_de_repli():
    en_tete = _en_tete("文件.pdf")
    assert en_tete.startswith('attachment; filename="piece.pdf"; ')
    assert en_tete.endswith("%E6%96%87%E4%BB%B6.pdf")


def test_le_lien_de_telechargement_porte_l_en_tete_dans_la_signature():
    fichier = _fichier("rccm é.pdf")
    adresse = services.lien(fichier, telechargement=True)
    requete = parse_qs(urlsplit(adresse).query)
    assert requete["response-content-disposition"] == [services.en_tete_de_telechargement(fichier)]
    # Signé : le paramètre fait partie de ce que la signature couvre, donc le retirer ou
    # le changer rend le lien invalide côté stockage.
    assert "X-Amz-Signature" in requete and requete["X-Amz-Expires"] == ["900"]


def test_le_lien_ordinaire_ne_change_pas():
    """L'export de contacts et les autres appelants gardent leur comportement."""
    fichier = _fichier("export.csv", chemin="clients/c/export/9f.csv")
    sans = services.lien(fichier)
    assert "response-content-disposition" not in sans
    assert services.lien(fichier, timedelta(minutes=5)) == services.lien(
        fichier, duree=timedelta(minutes=5), telechargement=False
    )
    assert "X-Amz-Expires=300" in services.lien(fichier, timedelta(minutes=5))
