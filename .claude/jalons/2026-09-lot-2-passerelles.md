# Lot 2, passerelles et accusés (T-19 à T-30)

- Objectif : Contrat des passerelles, simulateur, Jasmin, soumission sans doublon, accusés, santé des liaisons.
- Périmètre : T-19 à T-30 de docs/lot-2-taches.md.
- Ouverture : 2026-09-29 19:04:33
- Clôture : 2026-09-29 22:39:48
- Statut : clos

## Décisions

- 2026-09-29 19:57:48 : Décision prise seule, à revoir : quand la passerelle ne sait pas dire le sort d'une soumission interrompue, le message n'est pas resoumis.
- 2026-09-29 21:37:50 : F-03 : Jasmin retenu pour le moment, aucune nouvelle version n'étant annoncée.
- 2026-09-29 23:07:48 : Santé des liaisons : hystérésis, dégradée sous 85 %, rétablie à 90 %.

## Travaux

- 107b12d, d6274dc : T-19, T-20 contrat et statuts ; T-21 simulateur complet
- 25825a4, a3b6b58 : T-22 Jasmin et SMPPSim ; T-23 adaptateur Jasmin
- 3c092cd, 9f79a42, 32927f1 : T-24 envoi unitaire ; T-25 soumission en trois temps sans doublon
- b3d1fcc, c53789f, 2b48bda : T-26 corrélation alignée sur la validité ; T-27 transitions ; T-28 SMS entrants
- 59c3238, 5e9f397, f986e0b : T-29 santé des connecteurs ; T-30 point de contrôle contre Jasmin et SMPPSim

## Reste à faire et risques

- Aucune nouvelle version de Jasmin annoncée : F-03 à revoir si cela change.

## Bilan

Livré : T-19 à T-30. Vérifié : point de contrôle du lot 2 (2026-09-29 22:26:29) et relecture du lot (22:39:48), avec deux corrections. Reporté : rien.
