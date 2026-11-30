"""Renvoie les messages du rebut dans leur file d'origine (décision C6).

manage.py rejouer_rebut              # à blanc : liste, ne change rien
manage.py rejouer_rebut --appliquer  # republie, puis retire du rebut
manage.py rejouer_rebut --limite 100
"""

import asyncio

from django.core.management.base import BaseCommand

from apps.core import bus, files


class Command(BaseCommand):
    help = "Renvoie les messages du rebut dans leur file d'origine ; à blanc sans --appliquer."

    def add_arguments(self, parser):
        parser.add_argument(
            "--appliquer", action="store_true", help="Republie vraiment ; sinon, à blanc."
        )
        parser.add_argument("--limite", type=int, default=None, help="Au plus N messages.")

    def handle(self, *args, appliquer=False, limite=None, **options):
        async def rejouer():
            connexion = await bus.connecter()
            async with connexion:
                canal = await connexion.channel()
                return await files.rejouer_rebut(canal, appliquer=appliquer, limite=limite)

        rapport = asyncio.run(rejouer())
        for rejeu in rapport:
            etat = "rejouable" if rejeu.rejouable else "sans file d'origine connue, laissé"
            self.stdout.write(
                f"{rejeu.message_id or '-'} : {rejeu.file_origine or '-'} ({etat}) "
                f"{rejeu.erreur}".rstrip()
            )
        rejouables = sum(r.rejouable for r in rapport)
        if appliquer:
            self.stdout.write(f"{rejouables} message(s) rejoué(s) sur {len(rapport)} lu(s).")
        else:
            self.stdout.write(
                f"À blanc : {rejouables} message(s) rejouable(s) sur {len(rapport)} lu(s). "
                "Rien n'a changé ; relancez avec --appliquer."
            )
