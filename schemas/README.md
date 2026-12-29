# Website contracts

The four schemas describe the JSON under `data/v1/`. From `pipeline/`, run
`uv run python -m wikitrends.export.contracts` after editing the Pydantic models.
The fingerprint test checks the generated text against every committed schema.
