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
- **Import ponctuel** : boîte de dialogue ou glisser-déposer ; une copie chiffrée est gardée.
- **Questions en langage courant**, réponses en flux, citations `[n]` cliquables, refus sans source.
- **Filtre de sources** : limiter une question à des dossiers ou documents précis.
- **Aperçu intégré** : page PDF avec le passage cité surligné, texte complet des autres formats.
- **Recherche plein texte** instantanée, sans IA, avec mots surlignés.
- **Historique** : conversations épinglées, renommées, filtrées ; questions de suivi.
- **Export** d'une conversation en PDF ou Markdown, copie d'une réponse avec ses sources.
- **Statistiques** : questions, taux de réponse, avis, questions sans réponse, documents les plus cités, export CSV.
- **Confort** : palette de commandes `⌘K`, raccourcis, thème clair / sombre / système, menu natif, fenêtre mémorisée.
- **Français et anglais** : interface et réponses, au choix dans les Réglages.

Formats pris en charge, 50 Mo maximum par fichier :
- documents : PDF (avec texte), Word (DOCX), Excel (XLSX), PowerPoint (PPTX), LibreOffice (ODT, ODS), RTF, HTML,
  CSV / TSV, TXT, Markdown ;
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
par le sens à la recherche par mots-clés ; le changer relance l'indexation.

## Installer et construire

Prérequis : [uv](https://docs.astral.sh/uv/) (il installe Python 3.12) et Node 20.

```bash
./desktop/build.sh            # macOS → dist/Sourcia.app, Linux → dist/Sourcia/
```

Sous Windows : `powershell desktop\build.ps1` → `dist\Sourcia\Sourcia.exe`. Chaque système construit sa propre
version. L'application n'est pas signée : au premier lancement sur macOS, faites clic droit → Ouvrir.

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
