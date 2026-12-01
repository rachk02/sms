# Chantier : environnement de développement local complet

- Objectif : Un environnement de développement local qui marche de bout en bout, sans hébergeur ni compte externe, à vérifier avant que l'utilisateur le présente.
- Périmètre : courriels par file sans perte, capteur SMTP local, facturation de développement (émetteur EL-IMMEKA), conservation du journal à douze mois, page d'état ouvrable en local.
- Ouverture : 2026-12-01 10:50:54
- Clôture : 2026-12-01 12:03:49
- Statut : clos

## Décisions

- 2026-12-01 10:50:54 : Décisions de l'utilisateur du 1er décembre (831671e) : tout en local ; courriels par file pour ne rien perdre ; émetteur des factures EL-IMMEKA ; journal conservé douze mois, juriste à consulter ; page d'état en local. Schéma des courriels soumis à la session responsable avant le code.
- 2026-12-01 11:23:41 : Après revue de 0047, le rôle applicatif ne garde que INSERT sur core_courriel (core 0048), contrôlé par verifier_base ; core_evenement_sortant inscrit au registre, non ouvert.
- 2026-12-01 11:23:41 : Mentions de facturation de développement marquées FICTIF, refusées par prod.py.
- 2026-12-01 11:23:41 : Accord de l'utilisateur pour pousser le point 1 et 0048 ; validation par la CI d'une pull request.

## Travaux

- 2026-12-01 11:23:41 : Point 1, courriels par file sans perte (378f35f), et droits du rôle applicatif sur core_courriel (0048).
- 2026-12-01 11:23:41 : Points 2 à 5 : Mailpit, facturation de développement, rétention de douze mois, page d'état locale ; vérifiés de bout en bout sur un environnement séparé.
- 2026-12-01 11:23:41 : Commits db2e082 (0048, verifier_base, registre) et e246fde (points 2 à 5) ; pull request n° 2.
- 2026-12-01 11:44:05 : Correction après la CI 46636098771 (1 échec sur 1538) : le test sans identité d'émetteur pose lui-même une identité vide, .env.example en réglant une.
- 2026-12-01 12:03:49 : CI 46639318738 verte, 1538 passés ; main avancé de 831671e à e2dc824.

## Reste à faire et risques

- Courriels : le corps porte des liens sensibles (mot de passe oublié, invitation, export) et des codes du second facteur ; il ne doit rester ni dans la boîte d'envoi, ni dans RabbitMQ, ni dans les journaux.
- Mémoire du poste juste : un seul pytest à la fois, annoncé à la session responsable.

## Bilan

- Livré : courriels par file sans perte (core_courriel, file courriels.sortants, worker webhook, texte effacé à l'envoi ou soixante-douze heures après un abandon) ; politique 0047 et droits 0048, contrôlés par verifier_base ; Mailpit v1.34.1 et moteur SMTP du poste de développement ; mentions de facturation de développement (EL-IMMEKA, le reste FICTIF, refusé par prod.py) ; JOURNAL_RETENTION_MOIS=12 ; page d'état servie en local, documentée au README.
- Vérifié : sur une base, un hôte virtuel et un seau séparés, courriel reçu par Mailpit, facture F-2026-000001 et son PDF émis avec le fournisseur simulé, partition de novembre 2025 effacée et décembre 2025 gardée par l'ordonnanceur ; suite complète verte en CI (1538 passés).
- Reporté : droits du rôle applicatif sur core_evenement_sortant (registre docs/a-confirmer.md) ; configuration SMTP du vrai prestataire en production, à faire quand il sera choisi ; durée de rétention de production, à confirmer avec un avocat.
