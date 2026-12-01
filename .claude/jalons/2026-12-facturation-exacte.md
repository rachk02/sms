# Chantier : facturation exacte des messages refusés par le SMSC (point 9)

- Objectif : ne facturer que ce que le réseau a accepté et, en règlement à la livraison, que ce qu'il a livré.
- Périmètre : resoumissions des refus temporaires du SMSC par la plateforme au lieu de Jasmin ; remboursement automatique en règlement à la soumission d'un message que le réseau n'a jamais accepté.
- Ouverture : 2026-12-01 10:48:37
- Clôture : 2026-12-01 12:28:17
- Statut : clos

## Décisions

- 2026-12-01 10:48:37 : L'utilisateur choisit la facturation exacte (« soyons honnêtes avec nos utilisateurs ») : option c du registre, les resoumissions passent de Jasmin à la plateforme.
- 2026-12-01 11:03:10 : Pendant ce chantier, schéma des courriels par file de sms-a8 approuvé (point 1, chantier de l'environnement de développement, hors de ce chapitre).
- 2026-12-01 11:05:33 : L'utilisateur demande le remboursement automatique en règlement à la soumission, et le push quand c'est vert.

## Travaux

- Branche locale `facturation-exacte`, partie de 831671e : Jasmin sans resoumission (`submit_error_retrial` vide, vérifié sur les sources 0.11.0) ; refus temporaire au niveau 1 rendu temporaire, transporté par la file des accusés et la table des orphelins ; retour SOUMIS vers EN_FILE réservé à ce refus ; file différée d'une minute par file d'envoi ; dix refus au plus puis REJETE ; accusé d'une soumission antérieure rangé orphelin ; compteur d'émis corrigé ; règlement de la soumission relu sous verrou ; événement `journal.message.non_accepte` et `credits.rembourser_message` (RECREDIT unique par message, credits 0008) ; clôture de compte qui retranche le remboursement du consommé.

- 46ee6da : test des files du worker des accusés mis à jour (file des remboursements), après la première CI rouge.
- b3963ef : main reçu par fusion, sans réécriture ; CI run 46642759434 verte ; main avancé en avance rapide (2026-12-01 12:28:17).

## Reste à faire et risques

- Une copie différée perdue par le courtier laisse le message EN_FILE, comme pour les paliers de réessai.
- Le coût réel affiché d'une campagne inclut ses messages remboursés.
- Ordre de mise en service : Jasmin redémarré avec le nouveau `demarrer.sh` avant les workers.

## Bilan

Clos le 2026-12-01 12:28:17.

- Livré : la plateforme resoumet les refus temporaires du SMSC, Jasmin n'en resoumet plus aucun ; dix refus au plus puis rejet ; un message que le réseau n'a jamais accepté ne coûte rien, non consommé s'il est refusé avant son règlement, remboursé sinon, une seule fois.
- Vérifié : sources de Jasmin 0.11.0 lues ; tests locaux sur base séparée (42, 216 et 202 passés ; partie api et tests arrêtée faute de mémoire) ; revue du conseiller avant et après l'écriture ; CI verte sur b3963ef (1553 passés, 4 ignorés).
- Reporté : coût réel affiché d'une campagne qui inclut ses messages remboursés ; copie différée perdue par le courtier ; resoumission finie au sort inconnu qui garde la consommation de la première soumission.
- Mise en service : redémarrer Jasmin avec le nouveau demarrer.sh avant les workers.
