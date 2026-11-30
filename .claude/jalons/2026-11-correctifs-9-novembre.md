# Chantier : correctifs décidés le 9 novembre (A1 à E)

- Objectif : Appliquer les décisions de docs/decisions-2026-11-09.md, dans l'ordre fixé.
- Périmètre : A1 à A10, B1 à B6, C1 à C6, D1, D2, E.
- Ouverture : 2026-11-09 08:33:22
- Clôture : 2026-11-30 21:20:40
- Statut : clos

## Décisions

- 2026-11-09 08:33:22 : L'utilisateur confie la conduite de la journée à la session « Niveau d'avancement du projet » ; contenus de A1 à E dans docs/decisions-2026-11-09.md.
- 2026-11-09 10:07:43 : Arrêt demandé par l'utilisateur jusqu'à la réinitialisation de sa limite.
- 2026-11-26 12:06:46 : Ordre direct de l'utilisateur dans le terminal : pousser la corrélation des accusés et B1.
- 2026-11-26 12:54:30 : Run de CI rouge sur B3 : test à la racine non couvert ; règle retenue : chercher les champs retirés dans tout le dépôt avant chaque push.
- 2026-11-30 17:50:20 : L'utilisateur demande d'enchaîner les correctifs restants par lots, avec relecture par lot de la session responsable ; Docker arrêté (Docker Desktop ne répond plus) ; la session interface sera créée par l'utilisateur. Découpage des lots ci-dessous, à lire par sms-f3 au redémarrage.
- Lot 1, hors argent et hors zones délicates : A8, A10, B6, D1. sms-f3 les fait d'affilée, un commit local par correctif, puis envoie la liste des hashes ; la session responsable relit le lot entier, puis autorise le push du lot.
- Lot 2, droits et exploitation : C1, C3, C4, puis B4 (migration dédiée de core, zone voisine du cloisonnement : commit local, push après relecture et accord de l'utilisateur dans le terminal de sms-f3).
- Lot 3 : B5 construite et inactive, E (relectures de sécurité, lecture d'abord), C6, D2. C2 reste à part : confirmation écrite de l'utilisateur dans le terminal de sms-f3 avant tout push.
- 2026-11-30 18:09:45 : La session sms-fb reprend l'écriture des correctifs à la place de sms-f3, injoignable, et tranche les décisions courantes au nom de l'utilisateur ; relecture par lot de la session responsable, push après son accord.
- 2026-11-30 18:41:27 : D2 reporté faute de Docker : la mesure avant et après chaque fichier demande une base locale. C2 confirmé par l'utilisateur dans le terminal de la session responsable.
- 2026-11-30 18:55:36 : E : le type de campagne choisi par le client, les accusés Jasmin de niveau 1 en erreur, TRUNCATE sur le registre et la connexion refusée comptée au sort inconnu sont écartés et consignés dans docs/a-confirmer.md ; le premier est une décision à prendre.
- 2026-11-30 20:09:53 : L'utilisateur confirme : pousser correctif-b4 et correctif-e-credits après leurs tests à base en local ; type de campagne, option b (toute campagne dans la fenêtre légale et en file de masse, seuls les envois unitaires de l'API exemptés).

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
- e3a8403, 0258e98, 60e535b : lot 1 : A10 délai DNS des workers ; B6 500 000 lignes par import ; D1 débit mesuré par l'écart médian (2026-11-30 18:15:16) ; poussé, CI verte
- 87b0898, 0d2ecce, c4a8215 : lot 2 : C1 palier et plafonds par rôle ; C3 rapprochement à 02 h 00 heure de Ouagadougou ; C4 alertes par courriel (2026-11-30 18:33:35) ; poussé
- 56c89b2 : B4 sur la branche locale correctif-b4, non poussé, accord de l'utilisateur attendu (2026-11-30 18:33:35)
- c24d506, 6cb6b57, da99d43, dab497a : lot 3, première partie : C2 la grille publique plafonne le prix ; C4-bis objet sur une ligne ; B5 purge construite et inactive ; C6 commande rejouer_rebut (2026-11-30 18:41:27) ; poussé
- ff2ae8d : B5-bis : purge suspendue sans les identifiants du propriétaire ; relu et approuvé par la session responsable, en local
- ffbd64b, c0735b4, 82326f4, b25a58b, a37a12a : E, hors zones délicates : injection Alpine, segment désactivé, passerelle tombée gardée, sort inconnu d'un message en file, documentation (2026-11-30 18:55:36) ; en local, relecture demandée
- 1ab5b2a, ee01530 : E, registre de crédits, branche locale correctif-e-credits : réservation au sort inconnu gardée, remboursement à la clôture sous verrou (2026-11-30 18:55:36) ; non poussé, accord de l'utilisateur attendu
- a3e7771, b3348e4, eef8fb9 : B4 (test du consommateur mort sous le rôle des workers) et branche crédits fusionnés sur main après tests à base en local et accord de l'utilisateur ; poussé (2026-11-30 20:51:48)
- d8e8491, 379898b, 3fb9ef4 : type de campagne, option b, relu et approuvé, poussé ; l'envoi de test reste unitaire et prioritaire, choix consigné au registre
- d8e8491 : type de campagne, option b (2026-11-30 20:51:48) ; en local, relecture demandée

## Reste à faire et risques

- À faire, dans l'ordre : A7, A5, A6, B2, C1, C2, C3, A8, A10, B4, B6, D1, C4, B5 (inactif), E, C6, D2. Mise à jour du 2026-11-30 : A7, A5, A6 et B2 sont faits ; il reste 13 correctifs, repris par lots (voir Décisions).
- Avant déploiement : lire les adresses des points de réception actifs (A5) et prévenir les clients hors 443 et 8443 ; le futur fournisseur de paiement doit rendre la devise exacte XOF (B2) ; décider si les pièces KYC et le mandat passent en téléchargement forcé (A6).
- C2 change ce que paient les clients : confirmation écrite de l'utilisateur dans le terminal avant tout push.
- Zones délicates (registre de crédits, corrélation, cloisonnement) : relecture par la session responsable avant tout push.
- Migration credits 0007 : vérifier qu'aucune base ne contient deux ACHAT de même référence paiement: avant déploiement.
- Piste : étendre le disjoncteur de core.repli à tolerer et à retrouver (Redis muet).
- Interface fidèle à copier : en attente de l'ordre direct de l'utilisateur et du message de la session responsable.
- Mise à jour du 2026-11-30 18:55:36 : tous les correctifs sont écrits sauf D2, reporté faute de Docker. Branches locales à présenter à l'utilisateur : correctif-b4 et correctif-e-credits. Les tests à base des lots 2, 3 et E n'ont tourné qu'en CI, ou pas encore.
- Décision à prendre (E) : qui décide qu'une campagne est transactionnelle ; aujourd'hui le client, ce qui contourne la fenêtre légale et occupe les files prioritaires communes.
- Mise à jour du 2026-11-30 20:51:48 : décision prise (option b), corrigée par d8e8491.

## Bilan

Clos le 2026-11-30 21:20:40.

- Livré : A1 à A10, B1 à B6 (B5 construite et inactive), C1 à C6, D1, E (sécurité, crédits et option b du type de campagne).
- Vérifié en CI sur main : run 46502947230 (C6-quater, 1499 passés) ; run 46508556600 (fusions B4 et crédits, 1504 passés, 4 ignorés) ; run 46510801593 (option b, 1506 passés, 4 ignorés).
- Vérifié en local, base et courtier réels : C6-quater quinze fois de suite et sa contre-épreuve ; branche crédits (109 tests de credits, test_cloture et sa contre-épreuve sans verrou) ; aller-retour de la migration 0045 lu par has_table_privilege ; option b (17 tests, les 4 nouveaux rouges sans le correctif).
- Reporté puis clos sans conversion : D2, première piste (2026-11-30 21:20:40) ; la piste du vidage limité aux tables touchées est notée pour l'utilisateur, non ouverte.
- Reste à l'utilisateur : la durée de conservation de B5, après avis juridique.
- Avant déploiement : adresses des webhooks hors 443 et 8443 (A5) ; devise XOF exacte du futur fournisseur de paiement (B2) ; absence de doublon paiement: avant la migration credits 0007 ; mandataire inverse qui écrase X-Forwarded-Proto ; levée des écarts de la politique de sécurité du contenu à la refonte (A8).
