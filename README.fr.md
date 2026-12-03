# Sourcia

[English](README.md) · **Français**

Sourcia est un logiciel de bureau qui répond aux questions des salariés d'une PME à partir des documents
internes de l'entreprise, en citant toujours ses sources. Tout reste sur l'ordinateur : documents, index et
historique.

- **Vérifiable** : chaque réponse cite ses passages ; un clic montre le passage surligné dans le document.
- **Honnête** : si l'information n'est pas dans les documents, Sourcia le dit au lieu d'inventer.
- **Privé** : rien ne sort de l'ordinateur, sauf les passages envoyés au service d'IA choisi (européen ou
  local), et rien du tout en mode recherche.

![Réponse avec sa source surlignée dans l'aperçu](docs/screenshots/fr-answer-preview.jpg)

## Fonctionnalités

- **Dossiers synchronisés** : suivez un dossier de l'ordinateur (ou un dossier partagé monté) ; les fichiers
  ajoutés, modifiés ou supprimés sont pris en compte automatiquement.
- **Stockage cloud** : les dossiers iCloud Drive, Google Drive, OneDrive, Dropbox et Box gardés sur l'ordinateur
  par leurs applications sont détectés et suivis en un clic ; les fichiers restent dans l'application du
  fournisseur, aucun compte à connecter.
- **Clouds en ligne**, sans l'application du fournisseur : Google Drive, OneDrive, Dropbox, Box, pCloud en un
  clic, et S3, WebDAV / Nextcloud, SFTP… grâce à [rclone](https://rclone.org) (voir plus bas).
- **Import ponctuel** : boîte de dialogue ou glisser-déposer ; une copie chiffrée est gardée.
- **Questions en langage courant**, réponses en flux, citations `[n]` cliquables, refus sans source.
- **Conversation** : « bonjour », « que peux-tu faire ? », « que sais-tu ? » ou « merci » reçoivent une vraie
  réponse (ce que Sourcia connaît, des exemples de questions à cliquer) ; quand rien n'est trouvé, Sourcia
  indique quoi essayer à la place.
- **Filtre de sources** : limiter une question à des dossiers ou documents précis.
- **Aperçu intégré** : page PDF avec le passage cité surligné, texte complet des autres formats.
- **Recherche plein texte** instantanée, sans IA, avec mots surlignés.
- **Historique** : conversations épinglées, renommées, filtrées ; questions de suivi.
- **Export** d'une conversation en PDF ou Markdown, copie d'une réponse avec ses sources.
- **Statistiques** : questions, taux de réponse, avis, questions sans réponse, documents les plus cités, export CSV.
- **Confort** : palette de commandes `⌘K`, raccourcis, thème clair / sombre / système, menu natif, fenêtre mémorisée.
- **Français et anglais** : interface et réponses, au choix dans les Réglages.
- **Assistant de bienvenue** au premier lancement : entreprise, documents, IA locale (un Ollama qui tourne est
  trouvé et réglé en un clic), première question.
- **Grandes bibliothèques** : testé avec 15 000 documents (66 000 passages) : indexés en une minute environ,
  la fenêtre s'ouvre tout de suite, la recherche répond en 0,2 s.

Formats pris en charge, 50 Mo maximum par fichier :
- documents : PDF, Word (DOCX), Excel (XLSX), PowerPoint (PPTX), LibreOffice (ODT, ODS), RTF, HTML, CSV / TSV,
  TXT, Markdown ;
- scans et images, lus par reconnaissance de texte (OCR) sur l'ordinateur : pages de PDF scannées, PNG, JPEG,
  TIFF, HEIC, WebP, BMP. macOS utilise sa reconnaissance intégrée (Vision) ; ailleurs, installez Tesseract
  (`sudo apt install tesseract-ocr tesseract-ocr-fra`, inclus dans l'image Docker) ;
- code source et configuration, lus comme du texte : Lua, Python, JavaScript / TypeScript, Java, Go, Rust,
  C / C++, C#, PHP, Ruby, Swift, SQL, shell, JSON, YAML, TOML, XML, CSS… (les identifiants en camelCase sont
  cherchables mot par mot).

Les dossiers synchronisés sont lus à toutes les profondeurs. Les fichiers cachés, les fichiers temporaires
d'Office, l'intérieur des applications (.app, .framework), `node_modules`, `__MACOSX`, les fichiers de
verrouillage et les fichiers minifiés sont ignorés ; les fichiers pouvant contenir des secrets (`.env`, clés,
`credentials.json`…) ne sont jamais lus.

Les fichiers cloud gardés « en ligne uniquement » sont aussi récupérés : iCloud Drive est invité à les
télécharger (ils sont indexés à la synchronisation suivante, en moins d'une minute) et les autres fournisseurs
téléchargent un fichier dès que Sourcia le lit.

| Dossiers synchronisés | Réglages |
|---|---|
| ![Page Documents avec un dossier synchronisé](docs/screenshots/fr-documents.jpg) | ![Réglages](docs/screenshots/fr-settings.jpg) |

D'autres captures (recherche, palette `⌘K`, thème sombre) sont dans le [README anglais](README.md).

### Raccourcis

| Raccourci | Action |
|---|---|
| `⌘K` | Aller à… (question, document, conversation, action) |
| `⌘N` | Nouvelle question |
| `⌘F` | Recherche dans les documents |
| `⌘D` | Documents |
| `⌘,` | Réglages |

Sous Windows et Linux, remplacez `⌘` par `Ctrl`.

## Intelligence artificielle

Dans **Réglages**, choisissez :

- **Aucun — mode recherche** : Sourcia affiche les passages pertinents, rien ne sort de l'ordinateur.
- **Mistral AI** (France) ou **Scaleway** (Paris) : clé API à coller, stockée chiffrée.
- **Ollama** : modèle exécuté sur l'ordinateur (`ollama pull qwen2.5:7b` et `ollama pull bge-m3`).
- **Autre service compatible OpenAI**.

**Tester la connexion** vérifie la clé et les modèles. Le modèle d'embeddings (facultatif) ajoute la recherche
par le sens à la recherche par mots-clés ; le changer relance l'indexation. Les documents sont cherchables par
mots-clés dès leur lecture ; leurs vecteurs sont calculés ensuite par lots (environ 25 passages par seconde
avec `bge-m3` sur un M2 Pro), et la page Documents indique combien il en reste.

## Clouds en ligne (rclone)

Sourcia rejoint les clouds qui ne sont pas sur l'ordinateur grâce à [rclone](https://rclone.org), à installer
(`brew install rclone`, `winget install Rclone.Rclone` ou `sudo apt install rclone`).

- **Connecter** : sur la page Documents, cliquez sur Google Drive, OneDrive, Dropbox, Box ou pCloud. rclone
  ouvre la page de connexion du fournisseur dans le navigateur ; les identifiants restent dans la
  configuration de rclone et Sourcia ne les voit jamais (Google Drive est connecté en lecture seule). Les
  comptes déjà configurés avec `rclone config` (S3, WebDAV, Nextcloud, SFTP, SMB…) apparaissent aussi.
- **Suivre un dossier** : « Choisir un dossier… » parcourt le compte ; le dossier choisi est copié, dans un
  seul sens, dans `cloud/` du dossier de données, puis indexé comme un dossier de l'ordinateur. La copie est
  rafraîchie toutes les 15 minutes et par « Synchroniser maintenant » ; seuls les formats pris en charge sont
  copiés (ni programmes, ni secrets), et Google Docs, Sheets et Slides sont lus comme des fichiers Office. La
  copie n'est pas chiffrée, comme les fichiers d'un dossier synchronisé.
- Sourcia n'écrit jamais dans le cloud : arrêter de suivre un dossier supprime seulement sa copie locale.
- **Déconnecter** (✕ à côté d'un compte) : ses dossiers suivis quittent Sourcia avec leurs copies locales. Un
  compte connecté depuis Sourcia est aussi retiré de rclone ; un compte de votre propre configuration rclone y
  reste et est seulement masqué (on peut le réafficher depuis la même section).

## Serveur (Docker)

Pour un NAS ou un ordinateur partagé, Sourcia tourne aussi en serveur, avec l'interface dans un navigateur :

```bash
docker compose up -d --build
docker compose logs sourcia     # affiche le lien d'accès : http://localhost:8000/api/open?token=…
```

- Les dossiers à suivre sont montés en lecture seule dans `/documents` (`SOURCIA_DOCUMENTS=/chemin/des/documents`)
  et choisis par leur chemin sur le serveur ; on peut aussi importer des fichiers depuis le navigateur.
- `docker-compose.yml` n'écoute que sur cet ordinateur. Sur un NAS : `SOURCIA_BIND=0.0.0.0` et
  `SOURCIA_ALLOWED_HOSTS=nas.local,192.168.1.20` (les noms tapés dans la barre d'adresse).
- Toutes les personnes qui ont le lien d'accès partagent le même espace, comme dans le logiciel. Le jeton est
  dans `.access_token` du volume de données : supprimez-le et redémarrez pour révoquer les liens déjà donnés.
- Un Ollama qui tourne sur la machine hôte répond à `http://host.docker.internal:11434/v1` (Réglages).
- rclone est inclus dans l'image, avec sa configuration dans le volume de données. Ajoutez un compte avec
  `docker compose exec -it sourcia rclone config` (répondez « No » à la question du navigateur et suivez
  rclone), ou copiez une configuration faite sur un ordinateur :
  `docker compose exec -T sourcia sh -c 'cat > /data/rclone.conf' < ~/.config/rclone/rclone.conf`.

Sans Docker : `make console` (données dans `backend/console-data` ; ouverte au réseau, elle répond au nom et à
l'adresse de cet ordinateur).

## Console d'entreprise

Pour un déploiement en entreprise, le serveur est aussi une console qui gère les applications de bureau des
salariés. Au démarrage, il affiche un second lien, réservé à l'administrateur (`.admin_token` dans le volume
de données, ou `SOURCIA_ADMIN_TOKEN`). Il ouvre la console, une interface à part avec un **tableau de bord**
(parc, chiffres, points à vérifier : application silencieuse depuis 3 jours, documents illisibles, mise à jour,
réglages non appliqués), les **applications** (recherche, filtres, et une page par application avec son
activité), les **personnes**, le **déploiement**, les **réglages imposés**, les **statistiques**, un
**journal** de toutes les actions et les **sauvegardes** :

- **Déployer** (page Déploiement, trois étapes, une seule fois) : (1) l'adresse de la console sur le
  réseau et les domaines e-mail de l'entreprise (par exemple `@durand.fr`) ; (2) le logiciel, en ZIP par
  système (`make package` produit `dist/Sourcia-{macOS,Windows,Linux}.zip`, les autres systèmes construits
  par GitHub Actions), déposé sur la page ; (3) le lien à envoyer, avec un message prêt à envoyer.
  Les salariés ouvrent le lien, téléchargent Sourcia déjà configuré pour l'entreprise, l'ouvrent et créent
  leur compte avec leur e-mail professionnel et un mot de passe : les réglages de l'entreprise s'appliquent
  aussitôt. La page Personnes liste les comptes et leurs ordinateurs ; désactiver une personne partie révoque
  tous ses ordinateurs. Renouveler la clé (options avancées) change le lien. Pour un outil de gestion de
  parc, les options avancées donnent aussi le fichier de configuration (`sourcia-entreprise.json`) à déposer
  dans `/Library/Application Support/Sourcia/` (macOS), `%ProgramData%\Sourcia\` (Windows) ou
  `/etc/sourcia/` (Linux).
- **Une application déjà installée** rejoint l'entreprise de la même façon : Réglages → Entreprise → ouvrir
  le fichier de configuration, puis créer le compte.
- **Imposer des réglages** : nom de l'entreprise, langue, service d'IA, modèles et clé API, appliqués par
  chaque application sous 5 minutes. **Verrouillés**, les salariés ne peuvent plus les changer ; sinon ils
  sont seulement proposés. Un champ vide est laissé au choix de chaque application.
- **Voir le parc** : chaque application avec son utilisateur, son état (en ligne, hors ligne, révoquée,
  partie), sa version (et si une mise à jour existe), ses documents, l'IA utilisée et si les réglages de
  l'entreprise sont appliqués.
- **Statistiques de toute l'entreprise** : questions, taux de réponse, réponses utiles, questions sans bonne
  réponse (avec qui les a posées) et documents les plus cités, sur 30 jours.
- **Révoquer une application** (ordinateur perdu, départ) : elle ne reçoit plus les réglages ni la clé API.
- **Renouveler le lien administrateur** (page Déploiement, options avancées) s'il a pu être vu : l'ancien lien
  et tous les navigateurs qu'il a ouverts n'entrent plus. **Se déconnecter** de la console depuis sa barre
  latérale.
- **Réinitialiser un mot de passe** (page Personnes) : la personne recrée le compte depuis le logiciel, avec le
  même e-mail, et le retrouve tel quel. Cela libère aussi un e-mail pris par quelqu'un d'autre.
- **L'ordinateur de la console change d'adresse** : les applications connaissent aussi son nom sur le réseau
  (`nom.local`) et sa dernière adresse IP, les essaient quand la première ne répond plus, et gardent celle qui
  répond.
- **Mettre à jour les applications** : déposez le nouveau ZIP sur la page Déploiement. La console lit sa
  version et chaque application plus ancienne affiche un bandeau. Un clic la télécharge depuis la console (en
  HTTPS, voir plus bas) et la vérifie avec l'empreinte donnée par la console ; elle est alors installée (macOS)
  ou déposée dans Téléchargements.
- **Sauvegardes** : une par jour toute seule (les 14 dernières sont gardées dans `console-data/backups`), ou
  une tout de suite depuis la page Sauvegardes, chacune à télécharger. Elles contiennent la base, les réglages
  et les clés de la console. Pour en restaurer une, arrêtez la console, puis lancez
  `uv run --directory backend python -m app.backup restore ./console-data/backups/<fichier>.zip`.

Les documents ne quittent jamais les ordinateurs : une application envoie le nom de l'ordinateur, sa version,
le nombre de documents, l'IA utilisée et ses statistiques (dont le texte des questions restées sans réponse).

`make console` sert aussi HTTPS sur le port 8443 (`HTTPS_PORT`) avec son propre certificat, créé une fois dans
`console-data/tls`. Les applications reçoivent ce certificat dans leur fichier de configuration et ne font
confiance qu'à lui : mots de passe et clé API ne circulent jamais en clair sur le réseau ; les applications
installées avant HTTPS y passent à leur prochain rapport. Le HTTP simple (port 8000) ne garde que les pages
d'installation et redirige le reste vers HTTPS : le navigateur demande une fois d'accepter le certificat.

La commande d'installation Mac passe aussi par HTTPS et ne fait confiance qu'à la clé publique de la console
(`--pinnedpubkey` de curl) : personne sur le réseau ne peut glisser une autre application. Envoyez-la dans le
message de la page Déploiement, qui la contient : la page d'installation, elle, est en HTTP simple. Un
téléchargement depuis un navigateur (Windows, Linux) ne peut être protégé que par un certificat déjà reconnu
par les ordinateurs, comme celui de l'autorité de l'entreprise.

## Installer et construire

Prérequis : [uv](https://docs.astral.sh/uv/) (il installe Python 3.12) et Node 20.

```bash
./desktop/build.sh            # macOS → dist/Sourcia.app, Linux → dist/Sourcia/
```

Sous Windows : `powershell desktop\build.ps1` → `dist\Sourcia\Sourcia.exe`. Chaque système construit sa propre
version. Sur macOS l'application est signée localement ; avec un identifiant Apple Developer, elle est aussi
notarisée par Apple et s'ouvre d'un double-clic partout (voir `desktop/sign.sh`). Sans cela, la page
d'installation donne aux utilisateurs Mac une commande Terminal d'une ligne : téléchargée ainsi, macOS ouvre
l'application sans rien demander. Sur Windows, avec un certificat de signature de code (`SOURCIA_SIGN_CERT`,
le fichier `.pfx`, et `SOURCIA_SIGN_PASSWORD` ; dans GitHub Actions les secrets `WINDOWS_CERT` en base64 et
`WINDOWS_CERT_PASSWORD`), `build.ps1` signe `Sourcia.exe` et Windows n'avertit plus au premier lancement.

Emplacement des données :

| Système | Dossier |
|---|---|
| macOS | `~/Library/Application Support/Sourcia` |
| Windows | `%APPDATA%\Sourcia` |
| Linux | `~/.local/share/Sourcia` |

Réglages → À propos → **Afficher le dossier des données** l'ouvre directement. Pour sauvegarder Sourcia,
copiez ce dossier (il contient la clé de chiffrement des copies importées).

## Qualité des réponses

`backend/eval` contient un corpus d'évaluation (14 documents d'un fabricant fictif) et des jeux de questions avec
les réponses attendues, y compris des questions dont la réponse n'est dans aucun document. En mode recherche
(sans IA générative), le score « bonne réponse ou refus justifié » est de 92 % sur les questions de réglage,
94 % sur des questions jamais vues, 100 % sur les fautes de frappe et 91 % sur un corpus français. Le bon passage
figure parmi les six sources transmises au modèle dans 100 % des cas. Avec une IA locale (Ollama, `qwen2.5:7b`
et `bge-m3`, sur un Apple M2 Pro 16 Go) : 97 % en anglais, 100 % sur le corpus français, toutes les questions hors
sujet refusées, environ 3 secondes par réponse. Détails dans la section
[Answer quality](README.md#answer-quality) du README anglais.

## Développement

Le code, les commentaires et les messages de commit sont en anglais. Les tâches courantes passent par `make`
(lancez `make` pour les lister). Les dépendances Python sont déclarées dans `pyproject.toml` et figées
dans `uv.lock` :

```bash
make install       # dépendances Python (uv) et Node
make run           # le logiciel depuis les sources
make test          # tests, dont le contrôle de qualité des réponses
make lint          # ruff (make format corrige ce qu'il peut)
make build         # l'application à distribuer (dist/Sourcia.app sur macOS)
```

Détails dans la section [Development](README.md#development) du README anglais. Les traductions françaises se
trouvent dans `frontend/src/i18n/fr.js` (interface) et `backend/app/i18n.py` (réponses, consignes de l'IA,
erreurs, menu natif).
