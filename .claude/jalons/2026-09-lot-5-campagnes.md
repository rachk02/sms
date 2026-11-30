# Lot 5, campagnes (T-55 à T-68)

- Objectif : Modèles de message, expéditeurs, campagnes, diffusion par réseau et débit, pause, programmation, lissage, suivi.
- Périmètre : T-55 à T-68 de docs/lot-5-taches.md.
- Ouverture : 2026-09-30 15:44:02
- Clôture : 2026-11-05 19:46:03
- Statut : clos

## Décisions

- 2026-09-30 15:44:02 : Envoi de test facturé comme un unitaire, rien de gratuit pour l'instant.
- 2026-09-30 16:05:29 : contacts descend en troisième couche ; ordre des couches vérifié par un test.
- 2026-09-30 21:35:49 : Jusqu'au lot 7, un message consomme son crédit à la soumission.
- 2026-11-05 13:31:31 : Le bilan de l'écran de campagne, compté au journal à l'affichage, est une exception temporaire.
- 2026-11-05 19:46:03 : Passage à 40 000 destinataires arrêté faute de mémoire ; point de contrôle à taille réglable, mille destinataires dans la suite.

## Travaux

- c268337, 3fa4b79, 885f3da, 63fe95f : Décisions ; couches ; T-55 à T-57 modèles et encodage
- a2b1b2f, 0b2f942, d9d43e4 : T-58 à T-60 expéditeurs ; consommation à la soumission
- 83d97b7, 10e8ced, 3b4de53 : T-61 confirmation ; T-62 publication ; T-63 débit par réseau
- 2ad6abe, 7e330c9, d7db86d, 13f5b93 : T-64 pause, reprise, annulation ; T-65 programmation
- 422f201, cca0ee6, 40a565b : T-66 lissage ; T-67 suivi en direct ; T-68 point de contrôle

## Reste à faire et risques

- Passage à 40 000 messages non rejoué sur le poste de développement (T-68, remarque 2026-11-05 17:55:26).

## Bilan

Livré : T-55 à T-68. Vérifié : point de contrôle T-68 à taille réglable, bilan du lot écrit (2026-11-05 19:46:03). Reporté : la mesure à 40 000.
