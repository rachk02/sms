"""Client Redis partagé. Redis est un cache : il ne détient rien d'unique.

Connexion et lecture sont bornées (`REDIS_DELAI_S`, deux secondes par défaut) :
un Redis qui ne répond plus lève une erreur au lieu de bloquer la requête, ce
qui laisse aux quotas le temps de passer sur leurs compteurs de repli
(décision A1 du 9 novembre 2026). Aucune commande bloquante n'est employée.

Coupe-circuit commun au processus : après un échec, Redis est laissé de côté
cinq secondes (`en_pause`). Les quotas comptent alors en mémoire
(`apps.core.repli`), la corrélation lit la base, les écritures tolérées sont
omises : un Redis muet ne coûte plus deux secondes à chaque appel, mais une
fois toutes les cinq secondes.
"""

import logging
import threading
import time
from functools import cache

import redis
from django.conf import settings

journal = logging.getLogger(__name__)

PAUSE_APRES_ECHEC_S = 5
_dernier_echec = float("-inf")
_verrou = threading.Lock()


def en_pause() -> bool:
    """Vrai dans les cinq secondes qui suivent un échec de Redis."""
    return time.monotonic() - _dernier_echec < PAUSE_APRES_ECHEC_S


def signaler_echec() -> None:
    global _dernier_echec
    with _verrou:
        _dernier_echec = time.monotonic()


def rearmer() -> None:
    """Oublie le dernier échec, pour les tests."""
    global _dernier_echec
    with _verrou:
        _dernier_echec = float("-inf")


@cache
def client_redis() -> redis.Redis:
    delai = settings.REDIS_DELAI_S
    return redis.Redis.from_url(
        settings.REDIS_URL, socket_connect_timeout=delai, socket_timeout=delai
    )


def tolerer(operation, description: str) -> bool:
    """Exécute une écriture Redis qui n'est qu'un accélérateur ou une mesure,
    après la validation d'une transaction : si Redis ne répond pas, l'erreur est
    journalisée et la suite continue. Rend vrai si l'écriture a eu lieu. Sans
    cela, la panne remonterait après la validation et ferait rejouer un travail
    déjà fait (correctif du 26 novembre 2026, corrélation des accusés).
    Pendant la pause du coupe-circuit, l'écriture est omise sans appel."""
    if en_pause():
        journal.warning("Redis en pause après un échec, écriture omise (%s).", description)
        return False
    try:
        operation()
    except redis.RedisError as erreur:
        signaler_echec()
        journal.error("Redis indisponible, écriture omise (%s) : %s", description, erreur)
        return False
    return True
