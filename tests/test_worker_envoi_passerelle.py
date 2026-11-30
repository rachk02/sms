"""La passerelle gardée par le worker d'envoi ne reste pas tombée (relecture E).

Sans base : le connecteur n'est pas enregistré, l'API de Jasmin est un port
où personne n'écoute.
"""

import socket
import uuid

import pytest
from django.utils import timezone

from apps.telecom.jasmin import Jasmin
from apps.telecom.models import Connecteur, Operateur
from apps.telecom.passerelles import PasserelleIndisponible, Soumission
from workers.envoi import WorkerEnvoi


def _port_libre() -> int:
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        return prise.getsockname()[1]


def test_une_api_injoignable_n_arrete_pas_les_soumissions_suivantes(settings):
    settings.JASMIN_HTTP_URL = f"http://127.0.0.1:{_port_libre()}"
    connecteur = Connecteur(
        id=uuid.uuid7(),
        nom="jasmin",
        operateur=Operateur.ORANGE,
        type=Connecteur.Type.SMPP,
        modifie_le=timezone.now(),
    )
    worker = WorkerEnvoi(files=[])
    tombee = worker._passerelle(connecteur)
    assert isinstance(tombee, Jasmin)
    with pytest.raises(PasserelleIndisponible, match="injoignable"):
        tombee.soumettre(Soumission("+22670123456", "x", "E"))
    assert not tombee.disponible

    # Même version du connecteur : la passerelle est refaite et retentera l'appel.
    reprise = worker._passerelle(connecteur)
    assert reprise is not tombee and reprise.disponible
    assert worker._passerelle(connecteur) is reprise
