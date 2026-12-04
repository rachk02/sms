"""Recherche (T-93) et export (T-89) du journal d'envois par le client lui-même.

La période est obligatoire et bornée : jamais de lecture sans borne sur
journal_message. La réponse est lue après la fin de la transaction de la
requête, donc le générateur pose le client lui-même, dans sa propre
transaction.
"""

from django.db import transaction
from django.http import Http404, HttpResponseBadRequest, StreamingHttpResponse
from django.shortcuts import render
from django.utils.dateparse import parse_datetime
from django.utils.http import urlencode

from apps.comptes.permissions import permission_requise
from apps.core import pagination
from apps.core.cloisonnement import poser_client
from apps.core.etats import Etat

from . import selectors


def _cloisonne(client_id, debut, fin, filtres):
    with transaction.atomic():
        poser_client(client_id)
        yield from selectors.export_csv(client_id, debut, fin, filtres)


@permission_requise("compte.consulter")
def exporter(request):
    try:
        debut, fin = selectors.periode_d_export(request.GET.get("debut"), request.GET.get("fin"))
        filtres = selectors.lire_filtres(request.GET)
    except ValueError as refus:
        return HttpResponseBadRequest(str(refus))
    reponse = StreamingHttpResponse(
        _cloisonne(request.user.client_id, debut, fin, filtres),
        content_type="text/csv; charset=utf-8",
    )
    nom = f"journal-{debut:%Y%m%d}-{fin:%Y%m%d}.csv"
    reponse["Content-Disposition"] = f'attachment; filename="{nom}"'
    return reponse


CHAMPS_DE_RECHERCHE = ("debut", "fin", "etat", "campagne", "numero")


@permission_requise("compte.consulter")
def rechercher(request):
    # Chaque champ présent, vide au besoin : un argument de filtre absent fait
    # échouer le gabarit au lieu de valoir une chaîne vide.
    saisie = {cle: request.GET.get(cle, "") for cle in CHAMPS_DE_RECHERCHE}
    taille = pagination.taille_page(request.GET.get("taille"), selectors.TAILLE_PAGE)
    contexte = {
        "etats": Etat.choices,
        "saisie": saisie,
        "taille": taille,
        "tailles": pagination.CHOIX,
    }
    try:
        filtres = selectors.lire_filtres(request.GET)
    except selectors.RechercheRefusee as refus:
        fautif = {"erreur": str(refus), "champ_fautif": refus.champ}
        return render(request, "journal/recherche.html", contexte | fautif)
    contexte |= {"filtres": filtres, "export": urlencode(filtres.parametres())}
    if filtres.au_dela_du_seuil:
        return render(request, "journal/recherche.html", contexte | {"seuil": True})
    try:
        page = selectors.rechercher(
            request.user.client_id, filtres, request.GET.get("apres"), taille.lignes
        )
    except selectors.RechercheRefusee as refus:
        return render(request, "journal/recherche.html", contexte | {"erreur": str(refus)})
    parametres = filtres.parametres() | {"taille": taille.code}
    # « Tous » s'arrête au plafond d'affichage : au-delà, c'est l'export.
    suivante = None
    if page.suivant and not taille.tous:
        suivante = urlencode(parametres | {"apres": page.suivant})
    return render(
        request,
        "journal/recherche.html",
        contexte
        | {
            "page": page,
            "suivante": suivante,
            "au_dela": bool(page.suivant) and taille.tous,
            "plafond": pagination.PLAFOND,
            "premiere": not request.GET.get("apres"),
            "debut_recherche": urlencode(parametres),
        },
    )


@permission_requise("compte.consulter")
def fiche_message(request, pk):
    """Fiche d'un message (T-94). La date de réception, clé de partition, vient
    avec l'adresse : sans elle, la lecture ne serait pas bornée."""
    recu = parse_datetime(request.GET.get("recu", ""))
    fiche = selectors.fiche(request.user.client_id, pk, recu) if recu else None
    if fiche is None:
        raise Http404
    return render(request, "journal/message.html", {"fiche": fiche, "m": fiche.message})


# Numéros de test du bac à sable (décision de l'utilisateur du 1er décembre 2026)


@permission_requise("cles.gerer")
def numeros_test(request):
    """Déclare les numéros de test du compte et les vérifie par le code reçu.
    Réservé aux administrateurs, comme les clés d'API : un code est un SMS
    offert par la plateforme."""
    from django.contrib import messages
    from django.shortcuts import redirect

    from apps.comptes.models import Client, NumeroTest
    from apps.comptes.services import verifier_numero_test

    from . import services

    client = request.user.client
    erreur = ""
    if request.method == "POST":
        action, numero = request.POST.get("action"), request.POST.get("numero", "")
        if action == "code":
            try:
                envoye = services.envoyer_code_numero_test(client, numero)
            except services.CodeRefuse as refus:
                erreur = str(refus)
            else:
                messages.success(request, f"Code envoyé au {envoye.numero_normalise}.")
                return redirect("numeros-test")
        elif action == "verifier":
            if verifier_numero_test(client, numero, request.POST.get("code", "").strip()):
                messages.success(request, f"Le {numero} est vérifié.")
                return redirect("numeros-test")
            erreur = "Code faux ou expiré. Après cinq essais faux, demandez un nouveau code."
    contexte = {
        "numeros": NumeroTest.objects.filter(client=client).order_by("cree_le"),
        "bac_a_sable": client.palier == Client.Palier.DECOUVERTE,
        "maximum": NumeroTest.MAXIMUM_PAR_CLIENT,
        "erreur": erreur,
    }
    reponse = render(request, "journal/numeros_test.html", contexte)
    reponse["Cache-Control"] = "no-store"
    return reponse
