from django.conf import settings
from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    # Les navigateurs demandent /favicon.ico d'eux-mêmes, sans lire la page.
    path("favicon.ico", RedirectView.as_view(url=static("icones/favicon.ico"), permanent=True)),
    path("", include("apps.backoffice.urls")),
    path("", include("apps.api.urls")),
    path("", include("apps.paiements.urls")),
    path("", include("apps.support.urls")),
    path("", include("apps.campagnes.urls")),
    path("", include("apps.contacts.urls")),
    path("", include("apps.journal.urls")),
    path("", include("apps.expediteurs.urls")),
    path("", include("apps.comptes.urls")),
]

# L'administration n'existe que dans l'espace du back-office : dans l'espace des
# clients, le rôle applicatif ne verrait de toute façon aucun compte.
if settings.ESPACE == "backoffice":
    urlpatterns.insert(0, path("admin/", admin.site.urls))
