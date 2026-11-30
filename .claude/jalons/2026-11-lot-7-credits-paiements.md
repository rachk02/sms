# Lot 7, crédits, grilles, paiements et facturation (T-77 à T-90)

- Objectif : Registre tracé, règlement, grilles tarifaires, rappels de paiement, rechargement, facture, clôture de compte.
- Périmètre : T-77 à T-90 de docs/lot-7-taches.md.
- Ouverture : 2026-11-06 05:30:30
- Clôture : 2026-11-06 14:17:45
- Statut : clos

## Décisions

- 2026-11-06 05:30:30 : Ouverture du lot : règlement à la soumission par défaut, à la livraison en option.
- 2026-11-06 06:29:41 : Priorité au backend : aucun travail d'écran au-delà du strict nécessaire en attendant la refonte du frontend.
- 2026-11-06 12:17:37 : T-81 : sans grille publiée en vigueur, refus clair.
- 2026-11-06 12:38:19 : T-83 : entre grille négociée et promotion, le client paie le plus bas, réseau par réseau.
- 2026-11-06 12:54:31 : Rechargement par multiples de 50 FCFA HT, TVA désactivable par configuration.
- 2026-11-06 14:01:28 : T-89 : les envois consomment les crédits offerts avant les crédits payés.

## Travaux

- 70ee395, b6ebb19, 92bedb6, 7892a6f : Décisions ; T-77 écritures tracées ; constat sans accusé ; T-78 règlement
- 1418bad, 7931a79, 4cd3263 : T-79 concurrence sur le solde ; T-80 rapprochement quotidien
- c7b98c6, 6d996f4, ec639f6, 18fc28b : T-81 à T-83 grilles, coût figé, priorité ; grilles au super-administrateur
- 8e1b872, 862040f, 8cb4156, 7f7bf3e : T-84 rappels de paiement ; T-85 crédit ; T-86 rechargement
- decfe47, 291e832, f7761d7, 5a3bab8, 2648068, 30988a3 : T-87 paiements manuels ; T-88 facture ; T-89 clôture ; T-90 point de contrôle

## Reste à faire et risques

- Unicité de l'ACHAT par paiement ajoutée le 26 novembre (B1).

## Bilan

Livré : T-77 à T-90. Vérifié : point de contrôle T-90, du rechargement simulé à la facture, avec rejeu du rappel sans double crédit (2026-11-06 14:17:45). Reporté : rien.
