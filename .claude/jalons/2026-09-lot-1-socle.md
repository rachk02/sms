# Lot 1, socle technique (T-01 à T-18)

- Objectif : Poser l'environnement, le cloisonnement par ligne, les registres, les files et les workers.
- Périmètre : T-01 à T-18 de docs/lot-1-taches.md ; T-19 retirée du lot.
- Ouverture : 2026-09-29 15:26:39
- Clôture : 2026-09-29 18:51:58
- Statut : clos

## Décisions

- 2026-09-29 15:07:15 : Django 6.1 sur Python 3.14 (6.2 LTS à sa sortie), montants en FCFA ; charte alignée sur le modèle, politique de cloisonnement réécrite (NULLIF, FORCE, rôle distinct du propriétaire).
- 2026-09-29 15:22:00 : T-19 retirée du lot 1 : doublon du déploiement de Jasmin prévu au lot 2 (T-22, T-23).
- 2026-09-29 15:44:40 : Enchaîner les tâches sans demander l'accord à chaque fois.
- 2026-09-29 16:21:10 : Boîte d'envoi retenue plutôt qu'une publication directe vers RabbitMQ pour les événements.

## Travaux

- 6117661 : T-01 environnement local et services d'appui
- 5978855, 30fe5b6, e9c6294, a288f27 : T-05, T-02, T-03, T-04 : comptes, cloisonnement, numéros, encodage
- 4dd1d1f, 033b452 : T-06 trois rôles PostgreSQL ; T-07 journal des messages partitionné
- 70c5673, f05f5dd : T-08 registre de crédits en écriture seule ; T-09 réservation sous concurrence
- 13f29da, 6e4512e, 0cd1d24 : T-10 bus d'événements ; T-11 files et paliers ; T-12 workers
- 0eb52d7, 3a81f0b : T-13 connecteur simulé ; T-14 corrélation des accusés
- 3d773f4, 742fa11, 988bcd7 : T-15 chaîne d'intégration ; T-16 journalisation ; T-17 sauvegarde
- 489abbd, 0c8d5e8, a5a0d60, 6b938b5 : T-18 recette et point de contrôle ; corrections d'image, de rôles et de restauration

## Reste à faire et risques

- Voir le registre des choix à confirmer (docs/a-confirmer.md).

## Bilan

Livré : T-01 à T-18. Vérifié : chaîne verte à 146 tests (2026-09-29 18:17:56), restauration refaite au critère exact (19:02:30). Reporté : rien.
