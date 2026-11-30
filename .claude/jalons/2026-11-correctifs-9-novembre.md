# Chantier : correctifs décidés le 9 novembre (A1 à E)

- Objectif : Appliquer les décisions de docs/decisions-2026-11-09.md, dans l'ordre fixé.
- Périmètre : A1 à A10, B1 à B6, C1 à C6, D1, D2, E.
- Ouverture : 2026-11-09 08:33:22
- Clôture : en cours
- Statut : en cours

## Décisions

- 2026-11-09 08:33:22 : L'utilisateur confie la conduite de la journée à la session « Niveau d'avancement du projet » ; contenus de A1 à E dans docs/decisions-2026-11-09.md.
- 2026-11-09 10:07:43 : Arrêt demandé par l'utilisateur jusqu'à la réinitialisation de sa limite.
- 2026-11-26 12:06:46 : Ordre direct de l'utilisateur dans le terminal : pousser la corrélation des accusés et B1.
- 2026-11-26 12:54:30 : Run de CI rouge sur B3 : test à la racine non couvert ; règle retenue : chercher les champs retirés dans tout le dépôt avant chaque push.

## Travaux

- bbf8e2a : Décisions du 9 novembre et registre annoté
- 06c10c4, df2e719, c109e18, 52ee45a : A2 mot de passe oublié ; A3 freinage par adresse ; A1 repli en mémoire quand Redis tombe ; A4 lien d'export
- 83dfb93 : Documentation : C6, corrélation des accusés, arrêt de mi-journée
- de9ca1c : RabbitMQ figé à 4.3.6 (2026-11-26 10:55:57)
- cce450f, 660d918 : Corrélation des accusés : la panne de Redis ne coûte que de la vitesse
- 42ac349 : B1 : un seul achat par transaction de paiement
- 8035196, c7f47e2 : B3 : journal d'audit en UUID simples ; correction du test du lot 8

## Reste à faire et risques

- À faire, dans l'ordre : A7, A5, A6, B2, C1, C2, C3, A8, A10, B4, B6, D1, C4, B5 (inactif), E, C6, D2.
- C2 change ce que paient les clients : confirmation écrite de l'utilisateur dans le terminal avant tout push.
- Zones délicates (registre de crédits, corrélation, cloisonnement) : relecture par la session responsable avant tout push.
- Migration credits 0007 : vérifier qu'aucune base ne contient deux ACHAT de même référence paiement: avant déploiement.
- Piste : étendre le disjoncteur de core.repli à tolerer et à retrouver (Redis muet).
- Interface fidèle à copier : en attente de l'ordre direct de l'utilisateur et du message de la session responsable.

## Bilan

À la clôture.
