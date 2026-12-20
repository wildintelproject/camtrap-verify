# CamTrap Verify — Developer Manual

This document covers the project architecture, development setup, configuration, build process and CI/CD pipeline.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites](#2-prerequisites)
3. [Project Structure](#3-project-structure)
4. [Development Setup](#4-development-setup)
5. [Configuration](#5-configuration)
6. [Building the Frontend](#6-building-the-frontend)
7. [Building Installers and Packages](#7-building-installers-and-packages)
8. [CI/CD — GitHub Actions](#8-cicd--github-actions)
9. [Backend API Reference](#9-backend-api-reference)
10. [Frontend Architecture](#10-frontend-architecture)
11. [Anonymized Snapshot for Double-Blind Review](#11-anonymized-snapshot-for-double-blind-review)
12. [Contributing](#12-contributing)
13. [Releasing a New Version](#13-releasing-a-new-version)
14. [Simulating a Random Subsample](#14-simulating-a-random-subsample)

---

## 1. Architecture Overview

CamTrap Verify is a **local-first web application**: the backend runs on the user's machine and the frontend is served either by the backend (packaged build) or by a Vite dev server (development mode).

```
┌────────────────────────────────────────────────────────────┐
│  Browser                                                   │
│  React 19 SPA (TypeScript + Vite + TailwindCSS)           │
└────────────────────┬───────────────────────────────────────┘
                     │ HTTP / REST
┌────────────────────▼───────────────────────────────────────┐
│  Backend — FastAPI + Uvicorn (Python 3.13)                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐ │
│  │ session_svc  │  │ workflow_svc │  │  results_svc     │ │
│  └──────────────┘  └──────────────┘  └──────────────────┘ │
│  In-memory state · pandas DataFrames · JSON/CSV on disk   │
└────────────────────────────────────────────────────────────┘
```

In **production / packaged mode**, the backend also mounts the frontend's static build at `/` (see `src/camtrap_verify/web/main.py`) and serves the API under `/api/*`.

In **development mode**, the Vite dev server runs on port 5173 and proxies `/api` requests to the backend on port 8765.

---

## 2. Prerequisites

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.12+ (3.13 for development and the releases) | Backend |
| [uv](https://github.com/astral-sh/uv) | latest | Python package manager |
| Node.js | 18+ | Frontend build |
| npm | 9+ | Frontend dependencies |
| Docker | any recent | Building the Linux packages (optional) |

---

## 3. Project Structure

```
camtrap-verify/
├── src/
│   └── camtrap_verify/
│       ├── modules/            # one folder per module: domain, application, infrastructure
│       ├── entrypoints/        # API routers and the wiring (Dishka)
│       ├── shared/             # what every part may use (errors, tables, settings)
│       └── web/                # the FastAPI app, who may use it (access.py) and the PyInstaller entry point
├── tests/
│   ├── unit/
│   └── integration/
├── Dockerfile.build            # Linux package builder (fpm + PyInstaller)
├── mkdocs.yml
├── frontend/
│   ├── src/
│   │   ├── components/         # Shared UI components
│   │   ├── locales/            # i18n translations (en.json, es.json)
│   │   ├── pages/              # Route-level components
│   │   ├── api.ts              # API client
│   │   └── main.tsx            # App entry point
│   ├── public/
│   └── vite.config.ts
├── docs/                       # MkDocs source: the user documentation and the backend / API docs (this directory)
├── installer/
│   └── windows.iss             # Inno Setup script
├── .github/
│   └── workflows/
│       ├── docs.yml            # Deploy MkDocs to GitHub Pages
│       └── release.yml         # Build Linux packages + Windows installer
├── manage.py                   # Project management CLI (uv run cli …)
├── pyproject.toml
└── .env.example
```

---

## 4. Development Setup

### Clone and install

```bash
git clone https://github.com/your-org/camtrap-verify.git
cd camtrap-verify
uv sync --group dev        # installs Python deps + dev tools (mkdocs, pyinstaller…)
cd frontend && npm install # installs Node deps
cd ..
```

### Run backend + frontend together

```bash
uv run cli dev
```

This starts:
- Uvicorn on `http://localhost:8765` (hot-reload)
- Vite dev server on `http://localhost:5173`

Open `http://localhost:5173` in your browser.

### Run separately

```bash
# Backend only
uv run cli backend serve dev [--port 8765]

# Frontend only
uv run cli frontend dev [--port 5173]
```

### Debug mode (VSCode / debugpy)

```bash
uv run cli backend serve debug
# Attach to localhost:5678 from your IDE
```

### Skills of the libraries

FastAPI and Typer ship a skill for coding agents inside their package (`<package>/.agents/skills/<name>/SKILL.md`, with its references): the official guidance for writing code with them, in step with each version. `.claude/` is not versioned, so what is reproducible is the command that fills it:

```bash
uv run cli skills            # copies them into .claude/skills/, replacing an older copy
uv run cli skills --check    # copies nothing; fails if one is missing or out of date
uv run cli skills --force    # also replaces a skill of the same name that this command did not copy
```

It reads the libraries of the environment that runs it (`--venv PATH` for another), so the skills are those of the versions in `uv.lock`; it takes whichever skill any installed library ships, not a fixed list (Pydantic does not ship one yet); it skips, saying why, a skill that holds a link, has a name Windows cannot create or one that another skill has in other letters, or points out of the libraries folder; it replaces a copy by making the new one apart and swapping it in (the old one is put back if that fails, and if even that fails it is kept and its place said), a copy this command wrote that no library ships any more is reported (`--check` fails while one is left; nothing is deleted), a junction on Windows counts as a link, and every copy carries a marker (`.library-skill.json`) with its package and version, and a skill of the same name without it (yours, a link into your dotfiles, a file) is not replaced unless `--force`, and a link is never followed; and it never writes outside the project, nor through a link anywhere on the way to `.claude/skills` (`--check` included). `setup.sh` and `setup.ps1` run it after `uv sync`. Run it again after `uv sync` brings new versions. The code is `entrypoints/cli/library_skills.py`; `uvx library-skills` does the same but takes the uv workspace that contains the checkout as the project, which here is the parent folder, so it is not used.

### Tests

```bash
uv run cli backend test           # all tests
uv run cli backend test unit      # unit tests only
uv run cli backend test integration

uv run cli frontend lint          # oxlint

uv run mypy                       # the type checker, over what [tool.mypy] lists — run by CI too
```

**Types** (#197), as in wildintel-zooniverse and wildintel-uploader. CI runs `uv run mypy` over the modules listed in `[tool.mypy]` of `pyproject.toml`: Every part keeps to its types: `web`, `shared`, `entrypoints`, `manage.py` and every module. A module joins the list when mypy finds nothing in it: fix it first, then list it, one at a time. The code runs on Python 3.12 (the whole suite passes there) and is developed and released on 3.13, which is what mypy checks against.

**Who may use the API** (`web/access.py`, #156). The server listens on `127.0.0.1` only, and answers only requests whose `Host` is a name of this computer (`CAMTRAP_ALLOWED_HOSTS`, whatever the port): what stops a page of another site made to resolve to `127.0.0.1` (DNS rebinding). The packaged app (`web/app_entry.py`) also makes a token each time it starts and opens the browser at `/?token=…`: that first load gets an `HttpOnly`, `SameSite=Strict` cookie and goes on to the address without it, and from then on every `/api/…` but `/api/health` asks for the cookie (401, a problem of the kind `not-opened-by-the-app`, without it; the page then says it was not opened by the app). Every answer says `Cross-Origin-Resource-Policy: same-origin`. A cookie, not a header: the images and the downloads are links the page does not fetch itself. `uv run cli backend serve dev|prod|debug` start the server with no token (only the packaged app makes one), and the Vite proxy says `Host: localhost:8765`, so neither needs anything; the tests add `testserver`, TestClient's name (`tests/conftest.py`).

---

## 5. Configuration

All backend settings use the `CAMTRAP_` prefix and can be set via environment variables or `.env` files.

| Variable | Default | Description |
|---|---|---|
| `CAMTRAP_PORT` | `8765` | Backend API port |
| `CAMTRAP_LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL` |
| `CAMTRAP_CORS_ORIGINS` | `["http://localhost:5173",…]` | Allowed browser origins |
| `CAMTRAP_ALLOWED_HOSTS` | `["127.0.0.1","localhost","[::1]"]` | Names a request may say in its `Host` header (whatever the port); anything else gets a 400 |
| `CAMTRAP_APP_DIR` | `~/.config/camtrap_verify` | Session pointer and config storage |
| `CAMTRAP_DEFAULT_OUTPUT_DIR` | `~/Documents/camtrap_verify` | Default output directory |

**`.env` search order** (highest priority last):

1. `<binary dir>/.env` — next to the executable or `src/`
2. `~/.config/camtrap_verify/.env` — user config dir

Copy `.env.example` to either location and edit as needed.

> The frontend port is not an env variable — pass it to the CLI: `uv run cli dev --frontend-port 5173`

---

## 6. Building the Frontend

### Frontend build

```bash
uv run cli frontend build   # output → frontend/dist/
```

The production build is a static SPA. The packages bundle it in the executable, and the backend serves it at `/`. See [Building Installers and Packages](#7-building-installers-and-packages).

---

## 7. Building Installers and Packages

Use the `package` subcommand. Docker must be running for Linux packages.

```bash
# All the formats of this system (Linux: .deb, .rpm, .AppImage; Windows: .exe; macOS: .dmg)
uv run cli package build

# Specific format
uv run cli package build --format deb
uv run cli package build --format rpm
uv run cli package build --format windows   # only on Windows
uv run cli package build --format macos   # only on a Mac
uv run cli package build --format auto    # the one of this system

# Explicit version
uv run cli package build --version 1.2.3
```

Output goes to `dist/`.

### How the Windows build works

1. The frontend is built with `npm run build` → `frontend/dist/`.
2. PyInstaller bundles the backend with `--onefile`, embedding the frontend via `--add-data "frontend/dist:static"`.
3. The result is a single `.exe` that starts a local server and opens the browser automatically.
4. Inno Setup wraps the `.exe` in an installer (`installer/windows.iss`).

Two artefacts are produced:
- `camtrap-verify-backend-X.Y.Z-windows-x64.exe` — portable, no installation needed.
- `camtrap-verify-setup-X.Y.Z-windows-x64.exe` — installer with Start Menu shortcut and uninstaller.

### How the Linux build works

A multi-stage Docker build (`Dockerfile.build`) runs PyInstaller inside a container and then uses [fpm](https://fpm.readthedocs.io/) to produce `.deb` and `.rpm` packages. The binary installs to `/opt/camtrap-verify-backend/` with a wrapper script at `/usr/local/bin/camtrap-verify-backend`.

---

## 8. CI/CD — GitHub Actions

**A push or a merge to `development` runs nothing**, as in the other WildINTEL applications: tests, documentation
and packages are run by hand, from GitHub's **Actions** tab → the workflow → **Run workflow**, choosing the branch.

### `ci.yml` — Tests

Backend tests and type check (`uv run mypy`); frontend lint, tests and build. Runs on pushes and pull requests to `main`, and by hand:

```bash
gh workflow run ci.yml --ref development
```

### `docs.yml` — Documentation

Triggers on `v*` tags (publishes that version as `latest`), on pushes to `main` that change docs-related files
(publishes `main`), and on manual dispatch (on `development`, publishes `dev`).

Steps:
1. Install Python deps (`uv sync --group dev`).
2. Build MkDocs site (`mkdocs build`).
3. Deploy to **GitHub Pages**.

> Enable Pages in the repo settings: **Settings → Pages → Source: GitHub Actions**.

### `scheduled.yml` — Weekly dependency check

Runs every Monday (and on manual dispatch) against `development` with the **latest compatible dependencies**
(`uv sync --upgrade`, `npm update`): backend tests, frontend lint, tests and build. If anything fails it opens (or
comments on) an issue labelled `dependency-check`. Dependabot (`.github/dependabot.yml`) also proposes dependency,
GitHub Actions and Docker image updates against `development`.

> Scheduled workflows only run from the repository's default branch, so this file takes effect once it is on `main`.

### `release.yml` — Release

Triggers on `v*` tags (which must be on `main`) or manual dispatch. Pushing or merging to a branch does not build anything.

| Job | Runner | Output |
|---|---|---|
| `build-linux` | `ubuntu-latest` | `.deb`, `.rpm`, `.AppImage` via Docker |
| `build-windows` | `windows-latest` | portable `.exe` + Inno Setup installer |
| `build-macos` | `macos-15` | `.dmg` (Apple Silicon arm64) |
| `release` | `ubuntu-latest` | GitHub Release with all artefacts |

To publish a release:

```bash
git tag v1.0.0
git push origin v1.0.0
```

A manual run (no tag) publishes the `dev` pre-release instead of a versioned release:

```bash
gh workflow run release.yml --ref development
```

---

## 9. Backend API Reference

The backend exposes a REST API under `/api`. Interactive Swagger docs are available at `http://localhost:8765/docs` when running in development mode.

### Architecture

The backend is organised in modules with ports and adapters, like wildintel-uploader and wildintel-zooniverse.

| Folder | What it holds |
|---|---|
| `modules/<name>/domain/` | Records and rules, the module's contract (`…Service`) and its ports, in `ports.py`. No framework. |
| `modules/<name>/application/` | The use cases that implement the contract over the ports. |
| `modules/<name>/infrastructure/` | Adapters (files, images, Trapper, GitHub) and the request models (`api_schemas.py`). |
| `entrypoints/api/` | The routers. Each asks for a contract (`FromDishka[…]`); every route is a plain `def` (FastAPI runs it in its thread pool) and the container is synchronous, as in wildintel-uploader and wildintel-zooniverse, so the ports of the modules are plain methods too (the Trapper SDK and `httpx.Client` are synchronous). What a router needs before every route (`deps.require_candidates`) asks for the container through `inject_sync`. A test holds it. |
| `entrypoints/wiring/` | The only place that chooses each adapter. |
| `entrypoints/cli/` | What the commands of `manage.py` are made of: tools for who develops the app. |
| `shared/` | Errors, the `Tables` port of the session's CSV files, settings. |
| `web/` | The FastAPI app (`main.py`), who may use it (`access.py`) and the entry point of the packaged binary. |

A layer only looks inwards, and a module uses another only through its domain.
`tests/unit/app/test_architecture.py` checks it, including which modules each one may use.

**Between modules, where we want to get.** A module should know another only by its contract (`domain/ports.py` and `domain/shapes.py`):

1. Data and state are asked for through the port of the module that owns them. No other module reads or writes its files, by function or by name.
2. Vocabulary may be imported directly: constants and pure functions on values (tags, column names, path and URL helpers).
3. The `DEBT` list of the architecture test is empty.

Today `results` and `workflow` still reach into the decisions, the review log and the progress of `review`. The test lists those
imports (`DEBT`) and the vocabulary (`VOCABULARY`): adding one fails, and so does leaving listed one that is gone (issue #290).

### Modules

| Module | Responsibility | Routes |
|---|---|---|
| `sessions` | The active session, kept in its folder; export, import, relink | `/api/session`, `/api/state`, `/api/image` |
| `review` | What the reviewer sees and records | `/api/species`, `/api/decisions` |
| `workflow` | The actions that change what was decided (setup, rounds, pending, reopen) | `/api/setup`, `/api/decisions`, `/api/cross` |
| `results` | Detection histories, effort, occupancy, verified CamtrapDP | `/api/results`, `/api/open-folder` |
| `camtrapdp` | Reading and making Camtrap DP packages | `/api/convert`, `/api/fs/inspect` |
| `media` | Finding and drawing the photos, remote photos | `/api/proxy-image`, `/api/fs/check-images` |
| `files` | Folder picker and CSV columns | `/api/fs` |
| `multiclassifier` | Combining several classifiers | `/api/multiclassifier` |
| `trapper` | Packages from a Trapper server | `/api/trapper` |
| `updates` | Version and newer releases | `/api/version` |

Each module has a `README.md` with its contract.

### The API contract

Every JSON route declares its `response_model`, a schema of its module's `api_schemas.py`, made of `shared.answers.Answer`, and
answers with `response_model_exclude_unset=True` (#165), as in wildintel-uploader and wildintel-zooniverse: a key a route leaves out stays
out, and one it gives that its schema does not say yet is passed on as it is (`extra="allow"`), never dropped. A key a route may leave out
has `= None`, and **a schema never asks for more than the domain guarantees**: it asks for a key only if every answer the domain gives has it.
`tests/unit/app/test_api_contract.py` fails for a JSON route that does not answer with `exclude_unset`, for a schema that is not an `Answer`,
and for a route of the app that its tests do not reach.

**Exact answers** (#189), as in wildintel-uploader (#251): the schemas of the modules whose answers the app builds itself are made of `shared.answers.ExactAnswer`, which refuses a key it does not say (`extra="forbid"`), so a route that answers one key more is a 500 and a test fails; a key a route always answers is required and one it sometimes does has `= None`. They are the modules named in `EXACT_MODULES` of `test_api_contract.py`, which holds each of them to it and lists the rest. A module joins when it is looked at and **its data is built by the app**: what is read from a file written by another version, a CSV or another service can hold more than the schema says, and there a new key must not turn an answer into a 500 (that is what happened in wildintel-zooniverse #175), so it stays an `Answer`. The exact ones now: `camtrapdp`, `files`, `media`, `multiclassifier`, `results`, `trapper`, `updates` and `workflow`, and the answers of the routes that belong to no module (`entrypoints`: health and the log) (#189, #191, #193, #195). The ones left as an `Answer` on purpose are `sessions`, `backup`, `preferences` and the saved progress of `review`: they read what another version wrote. A route of an exact module has to be reached by a test that reads what it answers, or its `forbid` is never checked: that is why the CSV and Trapper routes got theirs in #193.

**What a route receives** is Pydantic's own (#173): a model of a request ignores a key it does not know and reads a value as its field says (`"3"` is a 3),
so that a client that sends one more key does not break, and the frontend sends what its types say. The exception is a body that **changes only what it
sends** — a partial update, which reads `model_dump(exclude_unset=True)` —: there an unknown key is refused, `model_config = ConfigDict(extra="forbid")`, as a typo
would answer "saved" and save nothing, and the strict types (`StrictBool`, `StrictInt`…) go where the value must not be converted. The model says why in its
docstring, as `PreferencesRequest` does. Making a model strict can break a client, so each one is a change of its own.

A schema says that its fields with a default are **always** in the answer with
`model_config = ConfigDict(json_schema_serialization_defaults_required=True)` (as `DeploymentOfSession` does in wildintel-uploader): the OpenAPI,
and the types made from it, then take them as required. It goes only on a schema whose route answers every one of them; a key a route may
leave out has `= None` and no option. No schema of this app uses it.

After changing a route
or a schema, write the OpenAPI document again and regenerate the frontend's types (tests and CI fail otherwise):

```bash
uv run cli frontend types      # frontend/openapi.json and frontend/src/api.generated.ts

# the same, by hand
(cd src && uv run python -m camtrap_verify.web.openapi)   # frontend/openapi.json
(cd frontend && npm run api:types)                                # frontend/src/api.generated.ts
```

`frontend/src/api.contract.ts` (#181), as in wildintel-uploader, says for each answer that `frontend/src/types.ts` types by hand that what the backend answers (`api.generated.ts`) can be used as that type: `npm run build` — and CI — stop compiling when a route changes what it answers, and the hand-written type or the route is the one to fix. Two things make the types differ on purpose. What the domain enumerates is a `Literal` in the schema (`phase`, `status`, `mode`, the decisions, the state of a job), so the OpenAPI says it as an `enum` and the union of `types.ts` is checked against it; a key that has no `Literal` is a `str`, and the frontend does not narrow it. An id or a date that a CSV gives is a `Scalar` for the backend (a site `7` comes back as the number `7`), and the page reads ids as text: `types.ts` has the type of what the backend sends (`FrameAnswer`, `DetectionEventAnswer`, …) and the type the page reads (`Frame`, `DetectionEvent`, …), and `api.ts` turns one into the other with `text()`, so a new route that answers an id does the same. The contract compares the first with the OpenAPI. A free record (`Document`) cannot be checked: its key is left out of the line, with the reason.

### The errors

Every error of the API is a problem detail (RFC 9457, `application/problem+json`), as in wildintel-uploader and wildintel-zooniverse. It is
all in `entrypoints/api/problems.py`, installed by `web/main.py` (`problems.install(app)`, and `responses=problems.RESPONSES` so that the
OpenAPI says every route can answer one). The people who read the answers are in `docs/errors.md`: one entry per kind.

- A use case refuses with `AppError(status, detail)`. If a page has to tell the error from the others, or a person will look it up, it is a
  subclass of its own (`NoSession`, `BackupRefused`, `TrapperCertificate`, in `shared/errors.py`) and `KINDS` gives that class its `Kind`
  (the nearest class of the error that is in it): its `slug`, which is the end of the `type` (`…/errors/#no-session`), and its `title`. An
  error of no class of its own is `about:blank`, titled as its status. As in wildintel-zooniverse and wildintel-uploader.
- FastAPI's own errors (a request that does not match its schema: each wrong field in `errors`, `detail` a sentence), the ones of
  `HTTPException` and what fails unforeseen (a 500 that says nothing of the error; the traceback goes to the log) are problems too, and so
  are the 400, the 401 and the 403 of `web/access.py`.
- A new kind needs: its class in `shared/errors.py`, its entry in `KINDS`, its entry in `docs/errors.md` (a test checks that the two agree).

---

## 10. Frontend Architecture

The frontend is a **React 19 SPA** built with Vite, TypeScript and TailwindCSS.

### Routing

```
/              → the welcome page, or what comes after it when the user turned it off (the preference `show_welcome`)
/welcome       → WelcomePage (logo, key points, continue / open / import / new session, recent sessions)
/setup         → SetupPage   (4-step wizard)
/species       → IndexPage   (species grid)
/gallery/:sp   → GalleryPage (image review for species :sp)
/results       → ResultsPage
```

### The shell

The header (`Navbar.tsx`), the footer (`Footer.tsx`), the title of a page (`PageBar.tsx`: `PageTitle`, `PAGE_CLASS`) and the path shown in the header (`Trail.tsx`: a page says where it is with `usePageTrail`) follow the other WildINTEL apps (wildintel-uploader, wildintel-zooniverse). The settings page (`SettingsPage.tsx`, sections General, Sources, Defaults, Config and Backup, in the style of the other apps') keeps what the `preferences` module keeps: `preferences.json` in the app's folder (`/api/preferences`; the welcome page, the log level, the folder of new sessions, the data folder of the local pickers, and the Trapper URL, user and certificate option — never the password). The parameters a new session starts from (the Defaults section) are preferences too, named as in a session's config (`gap_seconds`, `min_score`…) and checked against limits in `preferences/application/use_cases.py` (`RANGES`, `CHOICES`); the setup applies them (`utils/startingValues.ts`) only when there is no session to start from. A config is one of the files of the `preferences` module — `preferences.json` is the default, the others `configs/<id>.json`, the one in use named in `active_config.txt` — and `/api/preferences/configs` lists, creates, activates and downloads them (Config section, Expert mode only). The backup is the `backup` module (`/api/backup`: `GET` downloads, `POST /read` and `POST /restore` take the path of the file, as the session import does). It uses `preferences` and `sessions` through their domains only (`MAY_USE`): `preferences` says what travels (`portable`: what the user saved that is not a folder, never the defaults) and how it stands against what is here (`compare`, `restore`), `sessions` zips the review state of the recent list (`export_recent`) and puts a session back by the name of its folder (`restore_session`; `check_zip` before anything is written). A backup is a `.zip` of `manifest.json` (`format`, `version`: a newer one is refused), `settings.json` (required) and `sessions/<folder>.zip`, read once whole into memory (`infrastructure/zip_archive.py`; the limits are in `domain/records.py` and `make` applies the same ones, and leaves out a session that `check_zip` refuses (or that `export_recent` could not read), so a backup that is made is one that restores; what it leaves out and why (`unreadable`, `too_large`, `too_many`, `not_restorable`) is in the manifest (`left_out`) and in `plan`, which the panel asks for when the sessions are ticked, so that a session is never missing without the user having been told: the file at most 256 MiB, a session zip 64 MiB, 200 sessions, names unique also in other letters, a damaged member, whichever way it is packed (`BROKEN`: deflate, bzip2 and lzma each fail with another exception), and a file name that is not UTF-8 are an `AppError` 400 and never a 500), so that what `restore` checks is what it writes, whatever happens to the file meanwhile; `read` also gives each setting with its value, because a backup can name a Trapper server or turn the certificate check off, and a folder name must pass `is_folder_name` (nothing that leaves the output folder, nothing Windows cannot create). `restore` checks every session first, so a backup with one that is not valid changes nothing; after that a session that cannot be written is reported and the others still come back. The route puts a restored `log_level` to work (`logging_setup.apply_level`). A restored session is written apart and moved in (`transfer.restore_zip`; a session zip may hold at most 256 MiB opened, 5000 files, a config of 2 MiB, no file twice, and `check_zip` reads every file once, requires a config that the recent list can show (`_listable`: plain values and a list of species, or one bad config would make `/api/session/recent` fail for every session), has no file twice in other letters either and no more than `MAX_ENTRIES` entries, and opens the manifest as the app does (`MANIFEST_OPTIONS`), so a damaged one, or one the app could not open, is found before anything is written; `read` says it as `invalid`); with `replace` only its review state is swapped (`_swap_state`: name by name, undone if one fails, and if even the undo fails what is left of the old state stays in a `.replaced-*` folder whose place the error says), the rest of the folder stays, where its data and photos are on this computer (`LOCAL_KEYS`) stays, the outputs are marked stale, and a session of another `dataset_fingerprint` (also when only one side has one: the fingerprint is in `LOCAL_KEYS`, a replace never changes the dataset of a session), a folder that is not a session (`folder_state`: no config, a link) and the session that is open (compared by resolved path) are never replaced. `remember_restored` adds what came back to the recent list after the ones there, dropping the oldest of those when it is full. The page keeps the restore blocked while it has unsaved changes. The activity log is `shared/infrastructure/logging_setup.py`: console and a rotating file (`logs/camtrap-verify.log`, 5 MB × 5) at the saved level, which changes on the fly; `CAMTRAP_LOG_LEVEL` wins over it; `/api/log` downloads and clears the file. The packaged launcher (`web/app_entry.py`) starts the server with `log_config=None` so that uvicorn's loggers reach that file too; `manage.py` runs uvicorn with its own logging, so in development the file holds the application's lines but not uvicorn's. `entrypoints/wiring/preferences.py` gives the sessions and the Trapper imports the folder the user chose. Every text is in the four languages (`frontend/src/locales/`); `tools/anonymize_repo.py` replaces the project's links and name in the header and the footer.

### Key dependencies

| Package | Purpose |
|---|---|
| `react-router-dom` | Client-side routing |
| `i18next` / `react-i18next` | Internationalisation (en / es) |
| `yet-another-react-lightbox` | Fullscreen image lightbox |
| `tailwindcss` | Utility-first CSS |

### Adding a translation

Edit both `frontend/src/locales/en.json` and `frontend/src/locales/es.json`. Use `t('key')` in components and `useTranslation()` hook.

### API client

All HTTP calls go through `frontend/src/api.ts`. A failed answer is an `ApiError`: its `message` is the `detail` of the problem the API answered
(what the page shows), `problem` is the problem and `kind` the end of its `type` (`'trapper-certificate'`), which is what a page reads to tell one
error from another. The base URL is `/api` in production (same origin) and `http://localhost:8765/api` in development (configured in `vite.config.ts` via proxy).

---

## 11. Anonymized Snapshot for Double-Blind Review

--8<-- "anonymize-repo.md"

---

## 12. Contributing

1. Fork the repository and create a feature branch.
2. Install dependencies: `uv sync --group dev && cd frontend && npm install`.
3. Run `uv run cli dev` and verify your changes work end-to-end.
4. Run the backend tests: `uv run cli backend test`.
5. Run the frontend linter: `uv run cli frontend lint`.
6. Open a pull request against `development` (releases are merged from `development` into `main`).

See also [`CONTRIBUTING.md`](https://github.com/wildintelproject/camtrap-verify/blob/main/CONTRIBUTING.md), the
[Code of Conduct](https://github.com/wildintelproject/camtrap-verify/blob/main/CODE_OF_CONDUCT.md) and
[Maintenance and support](maintenance.md).

### Commit style

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add brightness control to lightbox
fix: correct auto-advance index after decision
docs: update configuration table
```

---

## 13. Releasing a New Version

CHANGELOG promotion is automated (`.github/scripts/promote_changelog.py`, run by
`release.yml` on a tag push) — there is no manual editing step before tagging.

### 1. Check `development` is release-ready

- CI is green on the latest `development` commit (run it by hand: `gh workflow run ci.yml --ref development`).
- `CHANGELOG.md`'s **Upcoming release** section on `development` accurately lists
  everything you want to ship — this is the exact content that gets promoted, so
  fix it up on `development` now if it's missing anything or needs wording changes.

### 2. Merge to `main`

```bash
git checkout main
git pull --ff-only
git merge development
git push origin main
```

### 3. Tag and push

```bash
git tag vX.Y.Z
git push origin vX.Y.Z
```

Tag the commit you have just pushed to `main`. Pushing a `v*` tag triggers the `release.yml` workflow
automatically, which stops before building if the tagged commit is not on `main`. It will:

- Build the Linux packages (`.deb`, `.rpm`, `.AppImage`) via Docker.
- Build the Windows packages (portable `.exe` + Inno Setup installer) via PyInstaller.
- Build the macOS package (`.dmg`, Apple Silicon arm64).
- Promote `CHANGELOG.md`'s **Upcoming release** section (read from `development`,
  not from the tag) into a new dated, versioned section, restoring **Upcoming
  release** empty, and commit that straight back to `development`.
- Fast-forward `main` to that commit. If `development` has received other commits
  since the tag, `main` is left as it is and the run shows a warning.
- Publish a GitHub Release with all artefacts attached and the promoted section as
  the release notes.

### 4. Verify

- The `release` job (and the three build jobs it depends on) finished successfully.
- The GitHub Release has all five artefacts attached (`.deb`, `.rpm`, `.AppImage`,
  `.exe`, `.dmg`).
- `development` received the automated `docs: promote Upcoming release to vX.Y.Z…`
  commit updating `CHANGELOG.md`.

### 5. Archive the release on Zenodo *(recommended)*

To get a DOI per release, enable the GitHub–Zenodo integration once for the repository (Zenodo → GitHub → toggle
the repository on). Every GitHub Release is then archived automatically with its own DOI; add the DOI to the release
notes and cite it together with the version.

### 6. Update the GitHub Release notes for past releases *(first time only)*

If you need to backfill release notes for releases published before the
`CHANGELOG.md` automation was set up, edit each release manually on GitHub and
paste the corresponding section from `CHANGELOG.md`.

---

## 14. Simulating a Random Subsample

`uv run cli simulate-random` tests, on a finished session, the claim that reviewing the same number of photos **at random** would leave most cells with a detection unresolved. It does not need the app to be running.

```bash
uv run cli simulate-random <session-folder> [--draws 1000] [--seed 42] [--output results.csv]
```

`<session-folder>` is the session directory (the one with `config.json`, `candidate_manifest.csv` and `decisions/`). The command prints a table and writes `random_subsample_simulation.csv` into the session folder (or to `--output`). The same `--seed` always gives the same result: each species has its own random stream derived from the seed and the species name, so a species' result does not depend on which others are in the session.

**What is simulated**

- **Photos reviewed** per species is the number of detection events inspected (inspecting an event means viewing its top-scoring photo). Each draw picks that many *candidate photos* of the species at random, without replacement.
- **Truth** is what was confirmed in the session. A draw *finds* a cell with a detection when it contains at least one photo of the confirmed detection event of that cell. Other true events in the same cell are unknown (the workflow stops at the first confirmation), so the figure is, if anything, a lower bound for random sampling.
- Cells with no detection cannot be found by chance, so only detection cells are compared. The targeted workflow finds 100 % of them by construction.

**Output columns:** `species`, `candidate_photos`, `photos_reviewed`, `cells_with_detection`, `targeted_found`, `targeted_found_pct`, `random_found_mean`, `random_found_min`, `random_found_max`, `random_found_pct_mean`, `random_found_pct_min`, `random_found_pct_max`, `draws`, `seed`, with a final `TOTAL` row (the per-draw total is summed over species before taking the minimum and maximum). The result depends on how much was reviewed: the smaller the fraction of candidate photos inspected, the fewer detection cells a random sample finds.

The logic is in `src/camtrap_verify/modules/results/domain/random_subsample.py` and is unit-tested with small fixtures (`tests/unit/results/test_random_subsample.py`). An example that builds a small session from `examples/camtrap_dp` (with an automatic stand-in reviewer, since there is no real one) and runs the simulation is in `examples/simulate_random_example.py`.
