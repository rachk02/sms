# Chantier : jeu de démonstration du poste de développement

- Objectif : qu'un poste de développement neuf envoie un message de bout en bout, sans aucune donnée réelle.
- Périmètre : commande semer_developpement (préfixes fictifs, liaisons simulées, compte de démonstration crédité), ses tests, README, avant-deploiement.md, registre. Hors périmètre : le cloisonnement et le registre de crédits autrement que par credits.acheter.
- Ouverture : 2026-12-01 18:35:44
- Clôture : 2026-12-01 18:55:38
- Statut : clos

## Décisions

- 2026-12-01 18:30:54 : Décision de l'utilisateur, relayée par la session responsable : jeu de démonstration fictif, refusé hors de config.settings.dev, un préfixe par réseau marqué FICTIF, trois liaisons simulées, un compte de démonstration crédité. Confié à sms-a8, relu par la session responsable avant fusion.
- 2026-12-01 18:35:44 : Préfixes inventés 901, 902 et 903 ; compte au palier Vérifié, administrateur admin@demonstration.test, mot de passe tiré au hasard et affiché une fois ; 100 000 FCFA ; prix provisoire du poste. Choix inscrits au registre, à confirmer.

## Travaux

- 2026-12-01 18:35:44 : commande et tests écrits sur la branche semer-developpement ; validation par la CI d'une PR (Docker arrêté, aucun pytest local).

- 2026-12-01 18:55:38 : PR n° 7 relue par la session responsable sans bloquant, fusionnée sur main en avance rapide (a2db08f), CI 46716832593 verte (1602 passés, 4 ignorés). README : Docker démarré et identifiants worker et backoffice requis, remarque de la relecture.

## Reste à faire et risques

- 2026-12-01 18:55:38 : à la clôture, CI, relecture et fusion faites.

- CI de la PR, relecture par la session responsable, fusion.
- Les tests ne lancent pas les workers réels : la soumission est appelée par le test (WorkerEnvoi._soumettre), l'accusé simulé n'est pas attendu.

## Bilan

Livré : `manage.py semer_developpement` (préfixes fictifs 901, 902, 903 marqués FICTIF, trois liaisons simulées, compte de démonstration Vérifié crédité de 100 000 FCFA), ses tests, README, liste d'avant déploiement, registre.

Vérifié : CI 46716832593 verte ; les tests prouvent le refus hors du poste, l'idempotence, la table réelle non écrasée sans --remplacer, et un envoi classé et soumis par la liaison simulée de chacun des trois réseaux, sous le rôle applicatif. Relecture de la session responsable sans bloquant.

Reporté : valeurs choisies à confirmer par l'utilisateur (registre docs/a-confirmer.md) ; workers réels et accusé simulé non couverts par les tests ; la commande n'a pas été lancée sur le poste lui-même (Docker arrêté faute de mémoire).
