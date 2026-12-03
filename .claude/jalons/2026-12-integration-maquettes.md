# Chantier : intégration des maquettes validées dans la plateforme

- Objectif : reporter à l'identique dans les gabarits Django les écrans validés par l'utilisateur le 3 décembre 2026, avec leurs tests, et faire maquetter les écrans qui n'en ont pas encore.
- Périmètre : socle commun (feuille de style, polices Manrope et Geist Mono sous licence OFL, gabarit de base des écrans migrés), pages d'accès, quatre pages des campagnes, quatre écrans du compte liés à l'API, documentation de l'API (textes portés dans apps/api/documentation.py). Maquettes des autres écrans de l'espace client, pour validation. Hors périmètre : matériel et polices du modèle (la copie fidèle reste hors git), zones délicates (registre de crédits, corrélation des accusés, cloisonnement), mise en ligne.
- Ouverture : 2026-12-03 12:02:53
- Clôture :
- Statut : en cours

## Décisions

- 2026-12-03 12:02:53 : L'utilisateur demande de tout lancer et d'être prévenu quand c'est bon. Seuls les écrans dont la maquette est validée sont reportés ; les autres sont maquettés en parallèle pour une prochaine validation.
- 2026-12-03 12:02:53 : Source des gabarits : les maquettes maison (espace.css, acces.css, Manrope, Geist Mono), jamais la copie fidèle ni les polices du modèle ; les décisions « comme Pebble » des pages d'accès (titre, vidéo, bulle) sont reproduites dans ce code.
- 2026-12-03 12:02:53 : Les écrans migrés reçoivent leur propre gabarit de base, pour ne pas restyler les écrans encore en Tailwind.
- 2026-12-03 12:02:53 : Une seule suite pytest à la fois sur le poste (jeton par fichier .verrou-pytest à la racine, hors git) ; un seul Chrome à la fois ; zones de fichiers disjointes entre les sessions.
- 2026-12-03 12:20:51 : Le lien vers la documentation dans l'enveloppe d'erreur de l'API (docUrl) est reporté jusqu'à une page Erreurs avec une ancre par code ; nom envisagé : documentation.

## Travaux

- 2026-12-03 12:20:51 : Socle (espace/base.html, espace.css, polices OFL, symbole) et quatre pages des campagnes migrées ; 119 tests des campagnes et ruff verts. Commit 6a2d611.

## Reste à faire et risques

- Le solde dans l'en-tête de la maquette demande une lecture de credits depuis une couche autorisée : livré sans s'il n'est pas déjà fourni par la vue.
- La bulle « Assistance » des pages d'accès ne peut viser ni /support (connexion requise) ni une adresse inventée.
- Maquettes du lot 1 (tableau de bord, contacts) livrées par sira-site avec sept écarts à trancher par l'utilisateur, avant toute intégration.
- Contrôle visuel des campagnes migrées sous Chrome (1440 et 390 px) encore à faire.

## Bilan
