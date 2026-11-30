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
- 2026-11-30 17:50:20 : L'utilisateur demande d'enchaîner les correctifs restants par lots, avec relecture par lot de la session responsable ; Docker arrêté (Docker Desktop ne répond plus) ; la session interface sera créée par l'utilisateur. Découpage des lots ci-dessous, à lire par sms-f3 au redémarrage.
- Lot 1, hors argent et hors zones délicates : A8, A10, B6, D1. sms-f3 les fait d'affilée, un commit local par correctif, puis envoie la liste des hashes ; la session responsable relit le lot entier, puis autorise le push du lot.
- Lot 2, droits et exploitation : C1, C3, C4, puis B4 (migration dédiée de core, zone voisine du cloisonnement : commit local, push après relecture et accord de l'utilisateur dans le terminal de sms-f3).
- Lot 3 : B5 construite et inactive, E (relectures de sécurité, lecture d'abord), C6, D2. C2 reste à part : confirmation écrite de l'utilisateur dans le terminal de sms-f3 avant tout push.

## Travaux

- bbf8e2a : Décisions du 9 novembre et registre annoté
- 06c10c4, df2e719, c109e18, 52ee45a : A2 mot de passe oublié ; A3 freinage par adresse ; A1 repli en mémoire quand Redis tombe ; A4 lien d'export
- 83dfb93 : Documentation : C6, corrélation des accusés, arrêt de mi-journée
- de9ca1c : RabbitMQ figé à 4.3.6 (2026-11-26 10:55:57)
- cce450f, 660d918 : Corrélation des accusés : la panne de Redis ne coûte que de la vitesse
- 42ac349 : B1 : un seul achat par transaction de paiement
- 8035196, c7f47e2 : B3 : journal d'audit en UUID simples ; correction du test du lot 8
- 498948b : A7 : appels internes en http exemptés de la redirection (rappel de Jasmin, métriques) ; CI verte (2026-11-30)
- a82ae11 : A5 : webhooks en production limités aux ports 443 et 8443 ; CI verte (2026-11-30)
- 1050841 : A6 : pièces jointes des tickets servies en téléchargement ; CI verte, test contre le vrai MinIO passé (2026-11-30)
- c48ad19 : B2 : seul le XOF crédite un paiement ; poussé avec l'accord de l'utilisateur, CI verte (2026-11-30)

## Reste à faire et risques

- À faire, dans l'ordre : A7, A5, A6, B2, C1, C2, C3, A8, A10, B4, B6, D1, C4, B5 (inactif), E, C6, D2. Mise à jour du 2026-11-30 : A7, A5, A6 et B2 sont faits ; il reste 13 correctifs, repris par lots (voir Décisions).
- Avant déploiement : lire les adresses des points de réception actifs (A5) et prévenir les clients hors 443 et 8443 ; le futur fournisseur de paiement doit rendre la devise exacte XOF (B2) ; décider si les pièces KYC et le mandat passent en téléchargement forcé (A6).
- C2 change ce que paient les clients : confirmation écrite de l'utilisateur dans le terminal avant tout push.
- Zones délicates (registre de crédits, corrélation, cloisonnement) : relecture par la session responsable avant tout push.
- Migration credits 0007 : vérifier qu'aucune base ne contient deux ACHAT de même référence paiement: avant déploiement.
- Piste : étendre le disjoncteur de core.repli à tolerer et à retrouver (Redis muet).
- Interface fidèle à copier : en attente de l'ordre direct de l'utilisateur et du message de la session responsable.

## Bilan

À la clôture.
