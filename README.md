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
- **One-off import**: file dialog or drag and drop; an encrypted copy is kept.
- **Questions in plain language**, streamed answers, clickable `[n]` citations, refusal when there is no source.
- **Source filter**: restrict a question to specific folders or documents.
- **Built-in preview**: PDF page with the cited passage highlighted, full text for other formats.
- **Instant full-text search**, without AI, with highlighted words.
- **History**: pinned, renamed and filtered conversations; follow-up questions.
- **Export** a conversation to PDF or Markdown, copy an answer with its sources.
- **Statistics**: questions, answer rate, ratings, unanswered questions, most cited documents, CSV export.
- **Comfort**: `⌘K` command palette, keyboard shortcuts, light / dark / system theme, native menu,
  remembered window size.
- **English and French**: interface and answers, chosen in Settings.

Supported formats, up to 50 MB per file:
- documents: PDF (with text), Word (DOCX), Excel (XLSX), PowerPoint (PPTX), LibreOffice (ODT, ODS), RTF, HTML,
  CSV / TSV, TXT, Markdown;
- source code and configuration, read as text: Lua, Python, JavaScript / TypeScript, Java, Go, Rust, C / C++, C#,
  PHP, Ruby, Swift, SQL, shell, JSON, YAML, TOML, XML, CSS… (camelCase identifiers are searchable word by word).

Synced folders are read at any depth. Hidden files, Office temporary files, app bundles (.app, .framework),
`node_modules`, `__MACOSX`, lock files and minified files are skipped, and files that may hold secrets (`.env`,
keys, `credentials.json`…) are never read.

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
to keyword search; changing it reindexes the documents.

## Install and build

Requirements: Python 3.12 and Node 20 (or `uv`).

```bash
./desktop/build.sh            # macOS → dist/Sourcia.app, Linux → dist/Sourcia/
```

On Windows: `powershell desktop\build.ps1` → `dist\Sourcia\Sourcia.exe`. Each system builds its own version.
The app is not signed: on macOS, the first time, right-click the app → Open.

Data location:

| System | Folder |
|---|---|
| macOS | `~/Library/Application Support/Sourcia` |
| Windows | `%APPDATA%\Sourcia` |
| Linux | `~/.local/share/Sourcia` |

Settings → About → **Show the data folder** opens it. To back up Sourcia, copy this folder (it holds the
encryption key of the imported copies).

## Development

```bash
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cd ../frontend && npm install && npm run build      # interface built into backend/static
cd .. && backend/.venv/bin/python desktop/sourcia_desktop.py
```

Tests: `cd backend && .venv/bin/python -m pytest`.

To work on the interface in a browser, start the server with a fixed token, open
`http://127.0.0.1:8000/api/open?token=dev`, and run `npm run dev` in `frontend/` for hot reload:

```bash
cd backend && SOURCIA_DESKTOP_TOKEN=dev SOURCIA_DATA_DIR=./data .venv/bin/uvicorn app.main:app --host 127.0.0.1
```

### Answer quality

`backend/eval` holds an evaluation corpus (the 14 documents of a fictional manufacturer, in every supported
format) and question sets with the expected answers, including questions whose answer is in no document:

```bash
cd backend
.venv/bin/python -m eval.run -v         # 72 tuning questions, with every failure
.venv/bin/python -m eval.run --holdout  # 33 questions never used for tuning
.venv/bin/python -m eval.run --typos    # questions with spelling mistakes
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
EVAL_LLM_BASE_URL=http://localhost:11434/v1 EVAL_LLM_MODEL=qwen2.5:7b EVAL_EMBEDDING_MODEL=bge-m3 \
  .venv/bin/python -m eval.run --holdout
```

Your own test set (`question;expected` columns, keywords separated by `|`, or `REFUSAL`):

```bash
cd backend && SOURCIA_DATA_DIR=~/Library/Application\ Support/Sourcia .venv/bin/python -m app.cli eval test-set.csv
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
├── storage.py              reading documents (encrypted copy or original file)
├── ingest/                 extraction (PyMuPDF, python-docx, openpyxl), chunking, background indexing
├── search.py               hybrid search BM25 + vectors, RRF fusion, highlighting
├── rag.py                  follow-up rewriting, retrieval, grounded generation, refusal
├── export.py               PDF / Markdown export
└── routers/                documents, folders, search, preview, conversations, statistics, settings
frontend/src                React + Tailwind, translations in i18n/
```

Security: the server only listens on `127.0.0.1`, on a random port; the window opens with a token generated at
every launch; any request addressed to another host name is refused; imported copies and the API key are
encrypted.
