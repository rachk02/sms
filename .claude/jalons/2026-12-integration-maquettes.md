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
- 2026-12-04 12:08:02 : Pagination au choix (10, 20, 50, 100, tous) et exports sur certaines listes ; en-tête figé au défilement identique partout, comme l'accueil du site.
- 2026-12-04 12:34:37 : Lot 1 tranché par l'utilisateur (onglets masqués sans droit, pagination 10/20/50/100/tous et export sur répertoire et liste noire, mappage qui garde la saisie, phrase redondante retirée) ; intégration lancée.
- 2026-12-04 13:21:21 : Lot 2 tranché par l'utilisateur (journal 10/20/50/100/tous, motifs en libellés courts, réseaux en Orange, Moov, Telecel partout) ; intégration lancée.
- 2026-12-04 13:34:34 : Lots 3 à 5 tranchés par l'utilisateur (pagination des factures et du support, signature Sira, contexte lisible, liens Membres et Mes données) ; intégration lancée.

## Travaux

- 2026-12-03 12:20:51 : Socle (espace/base.html, espace.css, polices OFL, symbole) et quatre pages des campagnes migrées ; 119 tests des campagnes et ruff verts. Commit 6a2d611.
- 2026-12-03 12:37:48 : Documentation de l'API en données par sira-visuels : reports, test des routes citées, 19 pages avec leurs sources. Commit c4c28f6.
- 2026-12-03 12:37:48 : Pages d'accès (connexion, mot de passe oublié, nouveau mot de passe, invitation, pages de lien) sur espace/acces.html ; 314 tests des comptes verts. Commit 4af9411.
- 2026-12-04 09:46:15 : Écrans du compte liés à l'API (clés, webhooks, livraisons, numéros de test) sur le socle. Commits 2fcf35a, 95f78ac, 05b0a38.
- 2026-12-04 09:46:15 : Documentation de l'API en vingt-sept pages, sitemap.xml et robots.txt (travail de sira-visuels, vérifié et commité). Commit d3d41cd.
- 2026-12-04 10:13:36 : Cartes vivantes en code (canvas, réaction au pointeur) à la place de la vidéo des pages d'accès ; 395 tests verts. Commit à suivre.
- 2026-12-04 10:13:36 : commit de la ligne précédente : b22d2b2.
- 2026-12-04 10:25:59 : Logo des pages d'accès en lien vers la page d'accueil du site public (SITE_PUBLIC_URL, « / » par défaut).
- 2026-12-04 11:08:34 : Panneau vivant « Vos contacts » retenu par l'utilisateur à la place des cartes, logo agrandi ; icônes de Sira complètes et icône d'onglet tournante. 447 tests verts.
- 2026-12-04 12:08:02 : Cartes sans aplat à filet fin ; en-tête figé au défilement repris de l'accueil du site, espace client et documentation.
- 2026-12-04 12:50:40 : Lot 1 intégré (tableau de bord, contacts), pagination 10/20/50/100/tous sur répertoire et liste noire, export de la liste noire ; commit à suivre.
- 2026-12-04 12:51:12 : Lot 1 poussé, commit f4f40eb.
- 2026-12-04 13:31:40 : Lot 2 intégré (expéditeurs, journal, fiche d'un message), journal 10/20/50/100/tous, motifs en clair, réseaux en nom propre.
- 2026-12-04 13:43:46 : Lot 3 intégré (rechargement, paiement, factures paginées), montants groupés par milliers.
- 2026-12-04 13:57:08 : Lot 4 intégré (support : liste paginée 10/20/50/100/tous, contexte en clair, réponses signées Sira) ; route d'export de la liste noire déclarée au test des droits.
- 2026-12-04 14:39:09 : Lot 5 intégré (Mon compte, membres, mot de passe, second facteur, données), champ fautif marqué sur chaque refus.
- 2026-12-04 15:18:03 : suite complète verte en sept parties après les cinq lots.
- 2026-12-04 15:27:00 : Modèles de message passés sur le gabarit de l'espace client ; plus aucun écran client sur l'ancien gabarit.
- 2026-12-04 15:28:45 : image de partage et balises Open Graph et Twitter sur les pages de la documentation de l'API.

## Reste à faire et risques

- Le solde dans l'en-tête de la maquette demande une lecture de credits depuis une couche autorisée : livré sans s'il n'est pas déjà fourni par la vue.
- La bulle « Assistance » des pages d'accès ne peut viser ni /support (connexion requise) ni une adresse inventée.
- Maquettes du lot 1 (tableau de bord, contacts) livrées par sira-site avec sept écarts à trancher par l'utilisateur, avant toute intégration.
- Contrôle visuel des campagnes migrées sous Chrome (1440 et 390 px) encore à faire.
- Documentation de l'API : rendu des 27 pages par gabarits ; ligne RETENU des maquettes à corriger (ce n'est pas un motif d'échec) ; exemples PHP et JavaScript de pagination non exécutés.
- Maquettes des lots 2 à 4 (expéditeurs, journal, crédits, factures, support) livrées avec leurs écarts, à trancher par l'utilisateur ; lot 5 (compte) en cours.
- Pages d'accès : le pied (Conditions, Confidentialité) et « Adresse oubliée ? Contactez-nous » des maquettes attendent des pages réelles.
- 2026-12-04 09:46:15 : fait, contrôle visuel des campagnes migrées (1440 et 390 px) ; fait, rendu des 27 pages de documentation ; lot 5 (compte) des maquettes livré. Restent à valider par l'utilisateur les maquettes des lots 1 à 5 et leurs écarts, puis leur intégration.
- Vidéos des cartes à remplacer par leur version en code, réactive à la souris (demande du 2026-12-04).
- 2026-12-04 10:13:36 : fait pour les pages d'accès. Le site public de Sira, hors du dépôt, pourra reprendre le même module.
- 2026-12-04 11:08:34 : les cartes ont cédé la place au panneau vivant (une action en plein panneau), retenu par l'utilisateur.
- 2026-12-04 12:08:02 : pages à paginer et à exporter à fixer avec l'utilisateur lot par lot ; « tous » à concilier avec la pagination par curseur et la borne de période du journal.
- 2026-12-04 12:50:49 : Liste noire paginée par curseur sur (ajoute_le, id) sans index dédié : la lecture passe par l'index du client puis trie ; un index (client, ajoute_le, id) serait à ajouter si une liste noire dépasse quelques dizaines de milliers d'entrées. L'écran de mappage n'a pas été revu sous Chrome (il faut déposer un fichier dans la démo) ; ses tests passent.
- 2026-12-04 13:57:08 : le test des droits par route avait échappé aux lots 1 à 3, poussés sur des tests ciblés ; suite complète à repasser en parties avant de clore le jalon.
- 2026-12-04 14:39:09 : test de durée de la vérification d'une clé d'API (10 ms) sensible à la charge du poste ; à surveiller si l'échec se répète.
- 2026-12-04 15:31:27 : fait, fiche d'un message, mappage et liens « Afficher la suite » relus sous Chrome sur une démo peuplée.
- 2026-12-04 15:33:30 : fait, index de pagination de la liste noire (migration contacts 0008).
- 2026-12-04 15:35:27 : fait pour JavaScript, exemple de pagination exécuté sous node ; PHP reste non exécuté, faute d'interpréteur.
- 2026-12-04 15:43:18 : fait, solde disponible dans l'en-tête, en lecture seule du cache, pour les rôles qui consultent les crédits.
- 2026-12-04 15:58:54 : fait, page de confidentialité provisoire et contact public (pied des pages, mot de passe oublié, rechargement) ; reste la page Conditions.
- 2026-12-04 16:27:22 : fait, page Conditions provisoire, liée depuis le pied des pages comme sur la maquette ; les deux textes juridiques restent à faire relire.

## Bilan
