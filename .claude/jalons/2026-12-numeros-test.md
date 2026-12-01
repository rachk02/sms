# Chantier : numéros de test du bac à sable

- Objectif : qu'un compte au palier Découverte puisse déclarer ses numéros de test et les vérifier, sans passer par les tests ou le back-office.
- Périmètre : service d'envoi du code, contrôles du bac à sable et de la liste noire, lectures du client, écran minimal du compte.
- Ouverture : 2026-12-01 13:00:39
- Clôture :
- Statut : en cours

## Décisions

- 2026-12-01 13:00:39 : L'utilisateur choisit un écran minimal, chaque numéro confirmé par un code envoyé par SMS gratuit.

## Travaux

- 2026-12-01 15:07:49 : branche `numeros-test`, partie de c416c87 ; service, écran, tests et registre.

## Reste à faire et risques

- CI de la branche, puis fusion sur main en avance rapide.
- Bornes du code gratuit et réserve aux administrateurs à confirmer par l'utilisateur (registre).
- Sans table des préfixes en local, le code est refusé (réseau inconnu).
