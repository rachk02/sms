from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("credits", "0007_achat_unique_par_paiement"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="ecriture",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("type", "RECREDIT"), ("reference__startswith", "remboursement:message:")
                ),
                fields=("reference",),
                name="registre_remboursement_unique_par_message",
            ),
        ),
    ]
