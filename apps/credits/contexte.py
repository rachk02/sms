"""Variables des gabarits tirées des crédits."""

from . import services


def solde_entete(request):
    """Le solde disponible du compte, pour l'en-tête de l'espace client. Lu
    seulement si un gabarit s'en sert : le gabarit appelle la fonction. Le
    droit de le voir (credits.consulter) est contrôlé par le gabarit."""
    utilisateur = getattr(request, "user", None)
    if utilisateur is None or not utilisateur.is_authenticated or not utilisateur.client_id:
        return {}
    return {"solde_entete": lambda: services.solde(utilisateur.client_id).disponible}
