# Chantier : risques techniques consignés (point 3 du reste à faire)

- Objectif : traiter les quatre risques techniques restés ouverts au registre après le chantier du 9 novembre.
- Périmètre : accusés Jasmin de niveau 1 en erreur, TRUNCATE sur le registre de crédits, connexion refusée comptée au sort inconnu, Redis muet.
- Ouverture : 2026-12-01 05:14:16
- Clôture : 2026-12-01 08:27:28
- Statut : clos

## Décisions

- 2026-12-01 05:14:16 : L'utilisateur demande le point 3, en commençant par Jasmin, et tout ce qui ne demande pas son intervention ; le point 1 (décisions et démarches qui lui reviennent) attend.
- 2026-12-01 05:33:26 : L'utilisateur autorise le push de la branche correctif-point-3 une fois les tests à base verts.
- 2026-12-01 05:51:09 : TRUNCATE non retiré : la remise à zéro des tests vide la base sous le rôle applicatif et la production ne l'accorde pas ; contrôle `verifier_base --production` à la place.
- 2026-12-01 05:51:09 : Un message freiné une fois par l'opérateur perd son accusé final et reste facturé : décision d'argent laissée à l'utilisateur, consignée au registre avec trois options.

## Travaux

- 763c899 : refus final du SMSC au niveau 1 rejeté ; accusé arrivé avant sa soumission repris sous verrou commun (index telecom 0008) ; SoumissionNonPartie sur connexion refusée ; coupe-circuit Redis commun au processus ; `verifier_base --production` (2026-12-01 05:51:09) ; poussé avec l'accord de l'utilisateur.
- b8e9d61 : partition du mois précédent dans test_dossier_preuve.
- 20ee060 : facturation vérifiée de bout en bout, passerelle déjà tombée en SoumissionNonPartie, valeur de demarrer.sh vérifiée par simulation (2026-12-01 06:41:02).

## Reste à faire et risques

- CI de 763c899 rouge sur test_dossier_preuve (partition du mois précédent absente en début de mois, sans lien avec le point 3), corrigée par le commit suivant (2026-12-01 06:28:52).
- À trancher par l'utilisateur : facturation d'un message freiné par l'opérateur (registre, section des relectures E).
- Au déploiement : lancer `verifier_base --production`.

## Bilan

Clos le 2026-12-01 08:27:28.

- Livré : refus final du SMSC au niveau 1 rejeté, sans facturation en règlement à la livraison ; accusé arrivé avant sa soumission repris sous verrou ; connexion refusée et passerelle déjà tombée sans sort inconnu ; coupe-circuit Redis commun au processus ; contrôle `verifier_base --production` des droits TRUNCATE.
- Vérifié : sources de Jasmin 0.11.0 lues ; test de course rouge sans le verrou ; facturation de bout en bout ; lecture de la valeur de demarrer.sh simulée (conteneur Jasmin non démarré, mémoire du poste basse) ; CI verte sur 20ee060 (run 46592390377, 1525 passés, 4 ignorés).
- Non fait : retrait de TRUNCATE sur le poste de développement, dont la remise à zéro des tests dépend.
- Reste à l'utilisateur : facturation d'un message freiné par l'opérateur (trois options au registre) ; au déploiement, `verifier_base --production`.
