"""Écrans des listes, de la liste noire et des champs personnalisés.

Chaque écriture passe par le service du module ; la vue ne fait que relayer la
saisie et le refus éventuel, en clair.
"""

import csv
import io
from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.comptes.permissions import permission_requise
from apps.core import pagination
from apps.core.cloisonnement import poser_client
from apps.core.numeros import NumeroInvalide, normaliser

from . import champs, liste_noire, listes
from .models import ChampPersonnalise, Liste, ListeNoire

AFFICHES = 50


@permission_requise("contacts.gerer")
def voir_listes(request):
    client = request.user.client
    if request.method == "POST":
        try:
            liste = listes.creer(
                client=client,
                nom=request.POST.get("nom", ""),
                description=request.POST.get("description", ""),
            )
        except listes.ListeRefusee as refus:
            messages.error(request, str(refus))
        else:
            messages.success(request, f"Liste « {liste.nom} » créée.")
        return redirect("contacts-listes")
    return render(
        request,
        "contacts/listes.html",
        {"listes": Liste.objects.filter(client=client).order_by("nom")},
    )


@require_POST
@permission_requise("contacts.gerer")
def supprimer_liste(request, pk):
    # contacts_liste est cloisonnée : une liste d'un autre compte est invisible.
    liste = get_object_or_404(Liste, pk=pk)
    membres = listes.supprimer(liste)
    messages.success(
        request,
        f"Liste « {liste.nom} » supprimée. Ses {membres} contacts restent dans le répertoire.",
    )
    return redirect("contacts-listes")


@permission_requise("contacts.gerer")
def voir_liste_noire(request):
    client = request.user.client
    if request.method == "POST":
        try:
            entree = liste_noire.bloquer(
                client=client,
                numero=request.POST.get("numero", ""),
                origine=ListeNoire.Origine.MANUEL,
                motif=request.POST.get("motif", "").strip(),
            )
        except NumeroInvalide as refus:
            messages.error(request, f"Numéro invalide : {refus.cause}.")
        else:
            messages.success(request, f"{entree.numero_normalise} ne recevra plus vos messages.")
        return redirect("contacts-liste-noire")
    entrees = liste_noire.du_client(client)
    cherche, erreur, numero_fautif = request.GET.get("numero", "").strip(), "", False
    taille = pagination.taille_page(request.GET.get("taille"), AFFICHES)
    if cherche:
        try:
            entrees = entrees.filter(numero_normalise=normaliser(cherche, client.pays))
        except NumeroInvalide as refus:
            erreur, entrees = f"Numéro invalide : {refus.cause}.", entrees.none()
            numero_fautif = True
    try:
        lues, suivante = liste_noire.page(
            entrees, apres=request.GET.get("apres", ""), lignes=taille.lignes
        )
    except pagination.CurseurInvalide as refus:
        erreur, lues, suivante = str(refus), [], ""
    requete = urlencode({c: v for c, v in (("numero", cherche), ("taille", taille.code)) if v})
    contexte = {
        "entrees": lues,
        # « Tous » s'arrête au plafond d'affichage : au-delà, c'est l'export.
        "suivante": "" if taille.tous else suivante,
        "au_dela": taille.tous and bool(suivante),
        "plafond": pagination.PLAFOND,
        "requete": requete,
        "taille": taille,
        "tailles": pagination.CHOIX,
        "cherche": cherche,
        "erreur": erreur,
        "numero_fautif": numero_fautif,
    }
    return render(request, "contacts/liste_noire.html", contexte)


@permission_requise("contacts.exporter")
def exporter_liste_noire(request):
    """Toute la liste noire du compte en CSV, lue pendant l'envoi de la réponse.
    La trace d'audit est écrite d'abord, dans la transaction de la requête."""
    client = request.user.client
    liste_noire.tracer_export(client=client, auteur=request.user)
    reponse = StreamingHttpResponse(_csv_cloisonne(client), content_type="text/csv")
    nom = f"liste-noire-{timezone.localdate().isoformat()}.csv"
    reponse["Content-Disposition"] = f'attachment; filename="{nom}"'
    return reponse


def _csv_cloisonne(client):
    """Lu après la fin de la transaction de la requête et de son client posé :
    le générateur pose le client lui-même. Point-virgule et marque d'ordre, comme
    l'export du répertoire, pour qu'un tableur l'ouvre avec ses accents."""
    with transaction.atomic():
        poser_client(client.id)
        tampon = io.StringIO()
        ecrivain = csv.writer(tampon, delimiter=";")
        yield "﻿"
        for ligne in liste_noire.lignes_csv(client):
            ecrivain.writerow(ligne)
            yield tampon.getvalue()
            tampon.seek(0)
            tampon.truncate()


@permission_requise("contacts.parametrer")
def voir_champs(request):
    client = request.user.client
    if request.method == "POST":
        try:
            champ = champs.declarer(
                client=client,
                libelle=request.POST.get("libelle", ""),
                valeur_repli=request.POST.get("valeur_repli", ""),
                type_=request.POST.get("type", ChampPersonnalise.Type.TEXTE),
            )
        except champs.ChampRefuse as refus:
            messages.error(request, str(refus))
        else:
            messages.success(request, f"Champ « {champ.libelle} » déclaré.")
        return redirect("contacts-champs")
    declares = ChampPersonnalise.objects.filter(client=client).order_by("libelle")
    contexte = {
        "champs": declares,
        "types": ChampPersonnalise.Type.choices,
        "maximum": ChampPersonnalise.MAXIMUM_PAR_CLIENT,
        "complet": len(declares) >= ChampPersonnalise.MAXIMUM_PAR_CLIENT,
    }
    return render(request, "contacts/champs.html", contexte)


@require_POST
@permission_requise("contacts.parametrer")
def supprimer_champ(request, pk):
    champ = get_object_or_404(ChampPersonnalise, pk=pk)
    desactives = champs.supprimer(champ)
    texte = f"Champ « {champ.libelle} » supprimé ; les valeurs restent sur les contacts."
    if desactives:
        noms = ", ".join(segment.nom for segment in desactives)
        texte += f" Segments désactivés, à revoir : {noms}."
    messages.success(request, texte)
    return redirect("contacts-champs")
