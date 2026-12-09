"""Tests for the models: HTML stripping and the output-format vocabulary."""

from __future__ import annotations

from hn.models import Comment, Item, OutputFormat, User, strip_html


def test_strip_html_passthrough_and_paragraphs():
    assert strip_html(None) is None
    assert strip_html("<p>a</p><p>b</p>") == "a\n\nb"
    assert strip_html("<p>x &amp; y</p>") == "x & y"
    assert strip_html("  <i>trim</i>  ") == "trim"


def test_item_stripped_leaves_original_untouched():
    item = Item(id=1, title="<b>Hi</b>", text="<p>x</p>")
    stripped = item.stripped()
    assert stripped.title == "Hi"
    assert stripped.text == "x"
    assert item.title == "<b>Hi</b>"


def test_user_stripped():
    user = User(id="pg", about="<p>bio &amp; more</p>")
    assert user.stripped().about == "bio & more"


def test_comment_stripped_recurses():
    node = Comment(id=2, text="<p>a</p>", replies=[Comment(id=3, text="<p>b</p>")])
    stripped = node.stripped()
    assert stripped.text == "a"
    assert stripped.replies[0].text == "b"


def test_output_format_values():
    assert {f.value for f in OutputFormat} == {"table", "json", "markdown", "text"}


def test_serialization_omits_null_fields():
    dumped = Item(id=1, type="story", title="t").model_dump(mode="json")
    assert dumped == {
        "id": 1,
        "type": "story",
        "title": "t",
        "hn_url": "https://news.ycombinator.com/item?id=1",
    }
