"""Image de l'application : réglages portés par le Dockerfile."""

import re
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parent.parent / "Dockerfile"


def _options_du_resolveur():
    texte = DOCKERFILE.read_text(encoding="utf-8")
    trouve = re.findall(r'^ENV RES_OPTIONS="([^"]*)"$', texte, flags=re.MULTILINE)
    assert len(trouve) == 1, "RES_OPTIONS doit être posé une fois, sur sa propre ligne"
    return trouve[0].split()


def test_le_resolveur_dns_de_l_image_est_borne_a_deux_essais_de_deux_secondes():
    # Décision A10 : sans ces options, un résolveur lent retient un worker de
    # webhooks au-delà de l'échéance de sa livraison.
    assert sorted(_options_du_resolveur()) == ["attempts:2", "timeout:2"]
