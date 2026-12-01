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

## Travaux

- 2026-12-01 12:20:44 : Parcours, tableau de dépannage, corrections de prose (sans accusé sans webhook, requete_id sur ENVOI_REFUSE), défaut des clés ; test_parcours.py ; faute du guide trouvée par le test (Idempotency-Key réutilisée à l'étape 5) et corrigée.

## Reste à faire et risques

- Relecture ligne par ligne de la page par la session MoMoServer, demandée par la session responsable.
- Critère humain : un premier envoi par une personne qui ne connaît pas le projet.
- Côté plateforme : un tarif en vigueur et la table des préfixes chargée sont nécessaires au premier envoi ; l'intégrateur n'y peut rien.

## Bilan

À la clôture.
