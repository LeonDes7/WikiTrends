# WikiTrends roadmap

V2 is live. The [publication workflow](docs/runbooks/automatic-publication.md)
is enabled. The priority is reliable operation of the existing site.

## Operations

- Record the first scheduled publication of changed data against its run,
  snapshot, Pages deployment and live archive. A no-change run is separate evidence.
- Follow [Spec 12](.kiro/specs/12-operations-production-migration/tasks.md) for
  recovery drills and retention. V1 retirement requires four successful weekly
  runs and owner sign-off. Keep historical releases until explicitly authorized.

## Open methodology question

Evaluate titles sharing one Wikipedia page ID before proposing deduplication.
The [current ranking method](METHODOLOGY.md#ranking-and-history) keeps these
titles separate. Any change needs historical impact analysis and review.

See the [engineering archive](docs/archive/README.md) for completed work.
