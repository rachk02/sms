# Chantier : présentation de la phase bêta (3 décembre)

- Objectif : pouvoir présenter le 3 décembre 2026 à la première heure la phase bêta du projet complet, plateforme et site public de Sira, sur le poste, sans aucun média de Pebble.
- Périmètre : vérification de la plateforme de bout en bout, retouches d'interface utiles à la démonstration, médias originaux du site (vidéo aux cartes, trames, vidéos réétiquetées), remplacement de tous les médias de Pebble dans la copie fidèle, déroulé de la présentation. Hors périmètre : zones délicates (registre de crédits, corrélation des accusés, cloisonnement), mise en ligne, liaisons réelles.
- Ouverture : 2026-12-02 23:12:31
- Clôture :
- Statut : en cours

## Décisions

- 2026-12-02 23:12:31 : L'utilisateur délègue les choix pour la nuit ; organisation à trois sessions (orchestratrice, sira-visuels, sira-site) décidée à 22:45:38.
- 2026-12-02 23:12:31 : Planche des cartes en variante A, ombres à 0,6 ; mots de remplacement des étiquettes de aVY et AFJ validés ; pièce Bitcoin jamais montrée ; YMcVSVJdIrlXnPt3 exclue du site.
- 2026-12-02 23:13:18 : Règle temporaire jusqu'au 2026-12-03 07:00 : les sessions décident entre elles, testent et produisent ; limites permanentes maintenues.
- 2026-12-02 23:34:25 : Hero de l'accueil remplacé par la vidéo aux cartes (cartes tree bark sur fond dark forest) ; Cim non utilisée (1,4 s sans la pièce) ; références de l'utilisateur limitées aux quatre images en trame sans texte, en bichromie.
- 2026-12-02 23:34:25 : Une seule tâche lourde à la fois entre les sessions, faute de mémoire sur le poste.
- 2026-12-02 23:44:32 : AFJ écartée ; aller-retour de Cim retenu pour une carte produit ; aVY réétiquetée en Azeret Mono avec onze mots de même longueur que l'original (dont NUMÉRO, STATUT et SIRA à la place de SEGMENT et d'une seconde LISTE) ; plaque laissée vierge si elle n'est pas propre à 04:30.
- 2026-12-03 00:01:58 : Textes anglais du modèle sur les pages /plateforme remplacés par des textes de Sira en français, fondés sur les capacités réelles ; aucun chiffre ni prix inventé.

## Travaux

- 2026-12-02 23:34:25 : Plateforme vérifiée en navigateur (26 écrans, parcours liste, import, campagne, aperçu, confirmation) ; migrations support 0003 et core 0049 appliquées à la base locale ; barre de navigation de l'espace client (6840cc1), tests des comptes verts.
- 2026-12-02 23:34:25 : Vidéo aux cartes variante A livrée par sira-visuels (format de la référence, hero bureau et mobile) ; MEDIAS.md écrit par sira-site ; hors git.
- 2026-12-02 23:34:25 : Déroulé de la présentation et fichier de contacts d'exemple dans docs_of_interest/presentation-beta, hors git.
- 2026-12-03 00:01:58 : Les 228 médias de Pebble remplacés dans la copie fidèle par sira-site ; 33 pages vérifiées à 1440 et 390 px, sans média cassé, adresse du modèle ni débordement ; hors git.
- 2026-12-03 01:17:43 : Vidéo aVY réétiquetée avec les mots de Sira livrée par sira-visuels (carré et 16:9), contrôle à zéro ; hors git.
- 2026-12-03 02:26:59 : Site reconstruit et vérifié par sira-site (33 pages à 1440 et 390 px, aucun média de Pebble ni texte anglais visible) ; 25 pages montrables, 6 écartées (estimer, communauté, nouveautés, deux pages d'atterrissage, questions) ; hors git.
- 2026-12-03 03:28:45 : Vérification finale par l'orchestratrice : 27 pages du site montrables à 1440 et 390 px (page /entreprise corrigée à 03:19) ; plateforme recontrôlée (migrations, vérification Django, campagnes en attente) ; déroulé mis à jour ; hors git.
- 2026-12-03 06:43:41 : Pages /connexion et /mot-de-passe-oublie dans la copie fidèle par sira-site, fidèles au modèle à 1440 px ; trois écarts et /reset-password soumis à l'utilisateur ; hors git.
- 2026-12-03 06:52:25 : Maquettes de la documentation de l'API, 8 pages sur 24, livrées par sira-visuels et contrôlées à 1440 et 390 px ; relecture confiée à momoserver-c4 ; hors git.

## Reste à faire et risques

- Remplacements des médias de Pebble (115 sur 228 faits à 23:28), reconstruction de la copie fidèle et vérification des 33 pages : fait le 2026-12-03 à 00:01:58.
- Textes anglais du modèle sur les pages /plateforme, puis nouvelle vérification Chrome après le rendu d'aVY : fait le 2026-12-03 02:26:59.
- Étiquettes de aVY (AFJ écartée le 2026-12-02 à 23:44:32), livraison prévue au plus tard à 05:00 : livrée le 2026-12-03 à 01:16.
- Copie fidèle non montrable entre l'essai de 01:10 et la reconstruction complète (24 pages renvoyées vers les médias de Pebble) : réparé par la reconstruction de 02:11.
- Avant toute mise en ligne : retirer du code source les textes du modèle masqués par la feuille de style, purger le sitemap des pages écartées, écrire les textes juridiques.
- Mémoire du poste juste : le harnais a arrêté des processus deux fois dans la soirée.
- Correction du 2026-12-03 03:32:12 : le harnais a arrêté des processus à plusieurs reprises dans la nuit, pas seulement deux fois.
- Avant toute mise en ligne : remplacer les polices du modèle (Aeonik, dont une coupe d'essai), encore servies par le site.
- Avant 08:00, la fenêtre légale bloque toute campagne : l'envoi en direct se montre après 08:00.
- Compte rendu des décisions de la nuit à l'utilisateur à 07:00 : écrit le 2026-12-03 03:29:34, dans docs_of_interest/presentation-beta/compte-rendu-nuit.md.
