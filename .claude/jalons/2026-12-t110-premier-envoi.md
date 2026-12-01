# Chantier : T-110, premier envoi en bac à sable

- Objectif : qu'un intégrateur neuf réussisse un premier envoi en bac à sable sans poser de question.
- Périmètre : parcours en tête de /documentation/api, test de bout en bout qui le rejoue, tableau symptôme et cause, prose relue contre le code. Hors périmètre : le critère humain, à vérifier par l'utilisateur avec une personne neuve.
- Ouverture : 2026-12-01 12:20:44
- Clôture : en cours
- Statut : en cours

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

- 2026-12-01 16:29:53 : les lignes « PR suivante » ci-dessous sont livrées par la PR n° 5. Restent : l'écran des numéros de test et la correction de l'étape 7, de la ligne de dépannage Découverte et du registre (PR n° 6 de la session responsable) ; les décisions de l'utilisateur (livraisons d'essai non comptées, adresse de contact, environnement par défaut d'une clé, critère humain).

- Relecture ligne par ligne de la page par la session MoMoServer, demandée par la session responsable.
- Critère humain : un premier envoi par une personne qui ne connaît pas le projet.
- Côté plateforme : un tarif en vigueur et la table des préfixes chargée sont nécessaires au premier envoi ; l'intégrateur n'y peut rien.
- PR suivante : relances et désactivation des webhooks (7), échecs des livraisons TEST non comptés (8), corps brut et vecteur de test (9), exemples robustes (10), délai et crédit (11), 404 JSON ROUTE_INCONNUE, liste de ce que les tests ne couvrent pas.
- Adresse de contact des intégrateurs, à fournir par l'utilisateur.
- PR suivante, en tête : étape 6 et prérequis de la production fausses pour un compte au palier Découverte (envoi sk_live accepté puis rejeté hors numéros de test vérifiés, plafond 100 par heure et 500 par jour) ; BOUTIQUE dans LIGNE_JOURNAL ; remarques mineures de MoMoServer.

## Bilan

À la clôture.
