<div align="center">

```
        _ _                  _
 __ __ _(_) |_____ ____ __  ___| |_
 \ V  V / | / / (_-< '_ \/ _ \  _|
  \_/\_/|_|_\_\_/__/ .__/\___/\__|
                   |_|
```
 
# `wikispot` &nbsp;·&nbsp; `>_ trace`

**Six degrees of Wikipedia, in a single hop of the imagination.**

Type two article titles. Watch a bidirectional breadth‑first search sprint through
millions of wikilinks and hand you back the *shortest* chain that connects them —
rendered as a glowing, `traceroute`‑style hop list on a CRT‑green terminal.

<br>

![Django](https://img.shields.io/badge/Django-6.1-092E20?style=for-the-badge&logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![uv](https://img.shields.io/badge/uv-managed-DE5FE9?style=for-the-badge&logo=astral&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)

</div>

---

## `~$ whatis wikispot`

> `Philosophy` → `Formal system` → `Mathematics` → ... → `Kevin Bacon`

**wikispot** answers one deceptively simple question:

> *What is the shortest path of "click this blue link" hops between **any** two Wikipedia articles?*

Under the hood it treats the entire English Wikipedia as a giant directed graph —
**pages are nodes, wikilinks are edges** — and finds the tightest route between your
two endpoints. No 2.3 GB of RAM, no external graph database, no fuss: just Django, a
tuned SQLite file, and a clever search that meets in the middle.

---

## `~$ ./features --list`

| | |
|---|---|
| **Bidirectional BFS** | Searches forward from the start *and* backward from the goal, meeting in the middle. Explores dramatically fewer nodes than naïve BFS on a graph this size. |
| **Meets the metal** | Edges are walked straight through the M2M join table with `.iterator()`, chunked under SQLite's parameter limit — no ORM row‑by‑row tax on hub pages with massive fan‑out. |
| **Instant autocomplete** | Prefix search backed by a `GLOB`‑powered index (not `LIKE`), so typing feels instant even across every title in Wikipedia. |
| **Zero‑JS‑framework UI** | One self‑contained template. Vanilla combobox, keyboard nav, `AbortController`‑cancelled fetches. |
| **The vibe** | Phosphor‑green terminal, blinking cursor, live Matrix digital rain, CRT scanlines, and results served as a `traceroute` hop list. `exit 0`. |
| **Reduced‑motion aware** | Respects `prefers-reduced-motion` — the rain freezes to a single frame, animations bow out. |
| **Ships in a box** | Dockerized dev + prod stacks, Caddy reverse proxy with automatic HTTPS. |

---

## `~$ cat architecture.txt`

```
        ┌──────────────────────────────────────────────────────────┐
        │                        BROWSER                            │
        │   phosphor terminal · matrix rain · combobox autocomplete │
        └───────────────┬───────────────────────┬──────────────────┘
                        │ GET /api/pages/?q=     │ GET /?from_id&to_id
                        ▼                        ▼
        ┌──────────────────────────────────────────────────────────┐
        │                      CADDY  (TLS, gzip)                   │
        │            /static/* served direct · else ↓ proxy         │
        └───────────────────────────┬──────────────────────────────┘
                                    ▼
        ┌──────────────────────────────────────────────────────────┐
        │                  DJANGO  (gunicorn ×3)                    │
        │                                                          │
        │   autocomplete()  ──►  Page.objects (GLOB prefix index)  │
        │   search()        ──►  shortest_path()  ◄─ bi‑dir BFS    │
        └───────────────────────────┬──────────────────────────────┘
                                    ▼
        ┌──────────────────────────────────────────────────────────┐
        │            SQLite (WAL · 6 GiB cache · read‑tuned)        │
        │        Page  ⇄  Page.links (M2M edge / through table)     │
        └──────────────────────────────────────────────────────────┘
```

### The cast

| File | Role |
|------|------|
| `finder/models.py` | The whole data model: a `Page` with a self‑referential, **asymmetric** M2M `links`. |
| `finder/utils.py` | `shortest_path()` — bidirectional BFS that always expands the smaller frontier. |
| `finder/views.py` | `autocomplete()` (typeahead) + `search()` (resolve endpoints, trace, render). |
| `finder/templates/finder/search.html` | The entire front end — CSS, Matrix rain, and combobox logic in one file. |
| `finder/management/commands/load.py` | Streams a wikilink parquet into SQLite, batch by batch. |
| `config/settings.py` | Django config + per‑connection SQLite `PRAGMA` tuning for read‑heavy serving. |
| `docker/` | Dev & prod compose stacks, `Dockerfile`, and the `Caddyfile`. |

---

## `~$ sudo make it-run`

### 0 · Prerequisites

- [**uv**](https://docs.astral.sh/uv/) (Python 3.13 is pinned via `.python-version`)
- A **wikilink dataset** as parquet with columns:
  `page_id_from`, `page_title_from`, `page_id_to`, `page_title_to`
  → dropped at `data/wikilink.parquet`

### 1 · Install & migrate

```bash
uv sync                       # resolve the locked environment
uv run python manage.py migrate
```

### 2 · Load the graph 🌐

```bash
# Streams the parquet in 50k‑row batches, enables WAL, and runs ANALYZE.
uv run python manage.py load
# ...or point at a custom file / batch size:
uv run python manage.py load --path data/wikilink.parquet --batch-size 100000
```

> ⏳ This is a one‑time bulk load of a read‑only dataset. Grab a coffee — it's
> deduplicating pages and writing millions of edges straight into the through table.

### 3 · Trace!

```bash
uv run python manage.py runserver
```

Open **http://127.0.0.1:8000**, type a `from` and a `to`, and hit **`>_ run trace`**.

---

## `~$ docker compose up` 🐳

<details>
<summary><b>Development stack</b> — runserver + autoreload + Caddy</summary>

```bash
export DOCKER_UID=$(id -u) DOCKER_GID=$(id -g)
docker compose -f docker/docker-compose.dev.yaml up --build
```
Source dirs are bind‑mounted for live reload; visit **https://localhost**.
</details>

<details>
<summary><b>Production stack</b> — gunicorn + Caddy + automatic HTTPS</summary>

```bash
cp docker/.env.example docker/.env
# edit docker/.env: set DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, SITE_ADDRESS
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"

./docker/deploy.sh
```
Point `SITE_ADDRESS` at a real domain and Caddy provisions a Let's Encrypt cert
automatically. `db.sqlite3` is bind‑mounted read‑from‑disk; WAL sidecars live on a
writable `tmpfs`. `deploy.sh` sets `DOCKER_UID`/`DOCKER_GID` and creates/fixes
ownership of `db.sqlite3` so it stays writable by the container user — run it
again for every redeploy instead of calling `docker compose` directly.
</details>

---

## `~$ man internals`

<details>
<summary><b>Why bidirectional BFS?</b></summary>

A single‑sided BFS on a graph the size of Wikipedia explodes: the frontier grows
roughly exponentially with distance. By searching **from both ends at once** and
always expanding whichever frontier is smaller, wikispot keeps both wavefronts tiny
and stops the instant they touch (`meeting_node`). The path is then stitched together
from two parent maps — forward from the start, backward from the goal.
</details>

<details>
<summary><b>Why <code>GLOB</code> instead of <code>LIKE</code> for autocomplete?</b></summary>

On SQLite, a case‑insensitive `LIKE 'foo%'` can't use the `page_title` index and
degrades into a full table scan. `GLOB` (case‑sensitive) **does** use the index, so
the query capitalizes the first letter to match Wikipedia's title convention and
searches with `startswith`. Fast typeahead, no scan.
</details>

<details>
<summary><b>Why is SQLite tuned like that?</b></summary>

The app is **read‑only after the initial load**, so `config/settings.py` wires up a
`connection_created` signal that sets a generous per‑connection page cache
(`cache_size = -6000000`, ~6 GiB, reclaimable by the OS) and routes temp b‑trees to
RAM (`temp_store = MEMORY`). `journal_mode = WAL` is set once during the bulk load so
reads and the occasional write coexist gracefully.
</details>

<details>
<summary><b>Why bypass the M2M manager on load?</b></summary>

Django's M2M manager is lovely and *far* too slow at this scale. The loader writes
edges directly into `Page.links.through` with `bulk_create(..., ignore_conflicts=True)`,
pages‑before‑links (SQLite enforces foreign keys), streaming the parquet in a single
pass so it never has to hold the whole file — or a global id→title map — in memory.
</details>

---

## `~$ ls tech/`

```
Backend    Django 6.1 · Python 3.13 · gunicorn
Data       SQLite (WAL, read‑tuned) · PyArrow / Polars for parquet
Frontend   Vanilla JS · <canvas> Matrix rain · JetBrains Mono · zero build step
Infra      Docker Compose · Caddy 2 (TLS + gzip)
Tooling    uv (locked, reproducible env)
```

---

<div align="center">

```
[ ok ] loaded wikilink graph
[ ok ] bidirectional BFS engine online
[ >> ] awaiting two endpoints_
```

**Now go find out how few clicks separate `Banana` from `Existentialism`.**

*Made with `phosphor-green` and a healthy disrespect for the "you can't get there from here" theorem.*

</div>
