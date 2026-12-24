import hashlib
import json

from wikitrends.sources import contracts as c


def test_fingerprints() -> None:
    for model, expected in EXPECTED.items():
        schema = json.dumps(model.model_json_schema(), sort_keys=True)
        assert hashlib.sha256(schema.encode()).hexdigest() == expected


EXPECTED = {
    c.SourceRecord: "e93ecbb0827b39551b324d10feed53da9149e224975a06ff0098fd515aec8b72",
    c.ExtractRow: "c7aaf63a3f562cc7297552098618d7c9c4d49624aaa3dc1b4190a32e436aca4b",
    c.DumpProvenance: "cf90fb24bec69a7d844b2a85d43c9fc750bc3eeefa63385e20f23171f401d0b0",
    c.History: "8c26eb5acf2949962031d16a474aba054a6f2f95fe14d93067b28ac8cff26f49",
    c.Aggregate: "a6d5cad4ae1f14308b9f8e2b4572e75d4a8edcb166e9400cff18efc3f956d910",
    c.Top: "2e1588bc0a9245f99566962be3f242d40b57ffd24aab053ee04003663105bea0",
    c.ActionResponse: "26c0f99a57e022b3e70865668c03e5c08ca5bdfc987a2ff65924e7272987d346",
    c.Entities: "bc6b57f3f2e33fd575477f37d3541e532db0c6ee12a984ef2de07c97d1a18922",
    c.SiteInfo: "f6c13e47cf9ba4a8e10464961259edec13137fc7c42a44437565363968dced45",
}
