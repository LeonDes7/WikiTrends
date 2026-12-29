import re
import unicodedata


def assign_slugs(existing: dict[str, str], topics: dict[str, str]) -> dict[str, str]:
    result = existing.copy()
    used = set(result.values())
    for qid in sorted(topics.keys() - existing.keys()):
        text = unicodedata.normalize("NFKD", topics[qid]).encode("ascii", "ignore").decode()
        base = re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")[:100].rstrip("-") or qid.lower()
        slug = base
        while slug in used or re.fullmatch("con|prn|aux|nul|com[1-9]|lpt[1-9]", slug):
            slug += "-" + qid.lower()
        result[qid] = slug
        used.add(slug)
    return result
