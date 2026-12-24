import pytest

from wikitrends.sources.titles import is_main_namespace, title_key


def test_namespace() -> None:
    assert not is_main_namespace("用户:张", ["用户"])
    assert not is_main_namespace("user_talk:X", ["User talk"])
    assert is_main_namespace("Star Trek: Voyager", ["User"])
    assert is_main_namespace("Example", ["User"])
    assert title_key("en.wikipedia", "e\u0301 x", "first-letter") == "É_x"
    with pytest.raises(ValueError):
        title_key("en.wikipedia", "x", "bad")
