# Sourcia

**English** · [Français](README.fr.md)

Sourcia is a desktop app that answers employees' questions from a company's internal documents, and always
cites its sources. Everything stays on the computer: documents, index and history.

- **Verifiable**: every answer cites its passages; one click shows the passage highlighted in the document.
- **Honest**: when the information is not in the documents, Sourcia says so instead of making something up.
- **Private**: nothing leaves the computer, except the passages sent to the AI service you chose (European or
  local), and nothing at all in search mode.

![Answer with its source highlighted in the preview](docs/screenshots/en-answer-preview.jpg)

## Features

- **Synced folders**: sync a folder of the computer (or a mounted shared drive); added, changed or deleted
  files are picked up automatically.
- **Cloud storage**: iCloud Drive, Google Drive, OneDrive, Dropbox and Box folders kept on the computer by their
  apps are detected and synced in one click; files stay with the provider's app, no account to connect.
- **Online cloud storage**, without the provider's app: Google Drive, OneDrive, Dropbox, Box, pCloud in one
  click, and S3, WebDAV / Nextcloud, SFTP… through [rclone](https://rclone.org) (see below).
- **One-off import**: file dialog or drag and drop; an encrypted copy is kept.
- **Questions in plain language**, streamed answers, clickable `[n]` citations, refusal when there is no source.
- **Conversation**: "hello", "what can you do?", "what do you know?" or "thanks" get a real answer (what
  Sourcia holds, example questions to click); when nothing is found, Sourcia says what to try instead.
- **Source filter**: restrict a question to specific folders or documents.
- **Built-in preview**: PDF page with the cited passage highlighted, full text for other formats.
- **Instant full-text search**, without AI, with highlighted words.
- **History**: pinned, renamed and filtered conversations; follow-up questions.
- **Export** a conversation to PDF or Markdown, copy an answer with its sources.
- **Statistics**: questions, answer rate, ratings, unanswered questions, most cited documents, CSV export.
- **Comfort**: `⌘K` command palette, keyboard shortcuts, light / dark / system theme, native menu,
  remembered window size.
- **English and French**: interface and answers, chosen in Settings.
- **Welcome assistant** at the first start: company, documents, local AI (a running Ollama is found and set up
  in one click), first question.
- **Large libraries**: tested with 15,000 documents (66,000 passages): indexed in about a minute, the window
  opens at once, search answers in 0.2 s.

Supported formats, up to 50 MB per file:
- documents: PDF, Word (DOCX), Excel (XLSX), PowerPoint (PPTX), LibreOffice (ODT, ODS), RTF, HTML, CSV / TSV,
  TXT, Markdown;
- scans and images, read by text recognition (OCR) on the computer: scanned PDF pages, PNG, JPEG, TIFF, HEIC,
  WebP, BMP. macOS uses its built-in recognition (Vision); elsewhere, install Tesseract
  (`sudo apt install tesseract-ocr tesseract-ocr-fra`, included in the Docker image);
- source code and configuration, read as text: Lua, Python, JavaScript / TypeScript, Java, Go, Rust, C / C++, C#,
  PHP, Ruby, Swift, SQL, shell, JSON, YAML, TOML, XML, CSS… (camelCase identifiers are searchable word by word).

Synced folders are read at any depth. Hidden files, Office temporary files, app bundles (.app, .framework),
`node_modules`, `__MACOSX`, lock files and minified files are skipped, and files that may hold secrets (`.env`,
keys, `credentials.json`…) are never read.

Cloud files kept "online only" are fetched too: iCloud Drive is asked to download them (they are indexed at the
next sync, within a minute), and the other providers download a file as soon as Sourcia reads it.

| Synced folders | Full-text search |
|---|---|
| ![Documents page with a synced folder](docs/screenshots/en-documents.jpg) | ![Search results with highlighted words](docs/screenshots/en-search.jpg) |

| Command palette | Dark theme |
|---|---|
| ![Command palette](docs/screenshots/en-palette.jpg) | ![Dark theme with a text preview](docs/screenshots/en-dark.jpg) |

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| `⌘K` | Go to… (question, document, conversation, action) |
| `⌘N` | New question |
| `⌘F` | Search the documents |
| `⌘D` | Documents |
| `⌘,` | Settings |

On Windows and Linux, use `Ctrl` instead of `⌘`.

## Artificial intelligence

![Settings](docs/screenshots/en-settings.jpg)

In **Settings**, choose:

- **None — search mode**: Sourcia shows the relevant passages, nothing leaves the computer.
- **Mistral AI** (France) or **Scaleway** (Paris): paste an API key, stored encrypted.
- **Ollama**: a model running on the computer (`ollama pull qwen2.5:7b` and `ollama pull bge-m3`).
- **Another OpenAI-compatible service**.

**Test the connection** checks the key and the models. The embedding model (optional) adds search by meaning
to keyword search; changing it reindexes the documents. Documents are searchable by keywords as soon as they
are read; their vectors are computed afterwards in batches (about 25 passages per second with `bge-m3` on an
M2 Pro), and the Documents page shows how many are left.

## Online cloud storage (rclone)

Sourcia reaches the clouds that are not on the computer through [rclone](https://rclone.org), which has to be
installed (`brew install rclone`, `winget install Rclone.Rclone` or `sudo apt install rclone`).

- **Connect**: on the Documents page, click Google Drive, OneDrive, Dropbox, Box or pCloud. rclone opens the
  provider's sign-in page in the browser; the credentials stay in rclone's configuration and Sourcia never sees
  them (Google Drive is connected read-only). The accounts already set up with `rclone config` (S3, WebDAV,
  Nextcloud, SFTP, SMB…) are listed too.
- **Follow a folder**: "Choose a folder…" browses the account; the chosen folder is copied, one way, into
  `cloud/` in the data folder, then indexed like a folder of the computer. The copy is refreshed every
  15 minutes and by "Sync now"; only the supported formats are copied (no programs, no secrets), and Google
  Docs, Sheets and Slides are read as Office files. The copy is not encrypted, like the files of a synced
  folder.
- Sourcia never writes to the cloud: deleting a copied file in Sourcia's folder is undone at the next refresh,
  and stopping to follow a folder only deletes its local copy.
- **Disconnect** (✕ next to an account): its followed folders leave Sourcia with their local copies. An account
  connected from Sourcia is also removed from rclone; an account of your own rclone configuration stays there
  and is only hidden (it can be shown again from the same section).

## Server (Docker)

For a NAS or a shared computer, Sourcia also runs as a server whose interface opens in a browser:

```bash
docker compose up -d --build
docker compose logs sourcia     # prints the access link: http://localhost:8000/api/open?token=…
```

- The folders to sync are mounted read-only at `/documents` (`SOURCIA_DOCUMENTS=/path/to/documents`) and
  chosen by their path on the server; files can also be imported from the browser.
- `docker-compose.yml` listens on this computer only. On a NAS: `SOURCIA_BIND=0.0.0.0` and
  `SOURCIA_ALLOWED_HOSTS=nas.local,192.168.1.20` (the names people type in the address bar).
- Everyone with the access link shares the same space, as in the desktop app. The token is in
  `.access_token` in the data volume: delete it and restart to revoke the links already shared.
- An Ollama running on the host is reachable at `http://host.docker.internal:11434/v1` (Settings).
- rclone is in the image, with its configuration in the data volume. Add an account with
  `docker compose exec -it sourcia rclone config` (answer "No" to the web browser question and follow rclone's
  instructions), or copy a configuration made on a computer:
  `docker compose exec -T sourcia sh -c 'cat > /data/rclone.conf' < ~/.config/rclone/rclone.conf`.

Without Docker: `make console` (data in `backend/console-data`; open to the network, it answers to this
computer's own name and address).

## Company console

For a rollout in a company, the server is also a console that manages the employees' desktop apps. At
start-up it prints a second link, for the administrator only (`.admin_token` in the data volume, or
`SOURCIA_ADMIN_TOKEN`). It opens the console, an interface of its own with a **dashboard** (fleet, figures,
what needs a look: an app silent for 3 days, unreadable documents, an update, settings not applied), the
**apps** (search, filters, and a page per app with its activity), **people**, **deployment**, **imposed
settings**, **statistics**, a **journal** of every action and the **backups**:

- **Deploy** (Deployment page, three steps, once): (1) the console address on the network and the company's
  e-mail domains (e.g. `@durand.fr`); (2) the software, as a ZIP per system (`make package` makes
  `dist/Sourcia-{macOS,Windows,Linux}.zip`, the other systems built by GitHub Actions), dropped on the page; (3) the link to send, with a ready-to-send message. Employees open the link, download Sourcia
  already configured for the company, open it and create their account with their company e-mail and a
  password: the company settings are applied at once. The People page lists the accounts and their
  computers; deactivating someone who left revokes all their computers. Renewing the key (advanced options)
  changes the link. For a fleet management tool, the advanced options also give the configuration file
  (`sourcia-entreprise.json`) to place in `/Library/Application Support/Sourcia/` (macOS),
  `%ProgramData%\Sourcia\` (Windows) or `/etc/sourcia/` (Linux).
- **An app already installed** joins the same way: Settings → Company → open the configuration file, then
  create the account.
- **Impose settings**: company name, language, AI service, models and API key, applied by every app within
  5 minutes. **Locked**, employees can no longer change them; otherwise they are only suggested. An empty
  field is left to each app.
- **See the fleet**: every app with its user, state (online, offline, revoked, left), version (and whether an
  update exists), documents, AI used and whether the company settings are applied.
- **Statistics of the whole company**: questions, answer rate, useful answers, questions without a good answer
  (with who asked them) and most cited documents, over 30 days.
- **Revoke an app** (lost computer, departure): it no longer receives the settings nor the API key.
- **Renew the administrator link** (Deployment page, advanced options) if it may have been seen: the old link
  and every browser it opened are shut out. **Sign out** of the console from its sidebar.
- **Reset a password** (People page): the person creates the account again from the software, with the same
  e-mail, and finds it as it was. This also frees an e-mail someone else took.
- **The console's computer changes address**: the apps also know its name on the network (`name.local`) and
  its last IP address, try them when the first no longer answers, and keep the one that does.
- **Update the apps**: upload the new ZIP on the Deployment page. The console reads its version and every app
  with an older one shows a banner. One click downloads it from the console (over HTTPS, see below) and checks
  it against the fingerprint the console gives; then it is installed (macOS) or put in Downloads.
- **Backups**: one a day by itself (the last 14 are kept in `console-data/backups`), or one now from the
  Backups page, each to download. They hold the database, the settings and the console's keys. To restore
  one, stop the console, then run
  `uv run --directory backend python -m app.backup restore ./console-data/backups/<file>.zip`.

The documents never leave the computers: an app sends its computer name, version, document counts, the AI
it uses and its statistics (including the text of the questions left unanswered).

`make console` also serves HTTPS on port 8443 (`HTTPS_PORT`) with a certificate of its own, made once in
`console-data/tls`. The apps get that certificate in their configuration file and trust it only, so
passwords and the API key never cross the network in clear; apps set up before HTTPS move to it at their next
report. Plain HTTP (port 8000) keeps only the install pages and redirects the rest to HTTPS: the browser asks
once to accept the certificate.

The Mac install command also goes through HTTPS and trusts the console's public key only (curl's
`--pinnedpubkey`), so nobody on the network can slip another app in. Send it in the message of the Deployment
page, which holds it: the install page itself is plain HTTP. A download from a browser (Windows, Linux) can only
be protected by a certificate the computers already trust, such as one from the company's own authority.

## Install and build

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and Node 20.

```bash
./desktop/build.sh            # macOS → dist/Sourcia.app, Linux → dist/Sourcia/
```

On Windows: `powershell desktop\build.ps1` → `dist\Sourcia\Sourcia.exe`. Each system builds its own version.
On macOS the app is signed locally; with an Apple Developer ID it is also notarized by Apple and opens with
a double click anywhere (see `desktop/sign.sh`). Without one, the install page gives Mac users a one-line
Terminal command: downloaded that way, macOS opens the app without asking. On Windows, with a code signing
certificate (`SOURCIA_SIGN_CERT`, the `.pfx` file, and `SOURCIA_SIGN_PASSWORD`; in GitHub Actions the
`WINDOWS_CERT` secret in base64 and `WINDOWS_CERT_PASSWORD`), `build.ps1` signs `Sourcia.exe` and Windows no
longer warns at the first launch.

Data location:

| System | Folder |
|---|---|
| macOS | `~/Library/Application Support/Sourcia` |
| Windows | `%APPDATA%\Sourcia` |
| Linux | `~/.local/share/Sourcia` |

Settings → About → **Show the data folder** opens it. To back up Sourcia, copy this folder (it holds the
encryption key of the imported copies).

## Development

Requirements: [uv](https://docs.astral.sh/uv/), Node 20 and `make`. Run `make` to list every task. The Python
dependencies are declared in `pyproject.toml` and pinned in `uv.lock`.

```bash
make install       # Python and Node dependencies
make run           # the desktop app from the sources
make dev           # the server with auto-reload, for a browser at http://127.0.0.1:8000/api/open?token=dev
make test          # test suite, including the answer quality guard
make lint          # ruff (make format fixes what it can)
make build         # the app to distribute (dist/Sourcia.app on macOS)
```

For hot reload of the interface, run `make dev` and `npm run dev` in `frontend/` side by side.

### Answer quality

`backend/eval` holds an evaluation corpus (the 14 documents of a fictional manufacturer, in every supported
format) and question sets with the expected answers, including questions whose answer is in no document:

```bash
make eval          # 72 tuning questions, with every failure
make eval-holdout  # 33 questions never used for tuning
make eval-typos    # questions with spelling mistakes
```

Scores in search mode (no LLM), "correct answer or correct refusal":

| Set | Before | Now |
|---|---|---|
| Tuning questions | 72 % | 92 % |
| Held-out questions | — | 94 % |
| Spelling mistakes | 50 % | 100 % |
| French corpus (not in the repository) | 74 % | 91 % |

On the questions that have an answer, the passage that holds it is among the six sources sent to the model in
100 % of cases. `tests/test_quality.py` fails if these scores drop.

With a local AI (Ollama, `qwen2.5:7b` for answers and `bge-m3` for embeddings, on a 16 GB Apple M2 Pro):
97 % on the tuning and held-out sets, 100 % on the French corpus, every out-of-scope question refused, about
3 seconds per answer. The few misses are correct answers worded differently from the expected keywords. To
measure a service yourself:

```bash
make eval-ai                                   # Ollama qwen2.5:7b + bge-m3 by default
make eval-ai AI_URL=https://api.mistral.ai/v1 AI_MODEL=mistral-small-latest AI_EMBED=mistral-embed
```

(`EVAL_LLM_API_KEY` must hold the key for a hosted service.)

Your own test set (`question;expected` columns, keywords separated by `|`, or `REFUSAL`):

```bash
cd backend && SOURCIA_DATA_DIR=~/Library/Application\ Support/Sourcia uv run python -m app.cli eval test-set.csv
```

Translations live in `frontend/src/i18n/` (interface) and `backend/app/i18n.py` (answers, AI prompts, errors,
native menu). English is the reference: add a key there first.

## Architecture

```
desktop/sourcia_desktop.py   launcher: local server + native window (pywebview), menu, file dialogs
backend/app
├── main.py                 FastAPI app, protections (local host only, anti-CSRF header)
├── i18n.py                 user-facing text in English and French
├── sync.py                 synced folders
├── cloud.py                cloud drives on the computer
├── remote.py               online clouds through rclone (read-only copies)
├── serve.py                server mode (Docker, NAS)
├── console.py              company console: imposed settings, devices, accounts, deployment
├── managed.py              a desktop app managed by the console (enrollment, reports)
├── storage.py              reading documents (encrypted copy or original file)
├── ingest/                 extraction (PyMuPDF, python-docx, openpyxl), OCR, chunking, background indexing
├── search.py               hybrid search BM25 + vectors, RRF fusion, highlighting
├── rag.py                  follow-up rewriting, retrieval, grounded generation, refusal
├── export.py               PDF / Markdown export
└── routers/                documents, folders, search, preview, conversations, statistics, settings
frontend/src                React + Tailwind, translations in i18n/
```

Security: the server only listens on `127.0.0.1`, on a random port; the window opens with a token generated at
every launch; any request addressed to another host name is refused; imported copies and the API key are
encrypted.
