# Chantier : landing page de Sira reprise du modèle

- Objectif : reprendre fidèlement la page d'accueil modèle déposée par l'utilisateur (Pebble) pour Sira, en adoptant son identité, et choisir les couleurs de Sira sur la page réelle.
- Périmètre : maquette hors git (docs_of_interest/interface/landing), section par section, comparaison côte à côte à 1440 et 390 px, validation de l'utilisateur avant chaque section suivante ; portage en gabarits Django ensuite.
- Ouverture : 2026-12-01 22:43:15
- Clôture : non
- Statut : en cours

## Décisions

- [2026-12-01 22:43:15] Reprise fidèle avec l'aide des sessions Kadenz et OpenCode ; polices commerciales du modèle jamais servies, aucun média du modèle repris.
- [2026-12-01 22:59:40] Titre du hero proposé « Un SMS, une route » pour tenir sur une ligne comme le modèle ; texte soumis à l'utilisateur (ECARTS.md, E6).
- [2026-12-02 05:10:45] Base de travail : copie fidèle de la page modèle avec son code d'origine, ses animations, images et vidéos ; les modifications pour Sira se décideront ensuite sur cette base (demande de l'utilisateur).
- [2026-12-02 05:18:59] Copie fidèle, hero : titre de Sira et symbole Giratoire aux bouts arrondis (B), avec l'effet de survol d'origine (demande de l'utilisateur).
- [2026-12-02 05:46:03] Bandeau d'annonces : alimenté à terme par le back-office, plusieurs annonces qui défilent (demande de l'utilisateur) ; partie Django suspendue aux réponses sur le cloisonnement, les droits de publication, l'affichage et le clic.
- [2026-12-02 06:18:56] Annonces : fichier publié lu par le site (table réservée), publication par le super-administrateur et les rôles Support et Exploitation, défilement continu, un lien par annonce (réponses de l'utilisateur, journal du 2026-12-02).
- [2026-12-02 10:18:07] Correspondance des pages du modèle avec Sira : toutes les propositions retenues par l'utilisateur (journal du même horodatage).
- [2026-12-02 11:09:43] Estimateur de campagne pour /buy, raison sociale EL-IMMEKA, champ Ville, assistant et fenêtre des visites gardés et traduits, secteurs par étude de marché ; textes publics sans technique, en énoncés fermes (journal du même horodatage).
- [2026-12-02 12:36:59] Respecter les animations du modèle (instruction permanente de l'utilisateur, remarque du 2026-12-02 11:44:59).
- [2026-12-02 13:13:54] Assistant de discussion retiré (demande de l'utilisateur), qui corrige la décision de le garder et le traduire (2026-12-02 11:09:43) ; structure des h1 du modèle gardée ; note du bas sans FCFA.
- [2026-12-02 13:22:00] Domaine sira.com (à confirmer) ; une page par secteur, neuf secteurs tirés de l'étude et des plateformes comparables.
- [2026-12-02 13:50:48] Cinq secteurs sur les adresses de cas d'usage du modèle, quatre sur des adresses nouvelles ; un seul nom par secteur partout ; source ETUDE ajoutée aux tables de textes.
- [2026-12-02 15:26:16] /experience devient la page d'entrée des secteurs (/secteurs) ; favicon tiré du symbole affiché, couleur #3C4235 ; adresses de Sira pour toutes les pages (textes-sira/adresses.json), plus aucun lien vers Pebble (demandes de l'utilisateur).

## Travaux

- [2026-12-01 22:59:40] Section 1 (bandeau, en-tête, hero) construite en deux palettes, banc CSP vert à 1440 et 390 px, hauteur égale au modèle ; hors git, pas de commit de code.
- [2026-12-01 23:14:37] Section 1 validée par l'utilisateur (journal 2026-12-01 23:04:53).
- [2026-12-01 23:14:37] Sections 2 (cartes de fonctions) et 3 (usages, carte produit) construites, banc CSP vert, hauteurs égales au modèle à 1440 px ; hors git.
- [2026-12-01 23:14:37] Trois propositions du symbole dans la couleur du logo du modèle (dark forest), hors git ; dossier de dépôt des vidéos créé.
- [2026-12-02 00:14:08] Direction artistique : six propositions complètes (couleurs, polices, logo, motif animé, images, mouvement, états) appliquées aux sections 1 à 3, banc CSP vert et contrastes AA ; hors git (docs_of_interest/identite/direction-artistique).
- [2026-12-02 05:10:45] Copie fidèle (interface/landing/fidele) : flux React réparé, traceurs neutralisés, interactions vérifiées à 1440 et 390 px ; hors git.
- [2026-12-02 05:18:59] Hero et logo de Sira posés sur la copie fidèle (modifs_sira.py), rotation au survol vérifiée ; hors git.
- [2026-12-02 05:46:03] Bandeau d'annonces en liste défilante sur la copie fidèle (annonces.py), vérifié à 1440 et 390 px ; hors git.
- [2026-12-02 06:18:56] Annonces du bandeau gérées depuis le back-office (table, services audités, écran, fichier publié par l'ordonnanceur), 207 tests verts ; commit à suivre.
- [2026-12-02 09:11:44] Analyse des dix pages produit du modèle (construction/ANALYSE-PAGES.md, hors git) : gabarit commun, composants manquants, travaux à prévoir dans fidele.py, correspondance proposée avec Sira.
- [2026-12-02 09:17:18] Script 17uskw9328n-j.js téléchargé (accord de l'utilisateur) ; correction de l'analyse : les blocs des pages produit sont des composants serveur, aucun script ne manque plus.
- [2026-12-02 09:30:48] Analyse des quatorze autres pages du modèle et téléchargement des quatre derniers scripts : les 25 pages ont tout leur code ; correspondance proposée avec Sira.
- [2026-12-02 09:51:47] Copie fidèle étendue aux 25 pages du modèle (fidele.py, serveur.py, hors git), vérifiée dans Chrome à 1440 et 390 px ; socle complété.
- [2026-12-02 10:38:51] Textes de Sira posés sur la copie fidèle : moteur textes.py et tables par page (hors git), éléments communs aux 25 pages et accueil, vérifiés dans Chrome à 1440 et 390 px.
- [2026-12-02 10:42:03] Page « Accusés de réception » (fonction phare) sur la copie fidèle, textes tirés de la charte, vérifiée à 1440 et 390 px ; hors git.
- [2026-12-02 11:29:59] Décisions appliquées, textes publics réécrits en énoncés fermes, assistant et fenêtre des visites traduits, étude des secteurs (ETUDE-SECTEURS.md) ; hors git.
- [2026-12-02 12:07:40] Pied de page fidèle au modèle : retraits annulés, contenu traduit sur place, zone « pied » dans textes.py, liens de Pebble neutralisés ; vérifié à 1440 et 390 px ; hors git.
- [2026-12-02 12:27:28] Logo du modèle remplacé partout (pied, mascotte, bulle de l'assistant, favicon du kit), bouton de discussion de la capture retiré, lien Connexion vers la route de Sira ; vérifié dans Chrome ; hors git.
- [2026-12-02 12:36:59] Animations du modèle vérifiées ; vidéos des pages produit rétablies (attributs data-expected vidés) ; hors git.
- [2026-12-02 12:48:03] Référencement commencé : seo.py et seo.json (titres « Page | Sira », descriptions réelles ou marqueur, robots.txt et sitemap.xml selon l'adresse de base), vérifié sur les 25 pages ; hors git.
- [2026-12-02 13:13:54] Assistant retiré des 25 pages, note du bas raccourcie ; vérifié dans Chrome ; hors git.
- [2026-12-02 13:22:00] Canonique absolu, robots.txt, sitemap.xml et llms.txt sur sira.com ; étude des secteurs complétée (neuf pages) ; hors git.
- [2026-12-02 13:50:48] Neuf pages par secteur construites sur le gabarit work-remotely (route réécrite, textes par secteur, têtes et sitemap), vérifiées dans Chrome ; hors git.
- [2026-12-02 13:58:10] Correction des textes par secteur : nom d'expéditeur affirmé seulement une fois validé (repli sur le numéro court sinon) ; reconstruit et vérifié ; hors git.
- [2026-12-02 15:26:16] Page d'entrée des secteurs (neuf cartes liées), favicon, 33 pages à leurs adresses de Sira, liens vers Pebble retirés ; vérifié dans Chrome ; hors git.
- [2026-12-02 15:58:36] Identifiants internes du modèle renommés et contrôle de construction sur « pebble » (restes admis listés) ; vérifié dans Chrome ; hors git.
- [2026-12-02 18:01:58] Reproductions fidèles, lot 1 : deux images en trame de points et vidéo aux courbes de points, mesurées et comparées côte à côte ; hors git.
- [2026-12-02 18:13:47] Correction de la ligne précédente : les écarts de ton annoncés étaient acquis d'avance ; épreuve à l'aveugle des deux trames ajoutée (aucun pixel de la référence), vidéo retouchée, écarts mesurés notés dans sorties/comparaison.html ; hors git.
- [2026-12-02 19:18:28] Reproductions fidèles, lot 2 : affiche à fond lumineux reproduite, avec épreuve à l'aveugle et écarts notés ; hors git.
- [2026-12-02 20:33:02] Reproductions fidèles, lot 2 : vidéo aux feuilles de particules reproduite au même format, réactions au survol mesurées et comparées carte par carte, vidéo côte à côte et planche fixe ; hors git.
- [2026-12-02 22:40:18] Proposition Sira, vidéo aux cartes : planche des quatre actions (contacts, message, nom et heure, livraisons) en particules aux couleurs du kit, logo du kit en pied de carte ; hors git.

## Reste à faire et risques

- Réponses de l'utilisateur aux questions E1 à E10 de construction/ECARTS.md.
- Sections 4 à 8 (témoignages, grille, questions, pied de page), puis interactions (sira.js) et portage en gabarits Django.
- Risque de droits sur une reprise aussi proche d'un site tiers (E9) ; proximité du logo de Pebble avec le symbole Giratoire (E8).
- Choix de l'utilisateur parmi les six directions (ou leur combinaison), qui fixe palette, polices, logo et motif ; droits des médias déposés avant toute publication.
- Liste des modifications à apporter à la copie fidèle pour Sira, bloc par bloc, à décider avec l'utilisateur.
- Annonces gérées par le back-office : faites ; reste à porter le bandeau défilant dans les gabarits du site public, qui lira annonces.json (voir docs/a-confirmer.md).
- Pages produit : script 17uskw9328n-j.js à recevoir (ou accord pour le télécharger) ; correspondance des pages avec Sira à décider ; autres pages du modèle annoncées par l'utilisateur.
- [2026-12-02 09:17:18] Correction de la ligne précédente sur les pages produit : le script est reçu, reste la correspondance des pages avec Sira et les autres pages annoncées.
- [2026-12-02 09:30:48] Toutes les pages du modèle sont reçues ; reste à étendre fidele.py aux 25 pages (flux en morceaux, médias communs, liens locaux, paiement Stripe neutralisé) et à décider la correspondance des pages avec Sira.
- [2026-12-02 09:51:47] Copie fidèle des 25 pages faite ; reste la correspondance des pages avec Sira, à décider avec l'utilisateur, puis les modifications page par page.
- [2026-12-02 10:38:51] Transformation commencée (éléments communs, accueil) ; restent la page produit suivante, puis les questions à l'utilisateur : estimateur ou achat de crédits, raison sociale, coordonnées, secteurs, validation des sections 2 et 3, champ Ville, fenêtre des visites et assistant du modèle.
- [2026-12-02 11:29:59] Restent : page des usages par secteur (forme à décider), coordonnées de contact, lieux et offres de démonstration, validation des sections 2 et 3, pages produit suivantes.
- [2026-12-02 12:07:40] Pied de page fait ; restent les logos du modèle, les règles de référencement, la vérification des animations, et les réponses sur la lettre d'information, les comptes de réseaux sociaux et la note du bas.
- [2026-12-02 12:48:03] Pied, logos, animations et premières règles de référencement faits ; restent les réponses de l'utilisateur : domaine, image de partage, règle des h1, lettre d'information, comptes de réseaux sociaux, note du bas, forme de la page des secteurs, démonstrations et lieux, coordonnées.
- [2026-12-02 13:22:00] Restent : construire les neuf pages par secteur, coordonnées d'EL-IMMEKA, démonstrations, usage des six pages écartées ou gardées pour plus tard, image de partage après examen du kit, images et vidéos ; vérifier la disponibilité de sira.com.
- [2026-12-02 13:50:48] Neuf pages par secteur faites. Restent : liens internes vers les quatre nouvelles pages (proposition : /experience comme page d'entrée des secteurs), libellés des boutons du carrousel de l'accueil, lien « En savoir plus » vers la page de l'application, photos où se lit Pebble ; coordonnées d'EL-IMMEKA, démonstrations, usage des six pages écartées ou gardées pour plus tard, image de partage, images et vidéos, disponibilité de sira.com.
- [2026-12-02 13:58:10] À ajouter aux points à trancher : le lien « Usages » de l'en-tête mène à /experience, encore en anglais ; formulation des codes à usage unique sur l'accueil (vraie pour un envoi unitaire seulement).
- [2026-12-02 15:26:16] Page d'entrée des secteurs, favicon et adresses faits. Restent : image de partage (pointe encore sur pebblelife.com), trois vidéos de /estimer hébergées chez Pebble, coordonnées et courriels d'EL-IMMEKA, agendas de démonstration, libellés des boutons du carrousel de l'accueil, photos où se lit Pebble, disponibilité de sira.com.
- [2026-12-02 20:33:02] Reproductions fidèles : lots 1 et 2 livrés, en attente du verdict de l'utilisateur avant toute proposition pour Sira ; possible version à l'aveugle de la vidéo aux feuilles ; restent les affiches Drory et Wayfinder (mise en page seulement) et la vidéo à étiquettes (étiquettes seulement).
- [2026-12-02 22:40:18] Vidéo aux cartes : validation des quatre étapes, des textes et de la couleur par l'utilisateur, puis rendu de la vidéo au rythme de la référence (à-coups, figement à la sortie du pointeur).
