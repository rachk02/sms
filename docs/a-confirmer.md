# Choix en attente de confirmation, lots 7 à 9

Ce registre rassemble, pour l'utilisateur, les choix faits pendant les lots 7
à 9 sans lui avoir été posés. Chacun reste à confirmer ou à corriger : rien ici
n'est une décision de l'utilisateur. La source de chaque point est la section
de la tâche dans `docs/lot-N-taches.md`, qui fait foi ; ce fichier ne fait que
les regrouper. Quand le lot n'écrit pas de justification, la ligne le dit, rien
n'est ajouté après coup.

Établi le 8 novembre 2026. Les décisions déjà prises par l'utilisateur (en tête
de chaque lot, ou marquées comme telles dans une tâche) n'y figurent pas.

Le 9 novembre 2026, une partie des points a été tranchée par la session
responsable, par délégation de l'utilisateur : chacun porte la mention « Tranché
le 9 novembre », avec le code de sa décision dans `decisions-2026-11-09.md`.

## En tête : point de sécurité

**T-107, quotas, mode permissif quand Redis tombe** (`docs/lot-9-taches.md`).

Tranché le 9 novembre (A1), voir `decisions-2026-11-09.md`. Repli sur des
compteurs en mémoire par processus, aux mêmes limites.

- Choix retenu : si Redis est indisponible, l'appel à l'API est servi sans
  quota ni en-têtes de quota ; l'erreur s'écrit au journal applicatif et
  l'événement `api.quota.permissif` part à l'exploitation, une fois par minute
  et par processus au plus. Le plafond du compte, lui aussi dans Redis, tombe
  avec.
- Justification écrite : ce qui part reste borné par le crédit du compte ;
  couper toute l'API pour une panne de cache coûterait plus cher à tous les
  clients que le risque d'une heure sans quota.
- Pourquoi c'est un point de sécurité : pendant la panne, une clé volée ou un
  intégrateur en boucle n'est plus freiné que par le solde du compte, et le
  plafond qui déclenche la suspension automatique (T-101) ne compte plus rien.
  Les deux voies sont défendables (servir ou refuser) ; le choix revient à
  l'utilisateur.

**Redis indisponible, deux comportements opposés à mettre côte à côte.**

Tranché le 9 novembre (A1), voir `decisions-2026-11-09.md`. Connexion et
second facteur restent fermés.

| Chemin | Redis indisponible | Effet |
|---|---|---|
| Quotas et plafond de l'API (T-107) | ouvert : l'appel est servi sans quota | l'API continue de servir, sans frein autre que le solde |
| Connexion à l'interface (verrouillage par courriel) | fermé : l'erreur remonte | aucune nouvelle connexion, agents du back-office compris |
| Second facteur (compteur des codes refusés) | fermé : l'erreur remonte | aucun code vérifié, donc aucune session ne passe le second facteur |

Les sessions vivent en base, pas dans Redis : une session déjà ouverte et
déjà vérifiée continue de servir pendant la panne. Ce sont les nouvelles
connexions qui sont refusées. Le refus fermé est le choix sûr pour la
connexion et le second facteur ; mais pendant une panne de Redis, l'API
reste ouverte quand l'interface ne l'est plus, et les agents qui devraient
intervenir ne peuvent pas se connecter. Une règle commune est à décider par
l'utilisateur. Relevé par la session responsable en l'absence de
l'utilisateur, sans changement de code.

## Points ouverts, à trancher par l'utilisateur

Ce ne sont pas des choix faits, mais des décisions qui manquent.

- **T-88, factures** : mentions obligatoires d'une facture au Burkina Faso,
  format de numérotation, obligation éventuelle de certification ou de
  transmission à l'administration fiscale (DGI). L'émission reste coupée tant
  que l'identité de l'émetteur (raison sociale, RCCM, IFU, régime fiscal,
  adresse) n'est pas renseignée. La formule à porter sans TVA (« TVA non
  appliquée ») est à valider avec le comptable.
- **T-103, page d'état** : l'hébergeur statique, séparé de la plateforme, et
  son compte. La page reste en `noindex` tant qu'elle n'a pas son domaine.
- **T-89, clôture** : la durée de rétention du journal des messages, laissée à
  trancher depuis le lot 6.
  Tranché le 9 novembre (B5), voir `decisions-2026-11-09.md`.
  Purge construite et inactive le 30 novembre. Pour l'activer : régler
  `JOURNAL_RETENTION_MOIS` (douze au moins, après validation juridique) et
  fournir les identifiants du propriétaire à l'ordonnanceur.
- **D2, vitesse des tests** : reporté le 30 novembre faute de Docker. La
  conversion des fichiers en transaction simple se mesure avant et après, et
  se vérifie, sur une base locale.
  Close le 30 novembre sans conversion : aucun fichier ne s'y prête (13 des
  14 candidats changent de rôle par une fixture qui impose transactional_db,
  test_cloisonnement doit rester transactionnel ; détail dans
  `decisions-2026-11-09.md`). Piste pour l'utilisateur, non ouverte : ne
  vider que les tables touchées par un test.
- **T-110, documentation** : le troisième critère (un intégrateur réussit un
  premier envoi en bac à sable sans poser de question) se vérifie avec une
  personne qui ne connaît pas le projet.
- **T-97, connecteurs** : la recopie automatique vers Jasmin de l'hôte, de
  l'identifiant et du secret saisis au back-office (lot 10 ou mise en
  production).
  Tranché le 9 novembre (C5), voir `decisions-2026-11-09.md`. La recopie reste
  manuelle, par script, au lancement.
- **Lot 1, journal d'audit** (relevé par l'audit d'avant-lancement du
  8 novembre 2026) : `core.Audit` porte deux `ForeignKey`, `auteur` vers
  `comptes.Utilisateur` et `client` vers `comptes.Client`, depuis le commit
  b4175d9 qui a déplacé l'audit dans `core`. Elles remontent d'une couche,
  `core` étant sous `comptes`. Correction possible, celle que la charte prévoit :
  deux UUID simples et indexés, la cohérence tenue par les services. Elle
  demande une migration de `core` sur une table que toutes les autres
  alimentent ; non corrigée, décidé par la session responsable en l'absence de
  l'utilisateur, à confirmer.
  Tranché le 9 novembre (B3), voir `decisions-2026-11-09.md`.
- **Tables sans cloisonnement par ligne** (même audit) : `comptes_code_secours`
  (codes de secours du second facteur, lot 3) et `core_evenement_traite`
  (traces d'idempotence des consommateurs de file) n'ont ni `client_id` ni
  politique. La première se lit par utilisateur, comme `comptes_utilisateur`
  que la charte laisse hors cloisonnement ; la seconde n'est écrite et lue que
  par les workers. À confirmer : les laisser ainsi, ou les réserver aux rôles
  qui s'en servent.
  Tranché le 9 novembre (B4), voir `decisions-2026-11-09.md`.

## Relectures de sécurité E, 30 novembre 2026

Quatre relectures en lecture seule : portail, campagnes, passerelle, registre
de crédits. Les défauts certains sont corrigés avec leur test (voir
`decisions-2026-11-09.md`, section E). Restent :

- **Type de campagne choisi par le client** (à trancher) : l'écran et
  `campagnes.services.creer` acceptent TRANSACTIONNEL et OTP sur la seule
  déclaration du client. Une campagne ainsi déclarée échappe à la fenêtre
  légale (`diffusion.hors_fenetre`, `diffusion.retenue`) et passe par les files
  prioritaires, communes à tous les clients d'un opérateur. Aucun document ne
  dit qui décide qu'une campagne est transactionnelle. Options : une
  autorisation donnée au client par le back-office ; les campagnes de l'écran
  toujours soumises à la fenêtre, seuls les envois unitaires de l'API
  exemptés ; laisser ainsi, risque accepté. Non corrigé.
  Tranché le 30 novembre par l'utilisateur : option b, corrigée par d8e8491.
  Toute campagne attend la fenêtre et reste sur les files de masse, quel que
  soit son type déclaré ; l'API ne crée pas de campagne, seuls ses envois
  unitaires et l'envoi de test d'une campagne (un message, au numéro du
  client) gardent la file prioritaire et l'exemption. Le type reste affiché à
  titre d'information.
  Choix consigné, accordé par la session responsable : l'envoi de test reste
  un envoi unitaire prioritaire, hors fenêtre, parce qu'il ne compte qu'un
  message, adressé au numéro du client lui-même.
- **Accusés Jasmin de niveau 1 en erreur** (à vérifier) :
  `jasmin.interpreter_rappel` écarte tout rappel qui n'est pas de niveau 2. Si
  le SMSC refuse le `submit_sm`, Jasmin n'enverrait que le rappel de niveau 1,
  avec l'erreur ESME : le message resterait SOUMIS, passerait SANS_ACCUSE et
  serait facturé au règlement à la livraison. Le comportement de Jasmin vient
  de la mémoire du relecteur, pas des sources : à vérifier sur Jasmin 0.11
  avant tout correctif, qui toucherait la corrélation des accusés.
  Vérifié le 1er décembre 2026 sur les sources de la 0.11.0
  (`jasmin/managers/listeners.py`, `dlr.py`, `throwers.py`, `configs.py`) :
  le constat est exact. Après un refus, Jasmin relaie un rappel de niveau 1
  portant le code ESME et efface sa demande d'accusé ; aucun niveau 2 ne
  suit. Corrigé (branche locale `correctif-point-3`) : un refus final au
  niveau 1 rejette le message (REJETE, non facturé). Un accusé arrivé avant
  que la soumission soit écrite, rangé orphelin, s'applique quand elle
  s'écrit, sous un verrou commun à l'identifiant (`correlation.verrouiller`).
  Les refus que Jasmin resoumet de lui-même (ESME_RSYSERR, ESME_RTHROTTLED,
  ESME_RMSGQFUL, ESME_RINVSCHED, valeur figée dans
  `docker/jasmin/demarrer.sh`) sont ignorés : leur sort reste ouvert.
- **Message freiné par l'opérateur, sans accusé final** (à trancher par
  l'utilisateur, argent) : relevé dans les mêmes sources. Le rappel de
  niveau 1 d'un refus resoumis part même quand Jasmin resoumet, et la demande
  d'accusé est effacée dès ce premier refus : si la resoumission passe, le
  niveau 2 ne revient jamais. Un message freiné une seule fois
  (ESME_RTHROTTLED, le cas courant d'un débit trop haut) finit donc
  SANS_ACCUSE et est facturé, qu'il soit livré ou non. Le débit plafonné par
  liaison (D1) est aujourd'hui la seule parade. Options : laisser ainsi ;
  rejeter le message au premier freinage, sans facturation, quitte à ne pas
  facturer un message livré ; retirer les resoumissions de Jasmin et les
  faire par la plateforme, qui garderait alors la demande d'accusé (chantier
  de la passerelle). Non tranché.
  Tranché le 1er décembre 2026 par l'utilisateur : facturation exacte, la
  plateforme resoumet. Fait sur la branche locale `facturation-exacte` :
  Jasmin ne resoumet plus rien (`submit_error_retrial` vide, lu par
  `ast.literal_eval` dans la 0.11.0) ; un refus temporaire au niveau 1 remet
  le message EN_FILE, sans marqueurs ni identifiant, dans une file différée
  d'une minute ; dix refus au plus, puis REJETE sans frais en règlement à la
  livraison ; un accusé d'une soumission antérieure du même message est rangé
  orphelin ; le compteur d'émis ne compte qu'une soumission. Deux limites :
  une copie différée perdue par le courtier laisserait le message EN_FILE,
  comme pour les paliers de réessai (aucun balayage) ; en règlement à la
  soumission, un message consommé à sa première soumission puis rejeté par
  le SMSC (refus final, ou dix refus temporaires) reste facturé, ce qui est la
  règle du mode, à confirmer par l'utilisateur.
  Tranché le même jour par l'utilisateur : remboursement automatique. Fait sur
  la même branche : un message que le réseau n'a jamais accepté (refus à la
  soumission, refus répétés, rejet ou annulation pendant sa remise en file)
  n'est pas consommé s'il est refusé avant son règlement, et remboursé sinon
  (`journal.message.non_accepte`, `credits.rembourser_message`, RECREDIT unique
  par message). Limites restantes : le coût réel affiché d'une campagne inclut
  encore ses messages remboursés ; un message remis en file dont la nouvelle
  soumission finit au sort inconnu garde sa consommation de la première.
  Ordre de mise en service : Jasmin redémarré avec le nouveau `demarrer.sh`
  avant les workers (sans quoi un message freiné partirait deux fois), et la
  topologie déclarée (`declarer_files`) avant le premier refus temporaire,
  sans quoi la copie différée serait perdue.
- **TRUNCATE sur le registre** (durcissement) : `docker/postgres/init/01-roles.sh`
  et `02-backoffice.sh` donnent TRUNCATE aux rôles applicatif, worker et
  back-office ; le déclencheur de `credits_registre` ne couvre que UPDATE et
  DELETE, ligne par ligne. Aucun chemin applicatif ne s'en sert. Fermeture
  possible : retirer TRUNCATE sur cette table à ces rôles, ou un déclencheur
  `BEFORE TRUNCATE`. Touche aux rôles de la base : non fait.
  Repris le 1er décembre 2026 : TRUNCATE n'est accordé que par les scripts du
  poste de développement (`01-roles.sh`, `02-backoffice.sh`), pour la remise
  à zéro des tests, qui vide la base sous le rôle applicatif ; le retirer, ou
  poser un déclencheur `BEFORE TRUNCATE`, casserait chaque test
  transactionnel. La production pose ses propres droits. Ajouté :
  `verifier_base --production` refuse tout TRUNCATE accordé à un autre rôle
  que le propriétaire et signale le registre et l'audit. À lancer au
  déploiement (`docs/exploitation/avant-deploiement.md`).
- **Rejeu du rebut juste après un essai à blanc** (C6, limite connue) :
  `rejouer_rebut` lit le nombre de messages prêts au rebut. Un essai à blanc
  rend les messages lus par un rejet que le courtier ne confirme pas : un
  `--appliquer` lancé aussitôt après peut lire un compte en retard et rejouer
  moins de messages. Il suffit de le relancer ; le rapport de la commande dit
  combien ont été lus. Constaté par la CI du lot 3, sur le test (C6-bis).
  Correction du 30 novembre : la cause était fausse. Relu cinq secondes, le
  compte restait à 0 : les messages rendus un à un par rejet ne revenaient
  pas de façon fiable. C6-ter lit par un canal dédié, que le courtier vide
  en rendant au rebut tout message non acquitté quand il se ferme ; la
  remarque sur la relance ne vaut plus, sous réserve de la CI.
  Si l'acquittement d'un message republié ne passait pas, la fermeture du
  canal le rendrait au rebut alors qu'il est déjà reparti : il serait rejoué
  deux fois, ce que les consommateurs absorbent par `traiter_une_fois`.
  Cause prouvée le 30 novembre, en local contre RabbitMQ 4.3.6 : les messages
  n'avaient jamais quitté le rebut (`rabbitmqctl` les montrait prêts). Le
  test lisait le compte par `declare_queue(passive=True)` d'un canal robuste,
  qui rend pour une file déjà déclarée un objet gardé en cache et son compte
  d'alors, sans rien demander au courtier. C6-quater : la commande lit jusqu'à
  épuisement, bornée par `--limite`, et le test vérifie par relecture et par
  le compte du canal sous-jacent. Jusqu'à ce que la CI de C6-quater soit
  verte, personne ne lance `rejouer_rebut`, nulle part, même à blanc.
  Piège à retenir : ne jamais lire un compte de file par une déclaration
  passive sur un canal robuste qui a déjà déclaré cette file.
- **Réservation d'un envoi unitaire au sort inconnu** (branche locale
  `correctif-e-credits`, non poussée) : gardée tant qu'un accusé pourrait
  arriver, puis rendue par l'ordonnanceur (`liberer_sorts_inconnus`). La
  requête ne lit que les messages reçus dans les trente jours sous la limite
  de validité (`RATTRAPAGE_SORTS_INCONNUS`) : après un arrêt de l'ordonnanceur
  plus long, la réservation d'un message plus ancien se rend à la main par
  l'exploitation (`credits.services.liberer`).
  Fusionnée sur main le 30 novembre, avec l'accord de l'utilisateur, après
  ses tests à base lancés en local.
- **Connexion refusée comptée au sort inconnu** (risque restant) : toute
  `OSError` à l'appel de Jasmin, même un refus de connexion où rien n'est
  parti, laisse le marqueur de soumission ; le message finit en file au sort
  inconnu, à vérifier à la main. Distinguer le refus de connexion du délai
  dépassé changerait le chemin de soumission et de reprise : non fait.
  Corrigé le 1er décembre 2026 (branche locale `correctif-point-3`) : une
  connexion refusée ou un nom introuvable, où rien n'est parti, lève
  `SoumissionNonPartie` ; le marqueur de soumission est levé et le prochain
  essai soumet normalement. Un délai dépassé garde le chemin du sort inconnu,
  Jasmin ayant pu tout recevoir. Même chose pour une passerelle déjà connue
  comme tombée, qui refuse avant tout appel (`_exiger_disponible`).
  Facturation vérifiée de bout en bout (`tests/test_refus_smsc_facturation.py`) :
  un refus final ne coûte rien à un client réglé à la livraison ; en
  règlement à la soumission, le message a consommé à sa soumission, règle
  inchangée.
- **Redis muet** (piste du 26 novembre) : faite le 1er décembre 2026. Le
  coupe-circuit des quotas devient celui du processus (`apps.core.redis`) :
  après un échec, la corrélation lit la base et les écritures tolérées sont
  omises pendant cinq secondes, au lieu d'attendre deux secondes à chaque
  appel.

## Relecture de sécurité de l'API publique, 8 novembre 2026

Trois défauts certains y ont été relevés et se corrigent chacun par son commit
et son test : le rebond DNS à la livraison d'un webhook, la collision des clés
d'idempotence entre bac à sable et production, la réactivation d'un point au
delà du maximum. Le délai par opération réseau des webhooks devient une
échéance totale. Deux points restent ouverts, décidés par la session
responsable en l'absence de l'utilisateur, à confirmer :

- **Port libre sur l'adresse d'un webhook, risque résiduel.** Un point de
  réception peut viser n'importe quel port d'un hôte public. Depuis que la
  connexion part vers l'adresse vérifiée, le sondage ne peut plus viser que des
  hôtes publics ; restreindre les ports pourrait casser des intégrateurs.
  Option possible : 443 et 80 seulement en production.
  Tranché le 9 novembre (A5), voir `decisions-2026-11-09.md`.
  Appliqué le 30 novembre : en production, seuls le 443 (port d'une adresse
  sans port) et le 8443 sont permis, à l'enregistrement, à la réactivation et
  à chaque livraison. Un point déjà enregistré sur un autre port cesse de
  recevoir : ses livraisons échouent sans connexion et, au cinquième échec, le
  point est désactivé et son propriétaire prévenu. À vérifier avant le
  déploiement : lire les adresses des points actifs en production, pour
  prévenir les clients dont l'adresse vise un autre port.
- **Temps de réponse d'une clé au préfixe inconnu, accepté.** Une clé dont le
  préfixe n'existe pas est refusée plus vite qu'une clé au secret faux, la
  vérification Argon2 n'ayant pas lieu : l'écart révèle si un préfixe existe.
  Accepté sans changement, le préfixe n'étant pas secret (il s'affiche dans
  l'espace du compte).
  Tranché le 9 novembre (A11), voir `decisions-2026-11-09.md`.
- **Résolution DNS hors de l'échéance d'une livraison, risque résiduel.**
  L'échéance de dix secondes couvre la connexion et l'échange, pas la
  résolution du nom : `getaddrinfo` n'a pas de délai en Python, un résolveur
  lent retient encore le worker. Deux options : régler le résolveur du
  conteneur (`timeout` et `attempts` dans `resolv.conf`), ce qui revient à
  l'exploitation ; ou un fil d'exécution à délai autour de la résolution, qui
  laisserait des fils orphelins dans le worker. Pas de correctif, décidé par
  la session responsable en l'absence de l'utilisateur, à confirmer.
  Tranché le 9 novembre (A10), voir `decisions-2026-11-09.md`.

## Relecture des rôles du back-office, 8 novembre 2026

Le mode de règlement d'un client se modifiait par la fiche standard du client,
au support compris, sans motif ni trace : il y passe en lecture seule et ne
change plus que par `comptes.services.changer_mode_reglement`. Le palier et
les deux plafonds du client passent en lecture seule pour tous sauf le
super-administrateur, dont chaque modification va au journal d'audit avec
l'ancienne et la nouvelle valeur. Décidé par la session responsable en
l'absence de l'utilisateur, à confirmer, et reste à trancher :

- **Qui règle le palier et les plafonds.** La finance (palier) et
  l'exploitation (plafonds) n'ont aujourd'hui que la lecture des clients ;
  leur confier ces champs demande des permissions dédiées.
  Tranché le 9 novembre (C1), voir `decisions-2026-11-09.md`.
- **Motif obligatoire et service dédié** pour ces changements, comme pour le
  mode de règlement.
  Tranché le 9 novembre (C1), voir `decisions-2026-11-09.md`.
  Appliqué le 30 novembre : la fiche ne modifie plus le palier ni les
  plafonds, pour personne ; ils changent par deux écrans dédiés.

## Relecture de sécurité des rappels de paiement, 8 novembre 2026

Aucun défaut certain : seule la référence est prise dans le rappel, le statut
et le montant sont relus auprès du fournisseur, le crédit se fait sous le
verrou de la transaction, une fois. Deux points pour l'utilisateur, décidés
par la session responsable en l'absence de l'utilisateur, à confirmer :

- **Unicité de l'écriture ACHAT d'un paiement, défense en profondeur
  recommandée.** L'écriture `ACHAT` de référence `paiement:<id>` n'a pas de
  contrainte d'unicité en base, alors que `CONSOMMATION` en a une
  (`registre_consommation_unique_par_message`). Le crédit unique tient
  aujourd'hui par le verrou de la ligne `paiements_transaction` et son état.
  Une contrainte partielle sur le modèle de celle de `CONSOMMATION` fermerait
  la porte à un second chemin qui oublierait le verrou. Elle touche le
  registre de crédits : non faite.
  Tranché le 9 novembre (B1), voir `decisions-2026-11-09.md`. Zone du registre
  de crédits : préparé en local, poussé avec l'accord de l'utilisateur.
- **Devise du statut, condition du branchement d'un vrai fournisseur.** Le
  statut rendu par l'API d'un fournisseur (`fournisseurs.Statut`) porte un
  montant mais pas de devise : tout est en FCFA avec le fournisseur simulé.
  Un vrai fournisseur devra rendre sa devise, et un statut dans une autre
  devise ne devra rien créditer.
  Tranché le 9 novembre (B2), voir `decisions-2026-11-09.md`.
  Appliqué le 30 novembre : `Statut` porte une `devise`, vide par défaut, et
  seule la chaîne exacte `XOF` crédite. **À lire par celui qui branchera le
  premier fournisseur de paiement réel (lot 9) : son adaptateur doit rendre la
  devise exacte `XOF` dans `Statut`, sinon aucun de ses paiements ne créditera**
  (alerte `paiements.transaction.anomalie`, transaction inchangée).

## Relecture des exports et des imports, 8 novembre 2026

Deux correctifs, chacun avec un test vu échouer sur l'ancien code :

- **Cellules exécutables dans les exports CSV.** Un texte venu d'un tiers (SMS
  entrant, contact importé, raison sociale) qui commençait par `=`, `+`, `-`,
  `@`, une tabulation ou un retour chariot sortait tel quel, et devenait une
  formule chez qui ouvrait l'export dans un tableur. Une telle cellule sort
  désormais précédée d'une apostrophe (`apps/core/tableur.py`), sauf un nombre
  signé : les numéros normalisés (+22670123456) et les montants restent tels
  quels.
- **Archive bureautique sans borne une fois décompressée.** Un `.xlsx` ou un
  `.docx` de quelques kilo-octets pouvait se décompresser en plusieurs
  gigaoctets à la lecture. La somme des tailles déclarées des membres est
  bornée à 1 Go au dépôt ; la bibliothèque standard ne décompresse jamais un
  membre au-delà de sa taille déclarée.

Décidé par la session responsable en l'absence de l'utilisateur, à
confirmer :

- **Borne en nombre de lignes d'un import, et valeur de la borne de 1 Go.**
  Aucun import n'est borné en lignes : seuls les 200 Mo du fichier déposé et,
  désormais, le 1 Go décompressé le limitent. Les deux réglages sont à fixer
  ensemble par l'utilisateur, selon la taille de carnet qu'il veut accepter
  d'un client.
  Tranché le 9 novembre (B6), voir `decisions-2026-11-09.md`.
- **Apostrophe visible sur un numéro saisi comme texte.** Un numéro écrit avec
  des espaces dans un champ libre d'un contact (« +226 70 00 00 00 ») n'est pas
  un nombre signé : il sort précédé d'une apostrophe. Gêne de lecture
  acceptée. Les numéros normalisés, sans espace, ne sont pas touchés.
  Tranché le 9 novembre (A11), voir `decisions-2026-11-09.md`.

## Relecture de l'authentification, 8 novembre 2026

Deux correctifs, chacun avec un test vu échouer sur l'ancien code :

- **Contournement complet du second facteur.** La page d'activation est
  ouverte avant la présentation du code, et rien ne refusait un compte dont le
  second facteur était déjà actif. Avec le seul mot de passe, un intrus
  réglait son propre secret à la place de celui de la victime et recevait une
  session vérifiée. La page renvoie désormais vers la vérification, et le
  service refuse sous verrou.
- **Essais de code sans limite.** Le compteur des cinq codes refusés vivait
  dans la session : une reconnexion avec le bon mot de passe rendait cinq
  essais de plus. Il porte désormais sur l'utilisateur, dans Redis, sur le
  modèle du verrouillage de connexion.

Sain : jetons d'invitation et de vérification signés, à usage unique et à
durée bornée ; verrouillage par courriel sans révéler si un compte existe ;
rotation de la clé de session à la connexion et à la vérification ; code TOTP
comparé en temps constant, rejeu refusé ; codes de secours hachés et
consommés sous verrou.

Deux absences, à trancher par l'utilisateur :

- **Pas de parcours de mot de passe oublié, ni de changement de mot de
  passe.** Un utilisateur qui oublie le sien ne peut que demander une
  nouvelle invitation ; un mot de passe compromis ne se change pas.
  Tranché le 9 novembre (A2), voir `decisions-2026-11-09.md`.
- **Pas de freinage par adresse IP à la connexion.** Le verrouillage porte sur
  le courriel. Une même adresse peut essayer un mot de passe courant sur
  beaucoup de courriels différents (pulvérisation) sans être freinée.
  Tranché le 9 novembre (A3), voir `decisions-2026-11-09.md`.

## Relecture de la configuration de production, 8 novembre 2026

`manage.py check --deploy` lancé sur `prod.py` avec des variables factices,
aucun vrai secret. Un correctif, avec son test vu échouer sur l'ancien code :
sans `SMS_MOTEUR_COURRIEL`, les courriels partaient vers la console, donc au
journal avec les liens d'invitation et leurs jetons, et `PORTAIL_URL`
retombait sur le poste de développement. `prod.py` exige désormais un vrai
moteur d'envoi et une adresse en https, sinon le service refuse de démarrer.

Sain : `DEBUG` est faux dans `base.py` et `prod.py` ne le change pas ;
`ALLOWED_HOSTS` vient de l'environnement, sans valeur par défaut ; HSTS d'un
an avec les sous-domaines ; redirection vers https ; cookies de session et
CSRF en `Secure`, session en `HttpOnly` et `SameSite=Lax` ; `X-Frame-Options`
à `DENY`, `nosniff`, `Referrer-Policy` et `Cross-Origin-Opener-Policy` aux
valeurs par défaut de Django ; administration absente de l'espace des
clients ; point des métriques fermé sans jeton, jeton comparé en temps
constant ; clé de chiffrement absente : refus, jamais de secret en clair.

Points qui dépendent du déploiement réel, à trancher par l'utilisateur :

- **Préchargement HSTS** (seul avertissement restant de `check --deploy`).
  Inscrire le domaine dans la liste des navigateurs engage tous ses
  sous-domaines en https pour longtemps, et se défait mal.
  Tranché le 9 novembre (A9), voir `decisions-2026-11-09.md`.
- **Aucune politique de sécurité du contenu (CSP).** Django 6 la propose
  (`SECURE_CSP`). Il faut d'abord recenser les scripts en ligne des gabarits ;
  la version standard d'Alpine évalue ses expressions et demande soit
  `unsafe-eval`, soit sa version compatible CSP.
  Tranché le 9 novembre (A8), voir `decisions-2026-11-09.md`.
  Appliqué le 30 novembre en mode rapport seulement. Écarts recensés que la
  politique signalera, à lever à la refonte du frontend avant de la rendre
  bloquante :
  1. le gestionnaire `onchange` de `templates/comptes/membres.html` ;
  2. les attributs `style` de `templates/campagnes/_suivi.html` (barre de
     progression) et de `apps/backoffice/templates/admin/backoffice/ticket.html` ;
  3. Alpine en version standard (évaluation des expressions) : passer à sa
     version compatible CSP ;
  4. htmx : évaluation (`allowEval`) et style d'indicateur injecté
     (`includeIndicatorStyles`) à couper dans sa configuration ;
  5. la redirection vers le fournisseur de paiement
     (`apps/paiements/views.py`) : si elle suit l'envoi d'un formulaire, les
     navigateurs lui appliquent `form-action` ; l'origine du fournisseur réel
     (lot 9, pas encore choisi) devra y être ajoutée ;
  6. l'administration de Django (back-office) n'a pas été passée en revue.
  **Point ouvert** : aucune adresse ne collecte les rapports, qui ne
  paraissent que dans la console du navigateur. En créer une ajouterait un
  point d'entrée anonyme en POST : à décider avec la refonte.
- **Redirection vers https et appels internes.** `SECURE_SSL_REDIRECT`
  renvoie en 301 toute requête en http : le relevé des métriques et le relais
  des accusés par Jasmin (`JASMIN_URL_RAPPEL`), s'ils passent en http sur le
  réseau interne, seraient redirigés, et un accusé non suivi serait perdu.
  Selon le mandataire inverse : appels internes en https, ou chemins exemptés
  (`SECURE_REDIRECT_EXEMPT`).
  Tranché le 9 novembre (A7), voir `decisions-2026-11-09.md`.
- **Mandataire inverse.** `SECURE_PROXY_SSL_HEADER` croit l'en-tête
  `X-Forwarded-Proto` : le mandataire doit l'écraser, jamais le laisser venir
  du client. S'il réécrit l'en-tête `Host`, il faudra `CSRF_TRUSTED_ORIGINS`
  avec le nom de domaine réel.

## Relecture du support, 8 novembre 2026

Un correctif, avec son test vu échouer sur l'ancien code : une adresse
d'ouverture de ticket au paramètre `campagne` ou `message` mal formé levait
une erreur 500 ; elle rend désormais une page introuvable.

Sain : pièces jointes reconnues au contenu (PDF, JPEG, PNG seulement, donc ni
SVG ni HTML), 5 Mo au plus, chiffrées au repos, rangées sous un chemin tiré au
hasard, le nom d'origine n'étant jamais un chemin ; aucun lien de
téléchargement côté client, lien signé de quinze minutes pour les seuls agents
qui traitent les tickets ; aucun contenu client rendu sans échappement, au
portail comme au back-office ; courriels de notification en texte seul ;
ticket, réponse et fragment HTMX lus sur le compte, cloisonnement en plus ;
notes internes absentes du fil du client et des courriels ; verrou du ticket
limité à sa ligne (correctif de T-102).

Décidé par la session responsable en l'absence de l'utilisateur, à
confirmer :

- **Pièces jointes servies en ligne aux agents, option recommandée.** Le lien
  signé de `fichiers.lien` ouvre le fichier dans le navigateur. Le risque est
  faible : type contrôlé au contenu, origine du stockage distincte de celle du
  back-office. Recommandé : demander au stockage un téléchargement
  (`response-content-disposition=attachment`) ; non fait aujourd'hui, la
  fonction servant aussi à d'autres écrans dont les appelants restent à
  relire. Vérifier en préproduction que le stockage répond avec
  `X-Content-Type-Options: nosniff`.
  Tranché le 9 novembre (A6), voir `decisions-2026-11-09.md`.
  Appliqué le 30 novembre : `fichiers.lien(..., telechargement=True)` pour les
  pièces jointes des tickets vues par les agents. Les autres appelants (export
  de contacts, pièces du dossier de revue et mandat d'un identifiant) gardent
  leur lien ordinaire. À vérifier en préproduction : l'en-tête
  `Content-Disposition` revient bien du stockage, et `nosniff` avec lui.
- **Taille des envois contrôlée après réception.** La borne de 5 Mo est
  vérifiée une fois tout le fichier reçu par Django. Le mandataire inverse
  doit borner la taille des requêtes.

## Relecture des notifications, 8 novembre 2026

Un correctif, décidé en cours de relecture. Le module
`notifications` prévu (file `courriels.sortants`, prestataire, modèles
versionnés, journal des envois) n'existe pas encore : les courriels partent
en direct par `apps.core.courriels.envoyer`, en texte seul, après la
validation de la transaction. Aucune notification ne part par SMS. Six
appelants relus : invitation et vérification d'adresse, réinitialisation du
second facteur, support, confirmation de paiement, export de contacts,
désactivation d'un point de réception de webhook.

Sain : chaque courriel part vers un membre du compte concerné, jamais vers
une adresse saisie ; aucun ne porte de donnée d'un autre compte. Les workers
passent par le rôle `worker`, qui ignore le cloisonnement par construction ;
chaque requête relue y filtre explicitement par client (contacts exportés,
points de réception, membres prévenus).

**Défaut certain, corrigé (07d787f), décidé par la session responsable en
l'absence de l'utilisateur, à confirmer.** Un membre retiré du compte
(`retirer_membre`, ou clôture du compte) continuait de recevoir des
courriels, faute de relire `is_active` au moment de l'envoi :

- **Support** : le demandeur retiré recevait chaque réponse d'un agent avec
  tout le fil public du ticket, les rappels et la clôture.
- **Export de contacts** : retiré entre sa demande et la production par le
  worker, il recevait quand même le lien vers tout le répertoire exporté.
- **Paiement** : la confirmation partait à l'initiateur retiré.

Le destinataire est désormais relu au moment de l'envoi
(`apps/comptes/selectors.py`). Support et paiement : au membre s'il est
encore actif dans ce compte, sinon aux administrateurs actifs, sur le modèle
de la désactivation d'un point de réception. Export : au seul demandeur
encore actif, sinon à personne ; aucun lien vers le répertoire ne part à qui
ne l'a pas demandé. Un test par appelant, vu échouer sur l'ancien code.

À trancher par l'utilisateur :

- **Lien d'export valable sept jours, envoyé par courriel.** C'est un lien
  signé vers le stockage, sans connexion : quiconque obtient le courriel
  télécharge tout le répertoire de contacts du compte. Deux options, qui
  touchent à l'usage : un lien vers le portail, qui exige la connexion et
  sert le fichier après contrôle des droits, ou une durée courte (24 heures
  par exemple).
  Tranché le 9 novembre (A4), voir `decisions-2026-11-09.md`.

## Lot 7, crédits, tarifs, paiements, facturation

Choix confirmés tels quels le 9 novembre (C5), voir `decisions-2026-11-09.md`,
sauf la numérotation F et AV (T-88) et la recopie vers Jasmin (T-97), et sauf
les points tranchés autrement ci-dessous.

**Ouverture du lot**

- Le taux de TVA se lit en base, pas dans le code. Justification non écrite.
- Un envoi hors campagne prend le palier atteint à sa soumission.
  Justification non écrite.
- Sens des types d'écriture : ACHAT est un crédit payé et seulement cela, y
  compris un paiement manuel ; RECREDIT est un crédit offert ; AJUSTEMENT
  corrige une erreur et n'offre jamais rien. Justification : la règle de
  remboursement à la clôture exige de tenir ces sommes distinctes.

**T-78, réservation et règlement**

- Le règlement se fait par balayage de l'ordonnanceur, pas à l'accusé.
  Justification : `journal` et `credits` sont de la même couche et ne
  s'importent pas, et un verrou du compte à chaque accusé ralentirait leur
  traitement ; le montant est déjà réservé, le client n'y perd rien.
- La consommation d'une campagne s'écrit en une fois, à sa conclusion. Le suivi
  en direct annonce le coût émis, pas le coût facturé. Justification non
  écrite au-delà de ce constat.
- Aucun écran ne change le mode de règlement d'un client ; le service existe.
  Justification : l'écran viendra avec la refonte de l'interface.

**T-79, concurrence sur le solde**

- Une réservation attend le verrou du solde dix secondes au plus.
  Justification : assez long pour une confirmation voisine qui insère des
  milliers de destinataires.

**T-80, rapprochement quotidien**

Tranché le 9 novembre (C3 et C4), voir `decisions-2026-11-09.md`. Heure fixe,
alerte par courriel aux agents d'exploitation.

- Le rapprochement tourne toutes les vingt-quatre heures depuis le démarrage de
  l'ordonnanceur, pas à heure fixe ; un redémarrage le relance et peut répéter
  une alerte. Justification non écrite.
  Appliqué le 30 novembre (C3) : 02 h 00, heure de Ouagadougou, sans
  répétition après un redémarrage.
- L'alerte est une ligne d'erreur et un événement ; son destinataire relève du
  module des notifications. Justification : ce module n'est pas encore écrit.
  Appliqué le 30 novembre (C4) : courriel aux agents d'exploitation actifs.

**T-81, grilles datées**

- Un brouillon peut recouvrir une version publiée. Justification : sinon aucune
  version future ne se prépare tant que la version en vigueur n'a pas de fin.
- Le palier atteint s'applique à tout le segment, pas par tranches.
  Justification non écrite.
- La diffusion lit encore la grille message par message ; T-82 fige le prix à
  la confirmation. Justification : décision de T-82.

**T-82, calcul du coût**

- Le volume du mois compte les SMS soumis, un message long pour un, sans les
  envois hors campagne. Justification : `journal_compteur` ne les portait pas.
- Le mois civil suit l'heure de Ouagadougou. Justification non écrite.
- Une campagne confirmée avant le changement, sans tarif figé, prend le prix du
  moment à la diffusion. Justification non écrite.

**T-83, grilles négociées et promotions**

Tranché le 9 novembre (C2), voir `decisions-2026-11-09.md`, et consigné
seulement : le prix public deviendrait un plafond, ce qui change ce que paient
les clients et attend la confirmation de l'utilisateur.

- La grille publique n'entre pas dans la comparaison : un prix négocié plus
  haut que le public reste le prix du client. Justification non écrite.
  Remplacé le 30 novembre (C2, confirmée par l'utilisateur) : la grille
  publique est un plafond.
- À prix égal, la négociée l'emporte sur la promotion. Justification non
  écrite.
- Une grille négociée ou une promotion peut ne tarifer que certains réseaux ;
  les autres suivent la publique. Justification non écrite.
- Le palier se lit dans chaque grille avec le même volume du mois.
  Justification non écrite.

**T-84, rappels de paiement**

- L'adresse source est celle de la connexion ; `X-Forwarded-For` n'est cru que
  venant d'un frontal déclaré dans `PROXIES_DE_CONFIANCE`, et seule sa dernière
  adresse compte. Justification non écrite.
- Soixante rappels par minute et par adresse source. Justification non écrite.
- Un fournisseur inconnu reçoit le même 403 que les autres refus, pas un 404.
  Justification non écrite.

**T-85, vérification et crédit**

- Un paiement ECHOUE ne se reprend pas, même confirmé ensuite par le
  fournisseur : il alerte, pour instruction par un agent. Justification non
  écrite.
- Le fournisseur simulé lit son statut dans Redis. Justification : il imite un
  système extérieur.

**T-86, rechargement**

- Recharger est réservé à l'administrateur du compte ; suivre un paiement est
  ouvert à tout membre. Justification non écrite.
- Quinze minutes avant de déclarer un paiement sans confirmation ; relance de
  chaque paiement en attente toutes les minutes, deux cents au plus par tour ;
  reprise des paiements expirés pendant un jour, tous les quarts d'heure.
  Justification non écrite.
- Aucun minimum ni maximum, seul le pas de 50 FCFA HT. Justification :
  l'utilisateur n'a pas fixé de bornes.

**T-87, paiements manuels**

- L'agent saisit les crédits HT, le TTC s'en déduit ; un virement qui ne tombe
  pas sur le pas se saisit au multiple inférieur. Justification non écrite.
- Les bornes du rechargement en ligne ne s'appliquent pas, le pas d'achat si.
  Justification non écrite.
- La référence est obligatoire. Justification : elle empêche de saisir deux
  fois le même paiement.

**T-88, facturation**

La numérotation F et AV reste réservée à l'utilisateur, exception de C5 le 9
novembre, voir `decisions-2026-11-09.md`.

- La facture tient lieu de reçu, émise acquittée avec la date, le moyen et la
  référence du paiement. Justification non écrite.
- Deux séries, F et AV, sur six chiffres, remises à un chaque année.
  Justification non écrite ; voir les points ouverts.
- La date de facture est celle de l'émission, la date du paiement à part.
  Justification non écrite.
- La TVA d'un avoir partiel est arrondie au franc inférieur, le dernier avoir
  prend le reste exact. Justification : un remboursement au franc près reste
  possible.

**T-89, export et clôture**

- Le remboursement exige que les factures des achats soient émises.
  Justification non écrite ; le remboursement s'émet en avoirs sur ces
  factures.
- La liste noire du compte est gardée après l'effacement. Justification : elle
  prouve qu'un abonné s'est opposé aux envois.
- Les messages du journal ne sont pas effacés à la clôture. Justification : ils
  suivent la rétention du journal, encore à trancher.
- Le remboursement attend que les réservations des campagnes annulées soient
  libérées. Justification non écrite.

## Lot 8, tableaux de bord, back-office, anti-fraude, support

Choix confirmés tels quels le 9 novembre (C5), voir `decisions-2026-11-09.md`,
sauf la numérotation F et AV (T-88) et la recopie vers Jasmin (T-97), et sauf
les points tranchés autrement ci-dessous.

**Rôles d'agent**

- La suspension revient au support ; la finance et l'exploitation voient les
  fiches clients en lecture ; la clôture revient au support, le remboursement à
  la finance ; le super-administrateur ne se donne pas par l'écran des rôles.
  Justification non écrite.

**T-91, compteurs pré-agrégés**

- Un écart se signale mais ne se corrige que sur demande (`--corriger`).
  Justification : une anomalie ne disparaît pas sans avoir été vue.

**T-92, tableau de bord client**

- Taux de livraison sur les messages dont le sort est connu. Justification :
  une campagne en cours ne doit pas paraître mauvaise.
- Latence de la soumission à l'accusé de livraison, sur les livrés.
  Justification non écrite.
- Désinscriptions : les STOP reçus par SMS seulement. Justification non
  écrite.
- Les envois hors campagne entrent au tableau de bord mais pas au palier des
  grilles. Justification : les y compter changerait le prix.
- Rafraîchissement toutes les dix secondes. Justification : ce que prévoit
  l'architecture pour un tableau de bord ordinaire.

**T-93, recherche dans le journal**

- Bascule en export au-delà de 31 jours de plage. Justification : compter les
  résultats demanderait de lire le journal.
- Navigation vers le passé, avec retour au début, sans page précédente.
  Justification non écrite.
- Les tests de plan désactivent le balayage séquentiel. Justification : voir le
  plan d'une table de production.

**T-94, fiche message**

- L'adresse de la fiche porte la date de réception. Justification non écrite.
- Le diagnostic ne dit rien de la facturation d'un non livré. Justification :
  elle dépend du mode de règlement du compte.

**T-95, gestion des clients**

- Les membres d'un compte suspendu peuvent encore se connecter, consulter et
  exporter ; seuls les envois s'arrêtent. Justification non écrite.
- Une campagne programmée dont l'heure passe pendant la suspension part à la
  réactivation, en retard. Justification non écrite.
- Les messages déjà soumis finissent leur chemin et se facturent.
  Justification non écrite.

**T-96, supervision des liaisons**

- Supervision muette à une minute ; tendance des files sur cinq minutes.
  Justification non écrite.

**T-97, connecteurs**

- Les identifiants saisis sont rangés en base, Jasmin reste configuré par
  `scripts/configurer_jasmin.py`. Justification : la recopie est à décider
  (voir les points ouverts).
- `seuil_bascule` à 85 % par défaut. Justification : le même que le seuil de
  santé.
- Un opérateur qui a des routes n'utilise qu'elles, sans secours implicite.
  Justification non écrite.

**T-98, grilles au back-office**

- La commande `publier_grille` garde la publication sans date pour le premier
  chargement d'une grille ; l'écran exige toujours la date. Justification non
  écrite.

**T-99, dictionnaire anti-spam**

- Le dictionnaire revient à l'exploitation. Justification : avec
  l'anti-fraude.
- Une expression peut se trouver à cheval sur deux mots. Justification : prix
  du refus des contournements par espaces.
- Les envois unitaires et l'API ne passent pas au dictionnaire. Justification :
  il porte sur la composition des campagnes.

**T-100, trafic artificiel**

- Seuils initiaux : contigus 1 000 et 10 000 ; codes 20 et 100 sur 60 minutes ;
  livraison sous 50 % et sous 20 %, sur 60 minutes et 50 accusés au moins.
  Justification non écrite.
- Une plage est un bloc de dix mille numéros ; un code, quatre à huit chiffres
  d'affilée hors campagne. Justification non écrite.
- L'exploitation est prévenue par l'écran et l'événement, le courriel reste à
  brancher. Justification : module des notifications.
- Les messages en file vers une plage bloquée sont refusés sans frais.
  Justification non écrite.

**T-101, plafonnement et suspension automatique**

- Les campagnes ne comptent pas dans le plafond. Justification : confirmées
  chiffres lus et bornées par la réservation de leur coût.
- Les essais refusés comptent. Justification : un client qui insiste atteint
  le seuil critique.
- Alerte au premier refus, critique à 200 % du plafond, réglables.
  Justification non écrite.
- C'est le compte qui est suspendu, pas une clé. Justification : les clés
  sont arrivées au lot 9.
- La suspension attend le passage suivant de l'ordonnanceur, quinze secondes
  au plus ; les envois au-delà du plafond sont refusés entre-temps.
  Justification non écrite.

**T-102, billetterie**

- Samedi ouvré jusqu'à midi ; jours fériés de la table de la fenêtre légale.
- « Un jour » vaut une journée ouvrée de dix heures ; « immédiat » vaut quinze
  minutes.
- Le compteur mesure la première réponse et continue ensuite tant que le
  ticket est entre nos mains.
- Tout membre du compte voit et ouvre les tickets du compte.
- L'exploitation lit et traite (niveau 2), le support ressaisit aussi, la
  finance n'y a pas accès.
- Un agent ne clôt pas un ticket en attente d'information ; il peut clore un
  ticket résolu.
- Pièces jointes : PDF, JPEG, PNG, 5 Mo, chiffrées, comme les pièces du
  dossier.
- Réclamation d'un destinataire et demande du régulateur s'enregistrent comme
  des tickets ; leur circuit propre reste à écrire.

Justification non écrite pour ces points, sauf les pièces jointes (même
famille que les pièces du dossier).

**T-103, page d'état**

- Périmé au-delà de trois minutes sans publication ; un opérateur sans liaison
  active s'affiche dégradé ; l'application web et l'API ne passent pas en
  dégradé automatiquement. Justification : si la plateforme tombe, c'est l'âge
  de l'état qui le dit.
- Seule l'exploitation déclare et publie, le support lit. Justification : point
  ouvert du document de support.

**T-104, point de contrôle**

- Le temps de réponse se mesure sur la base d'essai de la CI, pas sur un
  volume de production. Justification non écrite.

## Lot 9, API publique

Choix confirmés tels quels le 9 novembre (C5), voir `decisions-2026-11-09.md`,
sauf la numérotation F et AV (T-88) et la recopie vers Jasmin (T-97), et sauf
les points tranchés autrement ci-dessous.

**T-105, politique de version**

- Douze mois entre l'annonce et le retrait ; relances à 90, 30 et 7 jours ; ni
  version datée ni en-tête de version en requête. Justification : le plan
  laisse la durée à trancher.

**T-106, clés**

- Argon2id à coût réduit (deux passes, 1 Mio). Justification : secret
  aléatoire de 256 bits.
- Dernière utilisation réécrite une fois par minute au plus ; seuls les
  administrateurs gèrent les clés ; une clé n'expire pas, elle se révoque.
  Justification non écrite.

**T-107, quotas** (le mode permissif est en tête)

- Limites communes à toutes les clés, sans réglage par clé ni par palier ;
  en-têtes nommés en clair plutôt que les champs du brouillon IETF
  `RateLimit`. Justification non écrite.

**T-108, route d'envoi**

- En-tête d'idempotence facultatif ; lot accepté en partie rendu en 202 ; dix
  segments au plus par message ; expéditeur par défaut le numéro court ;
  expéditeur non approuvé sur le réseau refusé sans repli. Justification non
  écrite.
- La liste noire n'est pas vérifiée à l'acceptation. Justification : le
  moteur la vérifie au départ, le message passe en rejet et son crédit est
  rendu.

**T-109, consultation**

- Le texte du message n'est pas rendu par l'API ; plage par défaut d'une
  semaine. Justification : la plage est reprise de l'écran.

**T-110, documentation**

- Pas d'interface interactive de type Swagger. Justification : page rendue au
  serveur, sans script tiers.
- Exemples du schéma sous l'extension `x-exemples`. Justification non écrite.

**T-111, webhooks**

- En-tête `Signature` sur le modèle courant ; dix secondes par tentative ; dix
  points actifs au plus par compte ; une livraison abandonnée ne se relance pas
  à la main ; journal des cent dernières livraisons sans pagination ;
  réarmement de l'alerte de solde à 120 % du seuil ; texte d'un SMS entrant
  transmis dans l'événement ; file `courriels.sortants` sans producteur.
  Justification non écrite, sauf les courriels (ils partent par
  `apps.core.courriels`).

**T-113, bac à sable**

- Solde et expéditeurs lus avec une clé d'essai : ceux du compte ; délais
  simulés d'une, quatre et vingt secondes ; motifs `UNDELIV` et `EXPIRED` ;
  trente jours de conservation. Justification non écrite.

**T-114, point de contrôle**

- La clé et le point de réception se préparent dans l'espace du compte, hors
  script. Justification : aucune route d'API ne crée de clé.
- Le script vise le bac à sable par défaut. Justification non écrite.

## Environnement de développement, 1er décembre 2026

- **Droits du rôle applicatif sur `core_evenement_sortant`** (durcissement
  possible, à vérifier) : le rôle applicatif y garde SELECT, UPDATE, DELETE et
  TRUNCATE, accordés par défaut à la création des tables
  (`docker/postgres/init/01-roles.sh`) ; seule la politique d'insertion de
  core 0005 lui en cache les lignes. `core_courriel` n'a plus que INSERT
  (core 0048) et `core_evenement_traite` plus rien (core 0045), contrôlés par
  `verifier_base`. Avant de retirer les mêmes droits ici, vérifier que le
  service web ne fait qu'insérer : `apps.core.evenements.publier` insère par
  `bulk_create`, avec `ignore_conflicts` pour la variante idempotente (ON
  CONFLICT DO NOTHING, qui ne demande que INSERT) ; la lecture et le marquage
  (`apps.core.bus`) tournent dans l'ordonnanceur, sous le rôle worker. Non
  ouvert, décision de la session responsable du 1er décembre.

## T-110, premier envoi en bac à sable, 1er décembre 2026

- **Environnement proposé par défaut à la création d'une clé** (choix fait, à
  confirmer par l'utilisateur) : l'écran Clés d'API propose le bac à sable en
  premier et la vue retombe sur lui si le champ manque ; une clé de production
  se choisit, elle ne s'obtient plus par défaut. Auparavant, la liste proposait
  Production en premier. Accord de la session responsable ; fixé par
  `apps/api/tests/test_parcours.py`.
- **Critère humain de T-110** (à faire par l'utilisateur) : un premier envoi en
  bac à sable réussi, sans question, par une personne qui ne connaît pas le
  projet. Le test de bout en bout ne le remplace pas ; une relecture ligne par
  ligne de la page par la session MoMoServer est proposée.
- **Adresse de contact des intégrateurs** (à fournir par l'utilisateur) :
  l'étape 0 du guide dit que le compte est ouvert par EL-IMMEKA, sans
  inscription en ligne, mais ne donne aucune adresse à qui écrire pour
  l'obtenir. Aucune n'est inventée ; à ajouter au guide quand elle sera
  fournie.
- **Grille publique avant d'ouvrir l'API** : sans grille publique en vigueur,
  le premier envoi du guide est refusé (TARIF_ABSENT), bac à sable compris.
  Inscrit à `docs/exploitation/avant-deploiement.md`. Le test du parcours
  publie sa grille par les services, avec un prix de test, et neutralise le
  prix provisoire du poste de développement.
- **Pas de table des préfixes sur le poste de développement** : aucun préfixe
  n'est dans le dépôt ; tant que l'exploitation n'a pas fourni le fichier de
  l'ARCEP (`charger_prefixes`), l'environnement local ne sait attribuer aucun
  numéro à un réseau et refuse tout envoi (RESEAU_INCONNU). Le test du
  parcours charge une ligne de test (70, ORANGE), signalée comme telle.
- **Numéros de test du palier Découverte, sans écran** (à décider par
  l'utilisateur) : un compte neuf est au palier Découverte, qui n'envoie
  qu'à ses numéros de test vérifiés (`apps/comptes/services.py`,
  `envoi_autorise`). Mais `declarer_numero_test` et `verifier_numero_test`
  ne sont appelés que par les tests : aucun écran ni aucune route ne permet
  d'en déclarer un. Un compte Découverte n'envoie donc rien de réel, et le
  bandeau de l'accueil parle de numéros de test qu'on ne peut pas déclarer.
  Le guide de l'API dit la vérité d'aujourd'hui (étape 7) : aucun envoi réel
  tant que le dossier d'ouverture n'est pas approuvé. Rien n'est construit.
- **Plafonds par palier provisoires** : `PLAFONDS_PAR_PALIER` porte des
  valeurs de remplissage, « à trancher ». Le guide n'en publie aucune.
- **Livraisons d'essai et désactivation d'un point** (choix fait, à
  confirmer par l'utilisateur) : une livraison de webhook d'essai
  (environnement TEST) ne compte plus dans les échecs consécutifs d'un
  point, ni en échec ni en réussite. Un développeur dont le tunnel n'est
  pas lancé ne voit plus son point désactivé en quelques envois d'essai.
  Les livraisons réelles suivent la règle d'avant : au cinquième échec de
  suite, le point est désactivé. `apps/api/webhooks.py`, `livrer`.

## Numéros de test du bac à sable, 1er décembre 2026

Décision de l'utilisateur : un écran minimal où un compte déclare ses numéros
de test, chacun confirmé par un code envoyé par SMS gratuit. Les points
suivants sont des choix faits pour le construire, à confirmer.

- **Bornes du code gratuit** (choix fait, à confirmer) : dix numéros par compte
  (borne existante de T-40), un code par minute et par numéro, vingt codes par
  compte et par jour, cinq essais faux par code avant qu'il tombe.
- **Écran réservé aux administrateurs du compte** (choix fait, à confirmer) :
  même permission que les clés d'API, un code étant un SMS offert.
- **Le code n'est jamais montré au client** (choix fait) : absent de la
  recherche, de l'export, de la fiche et de l'API, sinon le client lirait le
  code d'un numéro qu'il ne détient pas. Il est exempté du bac à sable, lui
  seul, et reste soumis à la liste noire.
- **Expéditeur du code** : le numéro court de la plateforme
  (`SMS_NUMERO_COURT`).
- **Poste de développement** : sans table des préfixes, le code est refusé
  avec « Réseau du numéro inconnu » ; il faut charger une table de test pour
  le voir partir.
- **Correction de la ligne « Numéros de test du palier Découverte, sans
  écran »** (section T-110 ci-dessus) : l'écran existe désormais
  (`/compte/numeros-test`). Un compte Découverte envoie vers ses numéros de
  test vérifiés ; l'étape 7 du guide et sa ligne de dépannage le disent.

## Jeu de démonstration du poste de développement, 1er décembre 2026

Décision de l'utilisateur : un jeu de démonstration fictif pour que le poste
de développement envoie quelque chose (`manage.py semer_developpement`).

- **Le jeu est fictif et réservé au poste** : les préfixes 901 (ORANGE), 902
  (MOOV) et 903 (TELECEL) sont inventés et ne correspondent pas au plan de
  numérotation ; ils vivent dans la commande, sous un commentaire « FICTIF ».
  Les liaisons sont simulées, rien ne sort du poste. La commande refuse de
  tourner hors de `config.settings.dev` et n'écrase pas une table des
  préfixes qui n'est pas son jeu sans `--remplacer`. La règle « aucun vrai
  préfixe dans le dépôt » reste vraie.
- **Valeurs choisies** (choix faits, à confirmer) : compte « Compte de
  démonstration (fictif) » au palier Vérifié, administrateur
  `admin@demonstration.test` (domaine réservé aux essais), crédité de
  100 000 FCFA une fois (référence DEMO-DEVELOPPEMENT) ; liaisons à 50
  messages par seconde, accusé simulé après deux secondes, aucun échec
  simulé. Le prix est le prix provisoire du poste
  (`SMS_PRIX_SEGMENT_PROVISOIRE`, 20 FCFA par défaut dans `dev.py`), tant
  qu'aucune grille publique n'est en vigueur.
- **Correction de la ligne « Poste de développement »** (section des numéros
  de test ci-dessus) : la table de test à charger est celle de
  `semer_developpement`.

## Accusés des liaisons simulées, 1er décembre 2026

- **Accusés perdus à l'arrêt du worker d'envoi** (limite acceptée, à
  confirmer) : une liaison simulée garde ses accusés dans la mémoire du
  processus. À l'arrêt, un dernier relevé part ; les accusés pas encore dus
  sont perdus, leur nombre est journalisé, et leurs messages restent SOUMIS
  jusqu'au constat sans accusé. Sans effet en production, qui ne sert aucune
  liaison simulée. `workers/envoi.py`, docstring du module.

## Liaison controle-lot2-orange du poste de développement, 1er décembre 2026

- **Désactivée, pas supprimée** (état constaté, suite à confirmer) : la
  suppression demandée par l'utilisateur a été refusée par la base, des
  messages, corrélations, entrants et un incident du point de contrôle du
  lot 2 y étant rattachés (clés PROTECT). Le connecteur a été désactivé par
  `telecom.enregistrer_connecteur`, audité ; l'ordonnanceur ne l'interroge
  plus. Le supprimer demande de décider d'abord du sort de ces lignes.

## Annonces du bandeau du site public, 2 décembre 2026

Décidé par l'utilisateur : table réservée au back-office, lue par le site au
travers d'un fichier publié ; publication par le super-administrateur et les
rôles Support et Exploitation ; défilement continu de toutes les annonces en
cours ; un lien par annonce. Restent à confirmer :

- **Dépôt du fichier** (choix fait, à confirmer) : `annonces.json` est déposé
  dans le même dépôt public que la page d'état (`settings.PAGE_ETAT`), dont
  l'hébergement n'est pas encore choisi. Le site public devra le lire depuis
  ce dépôt.
- **Lecture par la future page d'accueil** (à décider au portage) : la vue
  `accueil` vit dans `comptes`, en première couche, et ne peut pas lire
  `support`. La page d'accueil portée lira le fichier publié (navigateur ou
  serveur), sans importer `support` ; sinon elle devra vivre en cinquième
  couche ou au-dessus (`tests/test_couches.py`).
- **Délai de parution** (choix fait, à confirmer) : une annonce créée, modifiée
  ou retirée paraît sur le site sous une minute, au rythme de la page d'état.
- **Nombre d'annonces simultanées** (non borné, à confirmer) : rien ne limite
  aujourd'hui le nombre d'annonces en cours ; un bandeau trop long défile
  lentement.
- **Composant du bandeau** : la démonstration (copie fidèle de la page modèle,
  hors dépôt) fait défiler la liste avec arrêt au survol et au focus, bouton
  pause au clavier et au toucher, et affichage fixe en mouvement réduit ; il
  reste à le porter dans les gabarits du site public.

