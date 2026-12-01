# Chantier : environnement de développement local complet

- Objectif : Un environnement de développement local qui marche de bout en bout, sans hébergeur ni compte externe, à vérifier avant que l'utilisateur le présente.
- Périmètre : courriels par file sans perte, capteur SMTP local, facturation de développement (émetteur EL-IMMEKA), conservation du journal à douze mois, page d'état ouvrable en local.
- Ouverture : 2026-12-01 10:50:54
- Clôture : en cours
- Statut : en cours

## Décisions

- 2026-12-01 10:50:54 : Décisions de l'utilisateur du 1er décembre (831671e) : tout en local ; courriels par file pour ne rien perdre ; émetteur des factures EL-IMMEKA ; journal conservé douze mois, juriste à consulter ; page d'état en local. Schéma des courriels soumis à la session responsable avant le code.
- 2026-12-01 11:23:41 : Après revue de 0047, le rôle applicatif ne garde que INSERT sur core_courriel (core 0048), contrôlé par verifier_base ; core_evenement_sortant inscrit au registre, non ouvert.
- 2026-12-01 11:23:41 : Mentions de facturation de développement marquées FICTIF, refusées par prod.py.
- 2026-12-01 11:23:41 : Accord de l'utilisateur pour pousser le point 1 et 0048 ; validation par la CI d'une pull request.

## Travaux

- 2026-12-01 11:23:41 : Point 1, courriels par file sans perte (378f35f), et droits du rôle applicatif sur core_courriel (0048).
- 2026-12-01 11:23:41 : Points 2 à 5 : Mailpit, facturation de développement, rétention de douze mois, page d'état locale ; vérifiés de bout en bout sur un environnement séparé.

## Reste à faire et risques

- Courriels : le corps porte des liens sensibles (mot de passe oublié, invitation, export) et des codes du second facteur ; il ne doit rester ni dans la boîte d'envoi, ni dans RabbitMQ, ni dans les journaux.
- Mémoire du poste juste : un seul pytest à la fois, annoncé à la session responsable.

## Bilan

À la clôture.
