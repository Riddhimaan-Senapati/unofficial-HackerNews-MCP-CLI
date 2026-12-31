"""Tests for the models: HTML stripping and serialization."""

from __future__ import annotations

import pytest

from hn.models import Comment, Item, User, strip_html


def test_strip_html_passthrough_and_paragraphs():
    assert strip_html(None) is None
    assert strip_html("<p>a</p><p>b</p>") == "a\n\nb"
    assert strip_html("<p>x &amp; y</p>") == "x & y"
    assert strip_html("  <i>trim</i>  ") == "trim"


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        (
            'see <a href="https:&#x2F;&#x2F;example.com&#x2F;a&#x2F;long?x=1&amp;y=2#L1" '
            'rel="nofollow">https:&#x2F;&#x2F;example.com&#x2F;a&#x2F;lo...</a> <i>now</i>',
            "see https://example.com/a/long?x=1&y=2#L1 now",
        ),
        (
            '<a href="https:&#x2F;&#x2F;a.com&#x2F;one">https:&#x2F;&#x2F;a.com&#x2F;o...</a> '
            '<a href="https:&#x2F;&#x2F;b.com&#x2F;two">https:&#x2F;&#x2F;b.com&#x2F;t...</a>',
            "https://a.com/one https://b.com/two",
        ),
        ('<a href="https:&#x2F;&#x2F;a.com">https:&#x2F;&#x2F;a.com</a>', "https://a.com"),
        ('<a href="https:&#x2F;&#x2F;a.com">read on...</a>', "read on..."),
    ],
    ids=["shortened", "two-links", "already-full", "other-text"],
)
def test_strip_html_restores_shortened_links(html: str, expected: str):
    assert strip_html(html) == expected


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


def test_serialization_omits_null_fields():
    dumped = Item(id=1, type="story", title="t").model_dump(mode="json")
    assert dumped == {
        "id": 1,
        "type": "story",
        "title": "t",
        "hn_url": "https://news.ycombinator.com/item?id=1",
    }
