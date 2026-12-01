# Chantier : accusés des liaisons simulées

- Objectif : qu'un message soumis par une liaison simulée reçoive son accusé et atteigne son état final, sur le poste de développement comme en recette.
- Périmètre : relevé des accusés du Simulateur par le worker d'envoi (workers/envoi.py), crochets de tâche annexe et de dernier travail dans workers/base.py, verrou et remise en attente dans le Simulateur (apps/telecom/passerelles.py), tests. Zone délicate : corrélation des accusés.
- Ouverture : 2026-12-01 19:56:17
- Clôture : 2026-12-01 21:19:32
- Statut : clos

## Décisions

- 2026-12-01 19:56:17 : Défaut confié par la session responsable après son essai de bout en bout. Un seul chemin pour les accusés : boîte d'envoi, file des accusés, worker des accusés, avec la clé d'idempotence de rappel_jasmin ; aucun appel direct à appliquer_accuse. Relevé dans le fil de sync_to_async, partagé avec les soumissions. Fusion après relecture ligne à ligne de la session responsable et accord de l'utilisateur.
- 2026-12-01 19:56:17 : Accusés pas encore dus perdus à l'arrêt du worker (mémoire du processus), comptés et journalisés ; leurs messages restent SOUMIS jusqu'au constat sans accusé. Acceptable pour une liaison simulée, jamais servie en production ; écrit au docstring de workers/envoi.py.

## Travaux

- 2026-12-01 19:56:17 : code et tests écrits sur la branche accuses-simules ; validation par la CI d'une PR (Docker réservé à la session responsable, aucun pytest local avec base).
- 2026-12-01 21:19:32 : PR n° 8 relue ligne à ligne par la session responsable sans bloquant, CI 46732751778 verte (1609 passés, 4 ignorés), fusionnée sur main en avance rapide (3b1f183) avec l'accord de l'utilisateur donné directement dans cette session. Docstring : relevé retardé derrière le créneau de débit, remarque de la relecture.

## Reste à faire et risques

- CI, relecture ligne à ligne, accord de l'utilisateur, fusion.
- 2026-12-01 21:19:32 : fait à la clôture.

## Bilan

Livré : relevé des accusés des liaisons simulées par le worker d'envoi, chaque seconde, par la boîte d'envoi et la file des accusés, avec la clé de rappel_jasmin ; passerelle refaite relevée jusqu'à vide ; relevé refusé remis en attente ; dernier relevé à l'arrêt ; verrou dans le Simulateur ; crochets taches_annexes et avant_fermeture dans Worker.

Vérifié : CI verte ; un message soumis par le vrai worker d'envoi passe SOUMIS puis LIVRE par le vrai worker des accusés, contre RabbitMQ ; un accusé relevé deux fois n'est déposé qu'une fois ; Jasmin n'est pas touché. Relecture ligne à ligne de la session responsable.

Reporté : accusés pas encore dus perdus à l'arrêt du worker (mémoire du processus), comptés et journalisés, acceptable pour une liaison simulée ; retard des accusés simulés sous un débit bas. Pas encore rejoué sur le poste lui-même avec Docker.

Complément du 2026-12-01 21:27:51 : rejoué sur le poste avec Docker, un SMS de l'API passe SOUMIS puis LIVRE en deux secondes ; le point « pas encore rejoué sur le poste » est levé.
