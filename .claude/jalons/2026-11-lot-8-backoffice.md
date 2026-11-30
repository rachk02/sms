# Lot 8, tableaux de bord, back-office, support et état du service (T-91 à T-104)

- Objectif : Compteurs pré-agrégés, recherche et fiche message, rôles d'agent, supervision, anti-spam, plafond du compte, billetterie, page d'état.
- Périmètre : T-91 à T-104 de docs/lot-8-taches.md.
- Ouverture : 2026-11-07 18:52:56
- Clôture : 2026-11-08 06:25:23
- Statut : clos

## Décisions

- 2026-11-07 18:52:56 : Billetterie intégrée ; page d'état derrière une abstraction de dépôt (hébergeur non choisi).
- 2026-11-07 19:15:28 : T-91 : le contrôle des compteurs lit journal et compteurs dans un même instantané (REPEATABLE READ).

## Travaux

- be050cd, 689431c, 0c5ebdd, 39b4dc3 : Décisions ; T-91 compteurs ; T-92 tableau de bord
- 889ca7e, b58542e, 6ff26b3, 31e2684 : T-93 recherche ; T-94 fiche message ; T-95 rôles et gestion des clients
- 1881055, fcd5d41, dec0ca3, 595f8f4, 85b6bc9 : T-96 supervision ; T-97 connecteurs ; T-98 grilles ; T-99 anti-spam ; T-100 trafic artificiel
- fe130c8, 80ae80d, 5a65703 : T-101 plafond du compte ; T-102 billetterie ; T-103, T-104 page d'état et point de contrôle
- fc9de40, 7248427, cc5726f, 9cd7389, 39f5b1a : Correctifs de tests et de CI nés des alertes rouges du lot

## Reste à faire et risques

- Hébergeur de la page d'état à choisir.

## Bilan

Livré : T-91 à T-104. Vérifié : point de contrôle T-104, CI revenue verte après des correctifs de tests (2026-11-07 20:14:08, 20:21:19 ; 2026-11-08 05:16:26, 05:20:09, 06:09:31). Reporté : hébergeur de la page d'état.
