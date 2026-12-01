# Chantier : accusés des liaisons simulées

- Objectif : qu'un message soumis par une liaison simulée reçoive son accusé et atteigne son état final, sur le poste de développement comme en recette.
- Périmètre : relevé des accusés du Simulateur par le worker d'envoi (workers/envoi.py), crochets de tâche annexe et de dernier travail dans workers/base.py, verrou et remise en attente dans le Simulateur (apps/telecom/passerelles.py), tests. Zone délicate : corrélation des accusés.
- Ouverture : 2026-12-01 19:56:17
- Clôture : en cours
- Statut : en cours

## Décisions

- 2026-12-01 19:56:17 : Défaut confié par la session responsable après son essai de bout en bout. Un seul chemin pour les accusés : boîte d'envoi, file des accusés, worker des accusés, avec la clé d'idempotence de rappel_jasmin ; aucun appel direct à appliquer_accuse. Relevé dans le fil de sync_to_async, partagé avec les soumissions. Fusion après relecture ligne à ligne de la session responsable et accord de l'utilisateur.
- 2026-12-01 19:56:17 : Accusés pas encore dus perdus à l'arrêt du worker (mémoire du processus), comptés et journalisés ; leurs messages restent SOUMIS jusqu'au constat sans accusé. Acceptable pour une liaison simulée, jamais servie en production ; écrit au docstring de workers/envoi.py.

## Travaux

- 2026-12-01 19:56:17 : code et tests écrits sur la branche accuses-simules ; validation par la CI d'une PR (Docker réservé à la session responsable, aucun pytest local avec base).

## Reste à faire et risques

- CI, relecture ligne à ligne, accord de l'utilisateur, fusion.

## Bilan

À la clôture.
