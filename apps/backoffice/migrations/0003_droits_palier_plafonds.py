from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("backoffice", "0002_droits"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="droit",
            options={
                "default_permissions": (),
                "managed": False,
                "permissions": [
                    ("suspendre_client", "Suspendre et réactiver un compte client"),
                    ("cloturer_client", "Clore un compte client"),
                    ("crediter_client", "Attribuer des crédits à un client"),
                    ("rembourser_client", "Rembourser le solde d'un compte clos"),
                    ("emettre_avoir", "Émettre un avoir"),
                    (
                        "reinitialiser_second_facteur",
                        "Réinitialiser le second facteur d'un utilisateur",
                    ),
                    ("regler_palier", "Régler le palier d'un client"),
                    ("regler_plafonds", "Régler les plafonds d'envoi d'un client"),
                ],
            },
        ),
    ]
