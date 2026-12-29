"""Title normalization uses the project's siteinfo case rule."""

from collections.abc import Iterable
from unicodedata import normalize
from urllib.parse import quote


def title_key(project: str, raw: str, case_rule: str) -> str:
    title = normalize("NFC", raw.replace(" ", "_"))
    if case_rule == "case-sensitive":
        return title
    if case_rule != "first-letter":
        raise ValueError(f"unsupported case rule for {project}")
    upper = title[:1].upper()
    return normalize("NFC", upper + title[1:]) if len(upper) == 1 else title


def encode_path_title(raw: str) -> str:
    return quote(raw, safe="")


def is_main_namespace(title: str, namespaces: Iterable[str]) -> bool:
    prefix, sep, _ = title.partition(":")
    return not sep or prefix.replace("_", " ").strip().casefold() not in {
        ns.replace("_", " ").strip().casefold() for ns in namespaces if ns
    }
