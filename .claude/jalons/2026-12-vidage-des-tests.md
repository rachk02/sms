# Chantier : vidage limité des tests transactionnels

- Objectif : Réduire le temps de vidage payé par chaque test transactionnel, sans affaiblir ce que les tests prouvent.
- Périmètre : conftest.py et la création de la base de test ; aucun changement du code applicatif ni des migrations.
- Ouverture : 2026-12-01 05:05:56
- Clôture : 2026-12-01 09:59:19
- Statut : clos

## Décisions

- 2026-12-01 05:05:56 : L'utilisateur demande d'ouvrir la piste du vidage limité aux tables touchées (bilan du 8 novembre). Mesurer d'abord où vont les secondes du vidage.
- 2026-12-01 05:32:47 : Mesure : le vidage est fait une fois par connexion déclarée, sur la même base ; correctif retenu, les autres connexions déclarées miroirs de default. Piste des tables touchées écartée par la mesure (60 des 73 tables suivent comptes_client par les clés étrangères). Piste post_migrate à mesurer. Travail dans le worktree sms-vidage, branche chantier-vidage-tests.
- 2026-12-01 08:35:10 : Piste post_migrate écartée : gain mesuré d'environ 6 pour cent (vidage moyen de 2,67 s à 2,43 s sur test_webhooks), au prix d'une méthode privée de Django remplacée et de quatre tables supposées immuables.
- 2026-12-01 09:35:35 : Décision de l'utilisateur, relayée par la session responsable : validation par la CI d'une pull request, plus aucun pytest local (la partie 4 de la suite locale avait été arrêtée faute de mémoire).

## Travaux

- e79170d : worker, backoffice et proprietaire déclarés miroirs de default dans conftest.py, un seul vidage par test ; pull request n° 1, CI verte (run 46618110524), fusionnée sur main (2026-12-01 09:59:19)

## Reste à faire et risques

- Mesurer la part du TRUNCATE et celle du signal post_migrate (types de contenu, permissions) dans le vidage.
- Mise à jour du 2026-12-01 09:59:19 : mesuré (TRUNCATE environ 2,1 s, post_migrate environ 0,5 s par vidage). Les données des migrations et les permissions sont vidées et recréées comme avant : le correctif ne change que le nombre de vidages.
- Reste du coût : le TRUNCATE de 72 tables et de leurs index, environ 2 s par test transactionnel. Aucune piste mesurée ne le réduit sans risque.
- Les données posées par les migrations (fenêtre, opérateurs, préfixes) et les permissions des rôles du back-office ne doivent pas changer d'un test à l'autre à cause du vidage.

## Bilan

Clos le 2026-12-01 09:59:19.

- Livré : un seul vidage de la base par test transactionnel, au lieu d'un par connexion déclarée (e79170d).
- Vérifié en local : test_webhooks de 360,9 s à 233,9 s (49 verts) ; parties 1 à 3 de la suite vertes (885 tests).
- Vérifié en CI : run 46618110524, 1525 passés et 4 ignorés, étape Tests en 21 min 10 contre 27 min 49 au run 46592390377, soit 24 pour cent de moins.
- Écarté après mesure : le vidage limité aux tables touchées (les clés étrangères depuis comptes_client couvrent 60 des 73 tables) ; la suppression de post_migrate (environ 6 pour cent, au prix d'une méthode privée de Django).
