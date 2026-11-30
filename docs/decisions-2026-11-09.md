# Décisions du 9 novembre 2026

Le 9 novembre 2026 à 08 h 28, l'utilisateur a confié pour la journée à la
session « Niveau d'avancement du projet » la conduite de la session de
développement et les décisions du registre `docs/a-confirmer.md` qui lui
revenaient. Chaque décision ci-dessous est **décidée par la session
responsable, par délégation de l'utilisateur du 9 novembre 2026**, et renvoie
au point du registre qu'elle tranche.

Restent réservés à l'utilisateur, même par délégation : la production, le
déploiement, les secrets, l'argent, les comptes externes (hébergeur de la page
d'état, prestataire de courriel), le contenu légal des factures (mentions, DGI,
numérotation), le passage à 40 000 destinataires et le test humain de T-110.
En conséquence :

- ce qui touche à l'argent (prix facturés, registre de crédits) et les
  correctifs dans les zones délicates (registre de crédits, cloisonnement par
  ligne, corrélation des accusés) sont préparés, testés et commités en local,
  puis poussés seulement avec l'accord de l'utilisateur ;
- la décision C2, qui change ce que paient les clients, est consignée
  seulement ;
- la purge du journal (B5) est construite mais inactive tant que
  l'utilisateur n'a pas réglé sa durée.

La session de développement a signalé un changement de compte : depuis le
9 novembre, elle est rattachée à un autre compte que la veille. L'utilisateur
dira si la délégation vient bien de lui ; d'ici là, seul le travail réversible
avance.

À 08 h 38, dans le terminal de la session responsable, l'utilisateur a
confirmé le changement de compte et la délégation, et coché son accord pour
B1, C2 et la poussée des correctifs des zones délicates après relecture par la
session responsable. Cet accord est parvenu à la session de développement par
relais : pour ce qui touche à l'argent et aux zones délicates, elle attend que
l'utilisateur le lui confirme dans son propre terminal, et garde ces commits
en local d'ici là. C2 entre dans l'ordre de travail, juste après C1.

## Suivi

Les deux listes se remplissent au fil de la journée, un commit par ligne.

### Appliqué

- **A2**, mot de passe oublié et changement de mot de passe : commit
  « Comptes : mot de passe oublié et changement de mot de passe ».
- **A3**, freinage par adresse IP à la connexion : commit « Comptes :
  freinage par adresse IP à la connexion ». L'adresse source est désormais lue
  par `apps.core.reseau.adresse_source`, partagée avec les rappels de paiement.
- **A1**, panne de Redis : commit « Quotas : repli en mémoire quand Redis
  tombe ». Seaux par clé et plafond du compte comptés dans la mémoire du
  processus (`apps.core.repli`), aux mêmes limites, en-têtes compris ; après
  un échec, Redis est laissé de côté cinq secondes. Le client Redis reçoit un
  délai de deux secondes (`REDIS_DELAI_S`), sans quoi un Redis muet
  bloquerait chaque requête. Le « laisser passer » de la soumission par l'API
  (campagnes) disparaît. Connexion et second facteur restent fermés.
- **A4**, lien d'export des contacts : commit « Contacts : lien d'export par
  le portail ». Le courriel porte `/contacts/exports/<id>`, qui exige la
  connexion, ne sert qu'au demandeur (404 pour tout autre), sept jours durant
  (410 au-delà), et renvoie vers un lien signé de cinq minutes. Chaque
  téléchargement est tracé au journal d'audit.

### Préparé, en attente de l'accord de l'utilisateur

Chaque ligne nomme le commit local, non poussé. L'accord de l'utilisateur
suffit pour le pousser tel quel.

Aucun commit en attente à l'ouverture de la journée.

### Consigné seulement

- **C2**, prix public plafond : rien n'est écrit dans le code tant que
  l'utilisateur ne l'a pas confirmé. Confirmée et appliquée le 30 novembre.

## A. Sécurité

- **A1. Panne de Redis.** La connexion et le second facteur restent fermés.
  Pour les quotas de l'API et le plafond du compte, au lieu de tout laisser
  passer, repli sur des compteurs en mémoire par processus, aux mêmes limites :
  approximatifs, jamais illimités. L'événement `api.quota.permissif` devient
  `api.quota.repli`. Registre : en tête, T-107 et les deux comportements côte
  à côte.
- **A2. Mot de passe oublié et changement de mot de passe**, à construire.
  Oubli : lien signé à usage unique valable une heure, réponse identique que
  le courriel soit connu ou non, second facteur toujours exigé ensuite.
  Changement : avec l'ancien mot de passe ; les autres sessions sont
  invalidées, la session courante garde son empreinte ; courriel
  d'avertissement. Registre : relecture de l'authentification.
- **A3. Freinage par adresse IP à la connexion.** Vingt échecs en quinze
  minutes depuis une adresse la bloquent quinze minutes. L'adresse source se
  lit comme pour T-84 (`PROXIES_DE_CONFIANCE`). Registre : relecture de
  l'authentification.
- **A4. Lien d'export des contacts.** Le courriel porte un lien du portail qui
  exige la connexion et contrôle les droits, puis renvoie vers un lien signé de
  cinq minutes. Le lien de sept jours disparaît. Registre : relecture des
  notifications.
- **A5. Webhooks en production** : https obligatoire, ports 443 et 8443
  seulement. Rien ne change en développement ni en test. Registre : relecture
  de l'API publique, port libre.
  Appliqué le 30 novembre : https était déjà seul permis en production
  (`WEBHOOKS_ADRESSES_PRIVEES` faux). Le réglage `WEBHOOKS_PORTS_AUTORISES`
  est vide par défaut (développement et test inchangés) et vaut (443, 8443)
  dans `prod.py`. Contrôle dans `apps/api/webhooks.py` : `verifier_adresse`
  (enregistrement et réactivation) et `_poster` (chaque livraison, avant toute
  résolution de nom). Port absent : 443. Port illisible (texte, hors de 0 à
  65535, signe, chiffres hors ASCII) : refusé ; le port 0 n'est pas pris pour
  l'absence de port. Un point plus ancien sur un autre port échoue sans
  connexion et finit désactivé après cinq échecs. Documentation publique de
  l'API mise à jour.
- **A6. Pièces jointes servies aux agents en téléchargement**
  (`response-content-disposition=attachment`), après relecture de tous les
  appelants de `fichiers.lien`. Registre : relecture du support.
  Appliqué le 30 novembre, après relecture des appelants. Il n'y en a que
  quatre, tous du code applicatif, sans alias ni appel par un autre nom :
  l'export de contacts (`contacts/recherche.py`, CSV, lien de cinq minutes),
  les pièces d'un dossier de revue et le mandat d'un identifiant
  (`backoffice/admin.py`, PDF et images déposés par le client, vus par les
  agents), et les pièces jointes d'un ticket (même fichier, même famille de
  fichiers que les pièces du dossier : le choix se fait donc à l'appel, pas
  par la famille). Seul ce dernier passe en téléchargement ; les trois autres
  gardent leur comportement. Le nom proposé à l'agent est nettoyé (caractères de
  contrôle et de format, séparateurs, barres) et porte toujours l'extension du
  type reconnu au contenu, pour qu'un `x.html` qui est un PDF ne s'enregistre
  pas en page web. Étendre le téléchargement aux pièces du dossier de revue
  et au mandat est possible en une ligne par appel, mais change l'usage des
  agents de conformité (aperçu dans le navigateur) : à décider.
- **A7. Appels internes en http** : `SECURE_REDIRECT_EXEMPT` pour le seul
  chemin du rappel de Jasmin et celui des métriques, à condition que ces deux
  routes soient authentifiées (jeton, liste d'adresses). Si le rappel de
  Jasmin ne l'est pas, rien n'est exempté avant d'en reparler. Registre :
  relecture de la configuration de production.
  Appliqué le 30 novembre : les deux routes sont authentifiées (jeton par
  connecteur, 403 sans lui ; jeton Bearer pour les métriques, 401 sans lui).
  Deux motifs ancrés dans `config/settings/prod.py`, car Django les cherche
  avec `search` dans le chemin sans son premier slash : un motif non ancré
  exempterait tout chemin qui le contient. Tests dans
  `tests/test_reglages_production.py`, avec le vrai `SecurityMiddleware` sous
  les réglages de production : les deux chemins passent en http, treize autres
  (dont des chemins voisins) restent redirigés. À contrôler en production : le
  mandataire inverse doit écraser `X-Forwarded-Proto`.
- **A8. Politique de sécurité du contenu** en mode `Report-Only` en
  production dès maintenant ; elle devient bloquante à la refonte du
  frontend. Registre : relecture de la configuration de production.
  Appliqué le 30 novembre : le middleware de Django
  (`django.middleware.csp.ContentSecurityPolicyMiddleware`) suit
  `SecurityMiddleware` dans la liste commune ; seul `prod.py` règle
  `SECURE_CSP_REPORT_ONLY`, donc rien ne change en développement ni en test.
  La politique est la politique visée, stricte : tout vient du site
  (`'self'`), `data:` admis pour les images, `object-src` et `frame-ancestors`
  à `'none'`, `form-action` et `base-uri` à `'self'`, sans nonce (aucun script
  en ligne). Aucune adresse de collecte des rapports : ils ne paraissent que
  dans la console du navigateur. Tests dans
  `tests/test_reglages_production.py` : en-tête de rapport posé en production,
  aucune politique bloquante, aucune politique hors production. Les écarts à
  lever avant de la rendre bloquante sont au registre.
- **A9. Pas de préchargement HSTS au lancement.** Registre : relecture de la
  configuration de production.
- **A10. Résolveur DNS des workers** : `timeout:2` et `attempts:2` dans
  Docker Compose. Registre : relecture de l'API publique, résolution DNS.
  Appliqué le 30 novembre, dans le `Dockerfile` plutôt que dans Docker
  Compose : le `docker-compose.yml` du dépôt ne lance que les services d'appui
  du poste de développement, aucun worker, et le fichier de production n'existe
  pas encore. `ENV RES_OPTIONS="timeout:2 attempts:2"` : la glibc de l'image le
  lit au lancement de chaque processus et l'ajoute aux options de
  `resolv.conf`, que le moteur de conteneurs réécrit. Le réglage suit l'image,
  donc vaut pour le web et pour tous les workers, quel que soit l'orchestrateur.
  Test : `tests/test_image.py`. Les valeurs par défaut de la glibc sont cinq
  secondes et deux essais. Le poste de développement (workers lancés sur
  l'hôte) n'est pas concerné.
- **A11. Acceptés** : le temps de réponse d'une clé au préfixe inconnu ;
  l'apostrophe sur un numéro saisi comme texte. Le port libre est remplacé par
  A5. Registre : relectures de l'API publique et des exports.

## B. Données et registre

- **B1. Unicité de l'écriture ACHAT d'un paiement** : contrainte partielle
  sur la référence du paiement, sur le modèle de `CONSOMMATION`, après
  vérification des formes de référence existantes (paiement en ligne et
  paiement manuel), avec un test de concurrence. Zone du registre de crédits :
  préparé en local, poussé avec l'accord de l'utilisateur. Registre :
  relecture des rappels de paiement.
  Appliqué le 26 novembre 2026, sur la branche locale `correctif-b1-achat`,
  non poussé : contrainte `registre_achat_unique_par_paiement` (migration
  `credits 0007`), unique sur la référence des écritures ACHAT dont la
  référence commence par `paiement:`. Les paiements en ligne et manuels
  écrivent tous deux `paiement:<transaction>` (`reference_registre`) ; les
  autres références (virements, tests) restent libres. Trois tests, dont deux
  achats simultanés en threads qui n'en écrivent qu'un. Avant tout
  déploiement : vérifier qu'aucun doublon `paiement:` n'existe en production,
  sans quoi la migration échoue (à la charge de l'utilisateur).
- **B2. Devise du statut** : seul le XOF crédite ; toute autre devise lève
  une alerte sans rien créditer. Registre : relecture des rappels de paiement.
  Appliqué le 30 novembre, un seul contrôle, dans `_confirmer`
  (`paiements/services.py`), là où le crédit se décide : avant le changement
  d'état de la transaction, avant toute écriture au registre et avant le
  contrôle du montant. Un seul chemin en ligne crédite (rappel, relance de
  l'ordonnanceur et simulateur passent tous par `verifier`) ; la saisie
  manuelle (virement, espèces) n'a ni fournisseur ni devise et reste en FCFA
  entiers. `Statut.devise` est vide par défaut, donc fermée : un adaptateur qui
  ne la rend pas ne crédite rien. Seule la chaîne exacte `XOF` passe (`xof`,
  espaces, `EUR`, vide, absente : refusées). Refus : erreur au journal,
  événement `paiements.transaction.anomalie` avec la devise tronquée à dix
  caractères, transaction inchangée (reprise-able par un statut en XOF), aucun
  ACHAT. Une transaction déjà CONFIRME n'est pas touchée. Bruit : la relance
  revérifie chaque minute pendant les quinze minutes d'attente, puis toutes les
  quinze minutes pendant un jour pour les expirés ; l'événement est unique par
  transaction et par devise annoncée (clé d'idempotence), seule la ligne du
  journal applicatif se répète. Pas de migration ; B1 intact.
- **B3. `core.Audit`** : les deux `ForeignKey` deviennent des UUID simples,
  indexés, sous le même nom de colonne. La migration ne touche aucune
  politique de cloisonnement ; si elle le devait, arrêt et retour à la session
  responsable. Registre : points ouverts, lot 1.
  Appliqué le 26 novembre 2026 : `auteur_id` et `client_id` de `core.Audit`
  deviennent des UUID simples indexés, colonnes inchangées (migration
  `core 0044` : seules les deux clés étrangères tombent, l'index composite
  `audit_client_date` est recréé sur `client_id`). La politique de
  `core_audit` est une insertion seule, indépendante de ces colonnes : aucune
  politique de cloisonnement touchée. L'écriture passe par `auditer`, qui
  prend toujours des objets ; l'administration affiche les identifiants et perd
  la recherche par courriel de l'auteur et par raison sociale du compte
  (conséquence acceptée). Migration éprouvée sur des lignes d'audit
  existantes, dans la base de test jetable : aller-retour 0043 et 0044 avec le
  déclencheur d'écriture seule en place, lignes relues intactes, index
  conservés.
- **B4. Tables sans cloisonnement** : `comptes_code_secours` reste en l'état.
  Le rôle applicatif perd ses droits sur `core_evenement_traite` si, et
  seulement si, le service web ne s'en sert pas ; dans une migration dédiée de
  `core`. Registre : points ouverts.
  Préparé le 30 novembre sur la branche locale `correctif-b4`, non poussé
  (accord de l'utilisateur attendu, zone voisine du cloisonnement). Recensement
  des appelants de `traiter_une_fois`, seule porte de la table : `workers/accuses.py`
  (quatre abonnements), `workers/webhook.py` (événements des clients, alertes de
  l'exploitation) et `apps.core.bus.traiter_message`, appelé par aucun service ;
  tous tournent dans des workers, avec `SMS_CONNEXION_PAR_DEFAUT=WORKER`, donc
  sous le rôle worker. Aucune vue, aucun service appelé par le web, aucun écran
  d'administration ne lit la table. Migration `core 0045` : retire SELECT,
  INSERT, UPDATE et DELETE à tout rôle qui en a sur la table, n'en est pas le
  propriétaire et ne contourne pas le cloisonnement (le rôle applicatif), sans
  nommer de rôle ; worker et back-office gardent les leurs ; TRUNCATE, accordé
  sur le poste de développement seul pour vider la base des tests, n'est pas
  touché. Aucune politique de cloisonnement touchée. Test : sous le rôle
  applicatif, lire la table ou appeler `traiter_une_fois` lève « permission
  denied » ; deux tests qui l'appelaient sous ce rôle passent sous celui des
  workers, comme en exploitation.
- **B5. Rétention du journal** : douze mois consultables, puis purge par
  partition mensuelle des partitions de plus de douze mois pleins. La purge est
  construite mais **inactive tant que `JOURNAL_RETENTION_MOIS` n'est pas réglé
  dans l'environnement**, sans valeur par défaut : rien n'est effacé avant que
  l'utilisateur l'ait réglé, après validation juridique. Le dossier de preuve
  couvre déjà douze mois. Registre : points ouverts, T-89.
  Construite le 30 novembre, inactive. `journal.services.purger_partitions_anciennes`,
  appelée par l'ordonnanceur avec les tâches quotidiennes : sans
  `JOURNAL_RETENTION_MOIS` (vide dans `.env.example`, aucune valeur par défaut
  dans les réglages), elle ne fait rien. Réglée à N, elle garde le mois entamé
  et les N mois pleins qui le précèdent, et efface (DROP TABLE, par la
  connexion du propriétaire) les partitions de `journal_message` et de
  `journal_evenement` plus anciennes, chacune dans sa transaction, avec une
  ligne au journal applicatif par partition. Choix faits en appliquant, par
  délégation de l'utilisateur du 30 novembre : la valeur est refusée sous
  douze mois (le dossier de preuve en couvre douze), ou si elle n'est pas un
  entier écrit en chiffres ASCII ; un refus n'efface rien et s'écrit en erreur
  au journal applicatif. Une partition au nom inattendu est laissée en place.
  Les compteurs pré-agrégés (`journal_compteur`) ne sont pas touchés.
  Relecture de la session responsable : l'ordonnanceur tourne sous le rôle
  worker et n'a pas forcément la connexion du propriétaire. Sans elle, la purge
  n'efface rien et écrit une erreur au journal applicatif. L'activation demande
  donc deux réglages dans l'environnement de l'ordonnanceur :
  `JOURNAL_RETENTION_MOIS` et les identifiants du propriétaire
  (`POSTGRES_PROPRIETAIRE_USER`, `POSTGRES_PROPRIETAIRE_PASSWORD`).
- **B6. Imports** : 500 000 lignes au plus ; la borne de 1 Go décompressé est
  gardée. Registre : relecture des exports et des imports.
  Appliqué le 30 novembre, au traitement par le worker d'import
  (`contacts/imports.py`, `MAX_LIGNES`), seul endroit où le fichier est lu en
  entier : le dépôt ne lit que le début. La borne vaut pour les trois formats
  (CSV, tableur, document), qui passent par la même boucle. Comptées : les
  lignes de données non vides, comme `lignes_total` ; l'entête et les lignes
  vides ne comptent pas. Au-delà, l'import échoue comme un fichier illisible :
  rien n'est intégré, la table de transit et les rejets sont vidés, et le
  client lit « Fichier trop long : 500 000 lignes au plus. Découpez-le en
  plusieurs fichiers. » La page de dépôt annonce la borne. `DECOMPRESSE_MAX`
  (1 Go) inchangé.

## C. Métier

- **C1. Palier et plafonds d'un client** : le palier est réglé par la
  finance, les plafonds par l'exploitation, et les deux par le
  super-administrateur, avec des permissions dédiées, un motif obligatoire et
  un service audité, sur le modèle de `changer_mode_reglement`. Registre :
  relecture des rôles du back-office.
  Appliqué le 30 novembre. Deux permissions dédiées, `backoffice.regler_palier`
  (rôle Finance) et `backoffice.regler_plafonds` (rôle Exploitation) ; le
  super-administrateur a les deux. Deux services dans `comptes/services.py`,
  `changer_palier` et `regler_plafonds` : motif obligatoire, ligne verrouillée,
  trace `comptes.palier` ou `comptes.plafonds` avec l'ancienne et la nouvelle
  valeur, rien d'écrit si rien ne change. Deux écrans sur la fiche du client
  (« Régler le palier », « Régler les plafonds ») ; la fiche ne modifie plus
  ces trois champs pour personne, super-administrateur compris, et l'ancienne
  trace `backoffice.client.limites` n'est plus écrite. Choix faits en
  appliquant, par délégation de l'utilisateur du 30 novembre :
  1. Le palier se règle entre Vérifié et Contractuel seulement. Un compte au
     palier Découverte n'en sort que par l'approbation de son dossier (revue
     des pièces), et aucun compte n'y retourne par ce chemin : sans cela, la
     finance contournerait la revue KYC.
  2. Les plafonds ne suivent pas un changement de palier : ils relèvent de
     l'exploitation. Seule l'approbation d'un dossier les pose encore d'après
     le palier accordé.
  3. Plafonds : un message par heure au moins, l'horaire au plus égal au
     journalier, deux milliards au plus (borne de la colonne entière).
- **C2. T-83, prix public plafond** : un client ne paie jamais plus que la
  grille publique. **Consigné seulement** : la décision change ce que paient
  les clients, elle attend la confirmation de l'utilisateur. Registre : T-83.
  Confirmée par l'utilisateur le 30 novembre (dans le terminal de la session
  responsable) et appliquée le même jour dans `credits/tarifs.py` : réseau par
  réseau, le client paie le plus bas des prix qui le visent, grille publique
  comprise ; à prix égal, la grille négociée l'emporte, puis la promotion,
  puis la publique. Chaque grille est lue à son palier, avec le même volume du
  mois : au-delà d'un palier public plus bas que la négociée, le public
  s'applique. Le tarif figé d'une campagne nomme alors la grille publique. Les
  campagnes déjà confirmées gardent leur tarif figé ; aucune facture ni aucune
  écriture passée n'est reprise. Sans grille publique en vigueur, il n'y a pas
  de plafond.
- **C3. T-80, rapprochement à heure fixe** : une fois par jour à 02 h 00,
  heure de Ouagadougou, sans répéter l'alerte après un redémarrage.
  Registre : T-80.
  Appliqué le 30 novembre. `credits.rapprochement.est_du` : le passage est dû
  si aucun n'a eu lieu depuis la dernière échéance de 02 h 00 (fuseau
  `Africa/Ouagadougou`). L'ordonnanceur le demande chaque minute. L'instant du
  dernier passage est celui que la supervision lit déjà dans Redis
  (`sms:rapprochement:dernier`) : un redémarrage dans la journée ne relance
  rien, donc ne répète aucune alerte. Choix faits en appliquant, par
  délégation de l'utilisateur du 30 novembre : un ordonnanceur arrêté à 02 h 00
  rattrape le passage manqué à son démarrage, une fois, plutôt que de sauter
  un jour ; si la clé Redis est perdue (Redis vidé), le passage repart une
  fois au démarrage. Les autres tâches quotidiennes (effacement des comptes
  clos, contrôle des campagnes terminées, purges) gardent leur rythme de
  vingt-quatre heures depuis le démarrage : elles ne lèvent pas d'alerte.
- **C4. Alertes vers les agents** : l'alerte critique de fraude et l'écart du
  rapprochement partent par courriel aux agents d'exploitation actifs, par un
  consommateur d'événements placé dans la couche que la charte permet.
  Registre : T-80, T-101.
  Appliqué le 30 novembre. Une file abonnée au bus, `backoffice.alertes`,
  reçoit `conformite.fraude.alerte` et `credits.rapprochement.ecart`
  (`ABONNEMENTS` admet désormais plusieurs motifs par file). Le consommateur
  vit dans `backoffice` (`apps/backoffice/alertes.py`), sixième couche, la
  seule qui connaisse à la fois les rôles d'agent et les deux modules qui
  publient. Il tourne dans le worker webhook, qui porte déjà les autres
  abonnements sortants : aucun processus à ajouter au déploiement. Chaque
  événement passe par `traiter_une_fois` ; les courriels partent après la
  validation de la transaction. Destinataires : agents actifs du groupe
  Exploitation (`is_staff`, sans compte client) ; le super-administrateur ne
  les reçoit que s'il a aussi ce rôle. Choix faits en appliquant, par
  délégation de l'utilisateur du 30 novembre : une alerte anti-fraude ne part
  que si elle est critique (l'événement est aussi publié à l'ouverture d'une
  alerte simple) ; un écart de rapprochement part toujours, un courriel par
  client en écart ; sans aucun agent d'exploitation actif, une erreur est
  écrite au journal applicatif et l'alerte reste visible au back-office.
- **C5. Autres choix des lots 7 à 9** : confirmés tels quels. Deux
  exceptions : la numérotation F et AV reste liée aux factures (réservée à
  l'utilisateur) ; T-97, la recopie vers Jasmin, reste manuelle par script au
  lancement. Registre : sections des lots 7, 8 et 9.
- **C6. Reprise de la file `rebut`**, décidée en cours de journée par la
  session responsable : une commande `rejouer_rebut` republie les messages du
  rebut dans leur file d'origine ; à blanc par défaut, le vrai rejeu avec
  `--appliquer`. Le rejeu d'un accusé est déjà sans effet en double. Avec un
  test, après E.
  Appliqué le 30 novembre : `manage.py rejouer_rebut [--appliquer]
  [--limite N]`, sur `apps.core.files.rejouer_rebut`. À blanc, les messages
  sont lus, listés (identifiant, file d'origine, dernière erreur) et rendus au
  rebut. Avec `--appliquer`, un message dont la file d'origine (en-tête
  `sms-file-origine`) est une file connue y est republié par l'échange par
  défaut, ce qui vaut aussi pour les files abonnées au bus ; ses en-têtes de
  tentative et de palier sont retirés, il reparcourt donc tous les paliers ;
  l'en-tête `sms-rejeu` compte ses sorties du rebut ; il n'est retiré du rebut
  qu'après la confirmation de la publication. Un message sans file d'origine
  connue reste au rebut. Test contre le vrai RabbitMQ
  (`apps/core/tests/test_files.py`).

## Corrélation des accusés quand Redis tombe

Relevé à la relecture d'A1, avancé par la session responsable juste après A4,
avant B1. Zone délicate : préparé en local, relu par la session responsable,
poussé avec l'accord de l'utilisateur.

- Aujourd'hui, une panne de Redis retarde l'accusé sans le perdre : le worker
  le republie aux paliers de réessai (environ 8 h 36 en tout), puis le range
  dans `rebut`. Un message déjà SOUMIS n'est jamais resoumis
  (`journal.services.soumettre`), et la consommation du crédit se fait une
  seule fois au rejeu : ni double envoi ni double facturation.
- Correctif attendu : `retrouver()` lit la base quand Redis lève, pas
  seulement quand la clé manque ; le SET de `enregistrer()`, l'INCR du
  compteur des soumis et `sante.enregistrer_accuse`, posés après validation,
  attrapent l'erreur Redis et la journalisent.
- Tests : délai Redis simulé à la soumission (une seule soumission à la
  passerelle, une seule consommation), accusé corrélé par la base pendant la
  panne, accusé rejoué deux fois pendant la panne et compté une fois.
- Appliqué le 26 novembre 2026, sur la branche locale
  `correctif-correlation-redis`, non poussé : `core.redis.tolerer` exécute une
  écriture Redis posée après validation et journalise l'erreur au lieu de la
  laisser remonter ; `correlation.retrouver` lit la base quand Redis lève.
  Quatre tests de panne (`telecom/tests/test_correlation.py`), tous en échec
  sans le correctif : une seule soumission à la passerelle et une relivraison
  qui ne la rappelle pas, accusé corrélé par la base, accusé rejoué trois fois
  appliqué une fois, accusé sans message rangé parmi les orphelins. Précision :
  `soumettre` ne touche pas au registre de crédits (la réservation se fait en
  amont, au niveau de la campagne), donc la preuve porte sur l'appel à la
  passerelle et la transition d'état, pas sur une consommation de crédit.
- Relecture de la session responsable (26 novembre) : le compteur des STOP
  sans émetteur (`CLE_DESINSCRIPTIONS_SANS_EMETTEUR`) reçoit la même
  protection, avec son test. Deux points consignés sans correction :
  1. Quand Redis est muet plutôt que refusé, chaque appel peut coûter
     `REDIS_DELAI_S` (2 s) ; un accusé peut attendre trois ou quatre appels
     de ce délai. Rien n'est perdu ni doublé, mais le débit des accusés
     chute. Piste, à examiner après B1 : étendre le disjoncteur de cinq
     secondes de `core.repli` à `tolerer` et à `retrouver`. Les tests
     simulent une connexion refusée (port 1), pas un Redis muet.
  2. Les compteurs `CLE_SOUMIS` et des STOP sans émetteur restent sous la
     réalité après une panne : les incréments omis ne se rattrapent pas, et
     la supervision du back-office les lit.
- État au 26 novembre 2026 : fait en local, en attente de la relecture de la
  session responsable et de l'accord de l'utilisateur pour le push.

## D. Qualité

- **D1. `tests/test_envoi_debit.py`** : les deux mesures au temps réel
  deviennent robustes (débit mesuré sans plafond de durée totale, attente de
  démarrage de soixante secondes). Tests seulement. Registre : bilan du
  8 novembre.
  Appliqué le 30 novembre, tests seulement. Les trois attentes de démarrage
  d'un worker passent de dix à soixante secondes (`DEMARRAGE_MAX_S`). Le débit
  ne se mesure plus par la durée totale (plafond de 3,9 s, dépassé une fois à
  3,98 s) mais par l'écart médian entre deux soumissions, de 95 à 115 ms
  (115 ms reprend l'ancien plafond pour 34 écarts) : quelques soumissions
  retardées par un exécuteur chargé ne le déplacent pas. Ce que le test
  vérifie reste entier : jamais plus de dix soumissions dans une même seconde
  (onze font échouer le test), durée d'au moins 3,4 s, et le code
  transactionnel toujours soumis en moins de deux secondes. Exécuté par la CI
  seulement (RabbitMQ et Redis).
- **D2. Vitesse des tests, première piste**, après les tâches ci-dessus : les
  fichiers à une seule connexion passent en transaction simple, un fichier à
  la fois, mesuré avant et après. Registre : bilan du 8 novembre.
  Piste relevée à D1 (30 novembre), à examiner avec D2 : d'autres tests
  attendent encore dix secondes le démarrage d'un worker
  (`tests/test_workers.py`, `apps/api/tests/test_rappels.py`,
  `apps/journal/tests/test_transitions.py`) et peuvent échouer de même sur un
  exécuteur chargé.
  Reporté le 30 novembre faute de Docker : la décision exige de mesurer la
  durée des tests avant et après chaque fichier converti, et de vérifier que
  la conversion ne casse rien ; sans base locale, ni l'un ni l'autre n'est
  possible. À reprendre quand l'utilisateur autorisera Docker.
  Close le 30 novembre sans conversion, accordé par la session responsable.
  Les 14 fichiers transactionnels à la seule connexion default, sans fil
  d'exécution, sans on_commit et sans asyncio, ont été examinés : 13 changent
  de rôle par en_tant_que_backoffice ou en_tant_que_worker, fixtures qui
  rebranchent la connexion default et déclarent elles-mêmes transactional_db
  (conftest.py) ; retirer le marqueur n'y changerait rien. Les 3 tests
  transactionnels de test_cloisonnement prouvent ce qui se passe à la fin
  d'une transaction et doivent le rester. Aucune mesure n'était donc utile.
  L'autre piste du bilan du 8 novembre, ne vider que les tables touchées
  (conftest et création de la base de test), est notée pour l'utilisateur, non
  ouverte.

## E. Relectures de sécurité restantes

En lecture d'abord, défaut certain corrigé avec son test : composition des
campagnes, segments et programmation ; passerelle et corrélation des accusés ;
registre de crédits ; écrans du portail hors authentification. Un correctif
dans une zone délicate porte ses tests de concurrence et de rejeu, et reste en
local jusqu'à l'accord de l'utilisateur.

Fait le 30 novembre, quatre relectures en lecture seule, chaque constat revu
dans le code avant correction. Portail : valeur postée injectée dans une
expression Alpine de `campagnes/nouvelle.html` (ffbd64b). Campagnes : un
segment désactivé levait une erreur que ni l'écran (erreur 500) ni
l'ordonnanceur (récurrence bloquée) n'attendaient (c0735b4). Passerelle : la
passerelle gardée par le worker d'envoi restait tombée après un seul délai
dépassé chez Jasmin (82326f4) ; le sort inconnu d'un message déjà en file
levait une transition interdite (b25a58b). Registre de crédits, en local sur
la branche `correctif-e-credits` : la réservation d'un envoi unitaire au sort
inconnu était rendue (1ab5b2a) ; deux remboursements à la clôture simultanés
remboursaient deux fois (ee01530). Écartés et consignés dans
`a-confirmer.md` : type de campagne choisi par le client, accusés Jasmin de
niveau 1 en erreur, TRUNCATE sur le registre, connexion refusée comptée au
sort inconnu.

## Ordre de travail

Documentation des décisions, puis A2, A3, A1, A4, la corrélation des accusés
(en local), B1 (en local), B3, A7, A5,
A6, B2, C1, C2, C3, A8, A10, B4, B6, D1, C4, B5 (inactive), puis E, puis C6, puis D2.
