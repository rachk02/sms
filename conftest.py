"""Configuration commune des tests.

Django crée la base de test par la connexion `default`, qui est ici le rôle
applicatif : il n'a ni le droit de créer une base ni celui de posséder des
tables, et c'est voulu. La base de test est donc créée et migrée par la
connexion `proprietaire`, comme en exploitation, puis `default` et `worker` y
sont raccrochées avec leurs propres rôles.
"""

import pytest
from django.db import connections
from django.test.utils import setup_databases, teardown_databases

RACCROCHEES = ("default", "worker", "backoffice")


@pytest.fixture(scope="session")
def django_db_setup(request, django_test_environment, django_db_blocker):
    verbosite = request.config.option.verbose
    with django_db_blocker.unblock():
        configuration = setup_databases(
            verbosity=verbosite,
            interactive=False,
            aliases={"proprietaire"},
            serialized_aliases=set(),
        )
        nom = connections["proprietaire"].settings_dict["NAME"]
        for alias in RACCROCHEES:
            if alias in connections:
                connections[alias].close()
                connections[alias].settings_dict["NAME"] = nom
        # Toutes les connexions mènent à la même base : elles sont déclarées
        # miroirs de `default`. Django ne vide alors la base qu'une fois à la
        # fin d'un test transactionnel, au lieu d'une fois par connexion
        # déclarée (environ 3 s chacune). Chaque connexion garde son rôle, et
        # les transactions des tests simples les couvrent toutes, miroirs
        # compris.
        for alias in (*RACCROCHEES, "proprietaire"):
            if alias != "default" and alias in connections:
                connections[alias].settings_dict["TEST"]["MIRROR"] = "default"
    yield
    with django_db_blocker.unblock():
        for alias in RACCROCHEES:
            if alias in connections:
                connections[alias].close()
        teardown_databases(configuration, verbosity=verbosite)


def _en_tant_que(alias):
    """Le temps d'un test, la connexion `default` prend le rôle d'une autre
    connexion, comme dans le processus qui la reçoit par défaut."""
    reglages = connections["default"].settings_dict
    avant = reglages["USER"], reglages["PASSWORD"]
    autre = connections[alias].settings_dict
    connections["default"].close()
    reglages["USER"], reglages["PASSWORD"] = autre["USER"], autre["PASSWORD"]
    yield
    connections["default"].close()
    reglages["USER"], reglages["PASSWORD"] = avant


@pytest.fixture
def en_tant_que_worker(transactional_db):
    """Rôle des workers, comme dans un processus lancé par `workers.base.lancer`."""
    yield from _en_tant_que("worker")


@pytest.fixture
def en_tant_que_backoffice(transactional_db, settings):
    """Rôle et espace du back-office des agents EL-IMMEKA."""
    from django.urls import clear_url_caches

    settings.ESPACE = "backoffice"
    import importlib

    import config.urls

    importlib.reload(config.urls)
    clear_url_caches()
    yield from _en_tant_que("backoffice")
    settings.ESPACE = "client"
    importlib.reload(config.urls)
    clear_url_caches()


@pytest.fixture
def espaces(transactional_db, settings):
    """Passer d'un espace à l'autre dans un même test : « client » (portail,
    rôle applicatif) ou « backoffice » (administration, rôle du back-office).
    Rend une fonction qui bascule l'espace, ses routes et le rôle de `default`."""
    import importlib

    from django.urls import clear_url_caches

    import config.urls

    reglages = connections["default"].settings_dict
    origine = reglages["USER"], reglages["PASSWORD"]
    roles = {
        "client": origine,
        "backoffice": (
            connections["backoffice"].settings_dict["USER"],
            connections["backoffice"].settings_dict["PASSWORD"],
        ),
        # Pas un espace servi : le rôle d'un worker, avec les routes du portail.
        "worker": (
            connections["worker"].settings_dict["USER"],
            connections["worker"].settings_dict["PASSWORD"],
        ),
    }

    def basculer(espace):
        connections["default"].close()
        reglages["USER"], reglages["PASSWORD"] = roles[espace]
        settings.ESPACE = "backoffice" if espace == "backoffice" else "client"
        importlib.reload(config.urls)
        clear_url_caches()

    yield basculer
    basculer("client")


@pytest.fixture
def livrer_courriels(request):
    """Rend une fonction qui envoie les courriels en attente, comme le worker
    webhook (`apps.core.courriels.expedier`), et renvoie leur nombre : un
    courriel ne part plus à la validation de la transaction, il attend son
    worker dans `core_courriel`. La table ne se lit que par un rôle qui
    contourne le cloisonnement : la connexion `worker` si le test la déclare,
    sinon `backoffice`, sinon `default` quand le test lui a donné l'un de ces
    rôles. Le test doit être transactionnel : ces connexions ne voient que ce
    qui est validé."""
    from apps.core import courriels
    from apps.core.models import Courriel

    marque = request.node.get_closest_marker("django_db")
    declarees = set((marque.kwargs.get("databases") if marque else None) or ["default"])
    alias = next(a for a in ("worker", "backoffice", "default") if a in declarees)

    def livrer(using: str = alias) -> int:
        en_attente = list(
            Courriel.objects.using(using)
            .filter(etat=Courriel.Etat.EN_ATTENTE)
            .order_by("cree_le", "id")
            .values_list("id", flat=True)
        )
        return sum(courriels.expedier(courriel_id, using=using) for courriel_id in en_attente)

    return livrer


@pytest.fixture(autouse=True)
def fenetre_toujours_ouverte(request, monkeypatch):
    """La fenêtre légale (T-72) dépend de l'heure et du jour : sans ce réglage,
    une campagne marketing testée la nuit ou le dimanche attendrait l'ouverture.
    Un test marqué `fenetre_reelle` lit la vraie fenêtre."""
    if request.node.get_closest_marker("fenetre_reelle"):
        return
    from apps.conformite import fenetre

    monkeypatch.setattr(fenetre, "ouverte", lambda instant, pays="BF": True)
    monkeypatch.setattr(fenetre, "prochaine_ouverture", lambda instant, pays="BF": instant)


@pytest.fixture(autouse=True)
def freinage_ip_vide(request):
    """Tous les tests se connectent depuis 127.0.0.1 : sans remise à zéro, les
    échecs de connexion s'additionneraient d'un test à l'autre jusqu'au
    freinage par adresse (A3). Seuls les tests qui passent par le client de
    test sont concernés."""
    if "client" not in request.fixturenames:
        return
    from apps.comptes.authentification import _cle_ip
    from apps.core.redis import client_redis

    client_redis().delete(_cle_ip("127.0.0.1"))


@pytest.fixture(autouse=True)
def repli_vide():
    """Les compteurs de repli et le coupe-circuit de Redis (A1) vivent dans la
    mémoire du processus : un test qui éteint Redis ne doit pas laisser les
    suivants compter en mémoire."""
    from apps.core import repli

    repli.vider()
    yield
    repli.vider()
