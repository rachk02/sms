# Chantier : T-110, premier envoi en bac à sable

- Objectif : qu'un intégrateur neuf réussisse un premier envoi en bac à sable sans poser de question.
- Périmètre : parcours en tête de /documentation/api, test de bout en bout qui le rejoue, tableau symptôme et cause, prose relue contre le code. Hors périmètre : le critère humain, à vérifier par l'utilisateur avec une personne neuve.
- Ouverture : 2026-12-01 12:20:44
- Clôture : 2026-12-01 18:12:48
- Statut : clos

## Décisions

- 2026-12-01 12:20:44 : Le tableau ne mentionne que les codes que l'API rend : ni 403 ni 409.
- 2026-12-01 12:20:44 : Le bac à sable est proposé par défaut à la création d'une clé ; choix inscrit au registre, à confirmer par l'utilisateur.
- 2026-12-01 12:20:44 : Les règles de version restent en premier sur la page (T-105), le parcours vient juste après.
- 2026-12-01 12:35:11 : Pas de fusion de la PR n° 4 avant les points 1, 2b, 4, 5 et 6 de la relecture de MoMoServer ; le reste va dans une PR suivante.
- 2026-12-01 12:35:11 : Aucune adresse de contact inventée ; à fournir par l'utilisateur, inscrit au registre.
- 2026-12-01 12:35:11 : Le test publie une grille et charge les préfixes par les services de la plateforme, avec des données de test ; aucun changement produit.
- 2026-12-01 12:35:11 : Liste d'avant déploiement dans docs/exploitation/avant-deploiement.md.

## Travaux

- 2026-12-01 12:20:44 : Parcours, tableau de dépannage, corrections de prose (sans accusé sans webhook, requete_id sur ENVOI_REFUSE), défaut des clés ; test_parcours.py ; faute du guide trouvée par le test (Idempotency-Key réutilisée à l'étape 5) et corrigée.

- 2026-12-01 12:35:11 : Étape 0, point de réception avant l'envoi, une Idempotency-Key par exemple, exemple de référence qui rend vraiment 202 ; seconde faute du guide trouvée par le test (message de NUMERO_INVALIDE) ; liste d'avant déploiement ; commit à suivre.
- 2026-12-01 12:55:59 : PR n° 4 fusionnée sur main en avance rapide (9bf912c), CI 46648205782 verte (1565 passés, 4 ignorés), seconde lecture de MoMoServer sans bloquant.
- 2026-12-01 16:29:53 : PR n° 5 (suite de relecture : relances et désactivation, essais non comptés, vecteur de signature, exemples robustes, ROUTE_INCONNUE, étape 7 Découverte) fusionnée sur main en avance rapide, commit dcee5c7, CI 46680542150 verte.

## Reste à faire et risques

- 2026-12-01 18:12:48 : à la clôture, l'écran des numéros de test et la correction de l'étape 7, du dépannage Découverte et du registre sont livrés par la PR n° 6 de la session responsable (6f7e8e7, fusionnée, chapitre 2026-12-numeros-test.md). La relecture de MoMoServer est faite (11 constats, traités par les PR n° 4 et n° 5). Restent ceux du bilan.
- 2026-12-01 16:29:53 : les lignes « PR suivante » ci-dessous sont livrées par la PR n° 5. Restent : l'écran des numéros de test et la correction de l'étape 7, de la ligne de dépannage Découverte et du registre (PR n° 6 de la session responsable) ; les décisions de l'utilisateur (livraisons d'essai non comptées, adresse de contact, environnement par défaut d'une clé, critère humain).

- Relecture ligne par ligne de la page par la session MoMoServer, demandée par la session responsable.
- Critère humain : un premier envoi par une personne qui ne connaît pas le projet.
- Côté plateforme : un tarif en vigueur et la table des préfixes chargée sont nécessaires au premier envoi ; l'intégrateur n'y peut rien.
- PR suivante : relances et désactivation des webhooks (7), échecs des livraisons TEST non comptés (8), corps brut et vecteur de test (9), exemples robustes (10), délai et crédit (11), 404 JSON ROUTE_INCONNUE, liste de ce que les tests ne couvrent pas.
- Adresse de contact des intégrateurs, à fournir par l'utilisateur.
- PR suivante, en tête : étape 6 et prérequis de la production fausses pour un compte au palier Découverte (envoi sk_live accepté puis rejeté hors numéros de test vérifiés, plafond 100 par heure et 500 par jour) ; BOUTIQUE dans LIGNE_JOURNAL ; remarques mineures de MoMoServer.

## Bilan

Livré :
- PR n° 4 (9bf912c) : parcours « Premier envoi en bac à sable » en tête de /documentation/api (étapes 0 à 6 à l'époque), tableau symptôme et cause, bac à sable proposé par défaut à la création d'une clé, test_parcours.py qui rejoue le parcours par les écrans et l'API, liste docs/exploitation/avant-deploiement.md.
- PR n° 5 (dcee5c7) : étape 7 Passer en production, vraie pour un compte neuf au palier Découverte ; relances et désactivation des webhooks écrites depuis PALIERS_MS et ECHECS_AVANT_DESACTIVATION ; livraisons d'essai non comptées pour la désactivation ; corps brut nommé et vecteur de signature publié ; exemples de vérification robustes ; 404 JSON ROUTE_INCONNUE sous /v1/ ; expéditeur des exemples tiré de SMS_NUMERO_COURT.
- Par la session responsable, PR n° 6 (6f7e8e7) : écran des numéros de test, sans lequel un compte Découverte n'envoyait rien de réel, et le guide corrigé en conséquence.

Vérifié :
- CI verte à chaque fusion : 46648205782 (PR n° 4, 1565 passés, 4 ignorés), 46680542150 (PR n° 5), 46692829096 (PR n° 6).
- Le guide est exécuté par les tests : cURL du parcours et exemple de référence de POST /v1/messages rejoués, exemples Python et JavaScript de vérification exécutés contre le vecteur et des en-têtes abîmés, texte des relances comparé au calendrier du code. Deux fautes du guide trouvées ainsi (Idempotency-Key réutilisée, message de NUMERO_INVALIDE) et corrigées.

Reporté :
- Critère humain de T-110 : un premier envoi réussi par une personne qui ne connaît pas le projet, à faire par l'utilisateur.
- Décisions de l'utilisateur, au registre docs/a-confirmer.md : livraisons d'essai non comptées, adresse de contact des intégrateurs (aucune inventée), environnement par défaut d'une clé ; plafonds du palier Découverte provisoires, non publiés.
- Avant d'ouvrir l'API : grille publique publiée et préfixes chargés (avant-deploiement.md).
- Non couvert par les tests, dit en tête de test_parcours.py : ordonnanceur et worker réels des webhooks et du bac à sable, exemples PHP et cURL de vérification, exemples de référence des lectures, tunnel réel et https.
