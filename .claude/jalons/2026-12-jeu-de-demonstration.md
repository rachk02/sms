# Chantier : jeu de démonstration du poste de développement

- Objectif : qu'un poste de développement neuf envoie un message de bout en bout, sans aucune donnée réelle.
- Périmètre : commande semer_developpement (préfixes fictifs, liaisons simulées, compte de démonstration crédité), ses tests, README, avant-deploiement.md, registre. Hors périmètre : le cloisonnement et le registre de crédits autrement que par credits.acheter.
- Ouverture : 2026-12-01 18:35:44
- Clôture : en cours
- Statut : en cours

## Décisions

- 2026-12-01 18:30:54 : Décision de l'utilisateur, relayée par la session responsable : jeu de démonstration fictif, refusé hors de config.settings.dev, un préfixe par réseau marqué FICTIF, trois liaisons simulées, un compte de démonstration crédité. Confié à sms-a8, relu par la session responsable avant fusion.
- 2026-12-01 18:35:44 : Préfixes inventés 901, 902 et 903 ; compte au palier Vérifié, administrateur admin@demonstration.test, mot de passe tiré au hasard et affiché une fois ; 100 000 FCFA ; prix provisoire du poste. Choix inscrits au registre, à confirmer.

## Travaux

- 2026-12-01 18:35:44 : commande et tests écrits sur la branche semer-developpement ; validation par la CI d'une PR (Docker arrêté, aucun pytest local).

## Reste à faire et risques

- CI de la PR, relecture par la session responsable, fusion.
- Les tests ne lancent pas les workers réels : la soumission est appelée par le test (WorkerEnvoi._soumettre), l'accusé simulé n'est pas attendu.

## Bilan

À la clôture.
