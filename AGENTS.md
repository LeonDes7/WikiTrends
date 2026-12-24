# AGENTS.md

Instructions for AI coding assistants (Kiro, OpenAI Codex, others) and human contributors.
This file and the documents it links are the shared source of truth; tool-specific folders
(`.kiro/`) only point here.

## Project

WikiTrends: an open-source, static-first analytics site for Wikipedia pageviews. A daily GitHub
Actions pipeline (Python + DuckDB + dbt + Parquet) precomputes everything; an Astro/React site on
Cloudflare Pages (`*.pages.dev`) serves static files. Lake snapshots live in GitHub Releases.
No backend server, no accounts, $0/month.

Current status: **Specs 01-02 implemented (02 pending live validation). Spec 03 next.**
v1 scope and the 6-spec plan are in `ROADMAP.md`. `docs/archive/` is reference only, never a requirement.
Workflow schedules stay disabled until the owner approves them; owner decisions D-S1 (Actions
minutes), D-S2 (User-Agent contact) and D-S3 (snapshot location) are open.

**Standing approval (owner, 2026-12-24):** agents may proceed without asking, including starting
specs, committing, pushing, creating repositories and deploying to free tiers, and report what
they did afterwards. Still never, without asking first:

- spend money, enter billing information or enable a paid plan (target remains $0/month);
- publish personal data (e.g. the owner's personal e-mail in commit metadata);
- delete, force-push or overwrite anything the agent did not create;
- continue when something unexpected appears (wrong account or target, a charge, a policy warning).

## Read before working

| Topic                                           | File                                                      |
| ----------------------------------------------- | --------------------------------------------------------- |
| Product vision, UX rules, required caveats      | `docs/guidelines/product.md`                              |
| Data sources and verified behavior              | `DATA_SOURCES.md`                                         |
| Data, licensing, API etiquette, privacy rules   | `docs/guidelines/data-policy.md`                          |
| Architecture, decisions, owner requirements A–E | `ARCHITECTURE.md`                                         |
| Code conventions, testing, definition of done   | `docs/guidelines/conventions.md`                          |
| Storage, retention, recovery                    | `docs/storage-lifecycle.md`, `docs/runbooks/snapshots.md` |
| Measured results (only real measurements)       | `docs/benchmarks/README.md`                               |
| Phases and spec catalog                         | `ROADMAP.md`                                              |
| Specs (requirements, design, tasks)             | `.kiro/specs/NN-name/`                                    |
| Phase 0 research and decisions                  | `docs/phase-0/PHASE_0_REPORT.md`                          |

## Hard rules

1. Never fabricate or fill statistics. Missing is not zero. Benchmarks report real measurements.
2. All Wikimedia HTTP traffic goes through the project's rate-limited client with a compliant
   User-Agent. Tests never call Wikimedia or GitHub; use `pipeline/tests/fakes/`.
3. Never commit secrets. Never add paid infrastructure or paid/LLM APIs without owner approval.
4. Do not copy Wikipedia article text (CC BY-SA) into the product.
5. Never overwrite a valid published dataset with unvalidated output: publish through
   `SnapshotStore.publish` (atomic) after the data-quality gate.
6. Follow the spec's tasks in order; update the spec if reality differs, and say so.
7. Every new dependency needs a one-line purpose in the PR description.

## Environment

- Python 3.12 via `uv` in `pipeline/`; Node 24 + pnpm 12 (Corepack) in `web/`.
- WSL2 is the preferred dev environment; native Windows must keep working (CI runs Python tests
  on both). Avoid Bash-only or Make-based tooling.
- On Windows PowerShell 5, do not write files with `Set-Content -Encoding utf8` (it adds a BOM
  that breaks TOML/YAML parsers).

## Commands

```
# pipeline/
uv sync
uv run wikitrends --help
uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy
uv run pytest                      # all tests incl. dbt integration
uv run pytest -m "not dbt"         # fast subset

# web/
pnpm install
pnpm check && pnpm lint && pnpm format:check && pnpm test && pnpm build

# repository root
uv --project pipeline run pre-commit run --all-files
```
