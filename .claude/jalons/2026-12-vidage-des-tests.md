# Chantier : vidage limité des tests transactionnels

- Objectif : Réduire le temps de vidage payé par chaque test transactionnel, sans affaiblir ce que les tests prouvent.
- Périmètre : conftest.py et la création de la base de test ; aucun changement du code applicatif ni des migrations.
- Ouverture : 2026-12-01 05:05:56
- Clôture : en cours
- Statut : en cours

## Décisions

- 2026-12-01 05:05:56 : L'utilisateur demande d'ouvrir la piste du vidage limité aux tables touchées (bilan du 8 novembre). Mesurer d'abord où vont les secondes du vidage.
- 2026-12-01 05:32:47 : Mesure : le vidage est fait une fois par connexion déclarée, sur la même base ; correctif retenu, les autres connexions déclarées miroirs de default. Piste des tables touchées écartée par la mesure (60 des 73 tables suivent comptes_client par les clés étrangères). Piste post_migrate à mesurer. Travail dans le worktree sms-vidage, branche chantier-vidage-tests.

## Travaux

## Reste à faire et risques

- Mesurer la part du TRUNCATE et celle du signal post_migrate (types de contenu, permissions) dans le vidage.
- Les données posées par les migrations (fenêtre, opérateurs, préfixes) et les permissions des rôles du back-office ne doivent pas changer d'un test à l'autre à cause du vidage.

## Bilan

À la clôture.
