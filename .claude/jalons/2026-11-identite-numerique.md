# Chantier : identité numérique (nom Sira, logo, couleurs, kit)

- Objectif : doter le produit (nom retenu : Sira) d'un logo, d'une palette et d'un kit, avant la refonte de l'interface et les pages publiques.
- Périmètre : logo abstrait sans lettre, déclinaisons, icônes, couleurs, guide d'usage. Hors périmètre : intégration au dépôt, interface, pages publiques.
- Ouverture : 30 novembre 2026.
- Clôture : à venir.
- Statut : en cours.

## Décisions

- [2026-11-30 09:06:07] Ordre décidé avec l'utilisateur : proposition de logo, puis identité numérique, puis pages (journal).
- [2026-12-01 21:56:46] L'utilisateur garde le violet #4A2A78 et fait commencer par la correction du kit, avant la vérification de la marque et du domaine (journal).
- [2026-12-01 22:32:26] Correction des lignes de palette : le kit n'est pas validé et l'utilisateur compte changer les couleurs ; pas d'intégration au dépôt avant sa validation (journal).
- [2026-11-30 09:31:00] Piste D retenue : Envoi, un carré dont un quart part en livraison (journal).
- [2026-11-30 10:04:01] Correction de la ligne précédente : l'utilisateur écarte Envoi et le nom EL-IMMEKA SMS, retient le nom Sira (voir le journal du 30 novembre) puis la piste D, le giratoire, et demande le kit complet.
- [2026-11-30 10:27:15] Palette retenue : variante A, violet et corail ; l'interface est blanche et noir profond, le violet n'y est pas mis en avant (journal). Corrige la palette vert et or proposée plus tôt.

## Travaux

- Premières pistes avec lettres rejetées par l'utilisateur ; trois pistes abstraites produites, puis un deuxième tour de versions améliorées (journal du 30 novembre).
- [2026-11-30 09:31:01] Kit produit dans `docs_of_interest/identite/kit/` (hors git) : SVG, PNG, icônes web, jetons CSS, planche, guide d'usage. Aucun commit de code.
- [2026-11-30 10:04:02] Kit Sira produit dans `docs_of_interest/identite/kit/` (hors git) : 30 SVG, 13 PNG, icônes web, jetons CSS, planche, guide d'usage, scripts de reconstruction. L'ancien kit Envoi est conservé dans `kit-envoi-ecarte/`. Aucun commit de code.
- [2026-11-30 10:15:52] Planche de quatre palettes produite à la demande de l'utilisateur après sa question sur le choix de la couleur (`kit/presentation/palettes.png`).
- [2026-11-30 10:20:14] Planche de palettes refaite en mode clair (fond blanc) et mode sombre (noir profond), avec ton éclairci du principal sur noir (`kit/presentation/palettes.png`). Le kit en cours reste en vert et or sur papier, à recaler selon le choix.
- [2026-11-30 10:27:16] Kit régénéré en violet et corail (32 SVG, 13 PNG, icônes web, jetons CSS clair et sombre, guide version 2.0). Le vert et or des lignes précédentes est remplacé.
- [2026-12-01 21:53:34] Transfert de savoir de la session Kadenz reçu, résumé dans `docs_of_interest/identite/transfert-kadenz-2026-12-01.md` (hors git) ; plan local proposé à l'utilisateur (journal).
- [2026-12-01 22:03:55] Kit corrigé en version 2.1 (hors git) : source unique `couleurs.json`, sélection sans barre d'un seul côté, Manrope vérifiée (licence et caractères français), petite coupe refaite et regardée à 16, 32 et 48 px (journal).

## Reste à faire et risques

- Confirmer le nom affiché (EL-IMMEKA SMS ou EL-IMMEKA) et les couleurs : vert et or sont une proposition, à recaler sur l'interface que l'utilisateur doit fournir (dossier `docs_of_interest/interface/` toujours absent).
- Recherche d'antériorité sur le symbole : non faite.
- Pantone non défini, CMJN approché, pas de PDF ni d'EPS.
- Intégration au dépôt (static, gabarits, favicon, courriels) : à faire par la session qui écrit le code, après validation de l'utilisateur.
- [2026-11-30 10:04:02] Correction : le nom affiché est SIRA, sans SMS ; reste à vérifier la marque (OAPI) et le nom de domaine, et le sens en mooré. Reste aussi à faire tester la lecture du symbole (risque de lecture comme icône de recyclage ou d'actualisation).
- [2026-11-30 10:27:16] Reste à faire : couleurs d'état de l'interface, confrontation du corail aux trois réseaux, confirmation de #000000 pour le noir profond, recalage sur l'interface à copier.

## Bilan

À la clôture.
