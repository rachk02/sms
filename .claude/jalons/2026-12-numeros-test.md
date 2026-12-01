# Chantier : numéros de test du bac à sable

- Objectif : qu'un compte au palier Découverte puisse déclarer ses numéros de test et les vérifier, sans passer par les tests ou le back-office.
- Périmètre : service d'envoi du code, contrôles du bac à sable et de la liste noire, lectures du client, écran minimal du compte.
- Ouverture : 2026-12-01 13:00:39
- Clôture : 2026-12-01 18:11:39
- Statut : clos

## Décisions

- 2026-12-01 13:00:39 : L'utilisateur choisit un écran minimal, chaque numéro confirmé par un code envoyé par SMS gratuit.

## Travaux

- 2026-12-01 15:07:49 : branche `numeros-test`, partie de c416c87 ; service, écran, tests et registre.

- 2026-12-01 15:32:49 : f3190b4, plafond du jour compté après le verrou (défaut trouvé par le test de concurrence), route inscrite à la table des droits.
- 2026-12-01 16:29:53 : main repris (PR n° 5), étape 7 du guide et dépannage Découverte complétés (2aaa1b4).
- 2026-12-01 18:11:39 : CI 46692829096 verte, main avancé en avance rapide jusqu'à 6f7e8e7.

## Reste à faire et risques

- Bornes du code gratuit et réserve aux administrateurs à confirmer par l'utilisateur (registre).
- Sans table des préfixes en local, le code est refusé (réseau inconnu).

## Bilan

Clos le 2026-12-01 18:11:39. Livré : écran /compte/numeros-test, code gratuit de nature CODE, bornes (une minute, vingt par jour, cinq essais), code invisible du client, guide de l'API à jour. Vérifié par la CI ; pas d'essai manuel sur le poste (pas de Docker faute de mémoire, pas de table des préfixes). Reporté : confirmation des bornes et de la réserve aux administrateurs par l'utilisateur.
