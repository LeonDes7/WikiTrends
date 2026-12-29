# Contributing

Thanks for helping. Read [AGENTS.md](AGENTS.md) first; it links the product, data-policy and
engineering conventions that apply to every change, including the hard rule that statistics are
never fabricated.

## Prerequisites

| Tool | Version | Install |
|---|---|---|
| Git | any recent | |
| uv | ≥ 0.12 | https://docs.astral.sh/uv/ (installs Python 3.12 for you) |
| Node.js | 24 LTS | https://nodejs.org or `nvm install 24` |
| pnpm | 12.x via Corepack | `corepack enable` (bundled with Node) |

## Setup

WSL2 (Ubuntu) is the preferred environment and matches CI. Native Windows is supported. The
commands below are the same in bash and PowerShell.

```bash
git clone https://github.com/<owner>/wikitrends.git
cd wikitrends

# Python pipeline
cd pipeline
uv sync                     # creates .venv with Python 3.12 and locked dependencies
uv run wikitrends --help
uv run pytest               # unit, contract and dbt integration tests; no network needed
cd ..

# Web
cd web
corepack enable             # once per machine (on Windows, run the terminal as admin once,
                            # or use `corepack pnpm <command>` instead of `pnpm`)
pnpm install
pnpm test && pnpm check && pnpm build
cd ..

# Git hooks (ruff, actionlint, gitleaks, hygiene)
uv --project pipeline run pre-commit install
```

WSL2 tip: clone inside the Linux filesystem (`~/src/wikitrends`), not under `/mnt/c`, for much
faster file access.

## Everyday commands

| Task | Command (from the directory shown) |
|---|---|
| Lint / format Python | `pipeline/`: `uv run ruff check src tests` · `uv run ruff format src tests` |
| Type-check | `pipeline/`: `uv run mypy` |
| Fast tests (no dbt) | `pipeline/`: `uv run pytest -m "not dbt"` |
| dbt tests only | `pipeline/`: `uv run pytest -m dbt` |
| Snapshot benchmark | `pipeline/`: `uv run python benchmarks/bench_snapshots.py` |
| Web checks | `web/`: `pnpm check` · `pnpm lint` · `pnpm format:check` · `pnpm test` |
| Dev server | `web/`: `pnpm dev` |
| All hooks | repo root: `uv --project pipeline run pre-commit run --all-files` |

## Configuration

Check `config/v2.yaml` for weekly settings and `config/pipeline.yaml` for shared settings. Override any key with `WIKITRENDS_<SECTION>__<KEY>`, for
example:

```bash
export WIKITRENDS_USER_AGENT__CONTACT=https://github.com/<owner>/wikitrends
```

Copy `.env.example` to `.env` for local values. Never commit `.env` or any token.

## Workflow

1. Branch from current main. Check the [roadmap](ROADMAP.md) and any relevant
   active spec. Update the design if reality differs and explain why in the PR.
2. Use Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`).
3. Tests must not call Wikimedia or GitHub. Use the fakes in `pipeline/tests/fakes/` and recorded
   fixtures. Live smoke tests are opt-in: `uv run pytest -m live`.
4. Explain the purpose of any new dependency in the PR description.
5. Update `CHANGELOG.md` for user-visible changes and the relevant docs (data dictionary,
   methodology, architecture).
