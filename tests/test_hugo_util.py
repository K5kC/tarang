"""Unit tests for hugo_util.change_front_matter."""

import frontmatter

from obsidian_se_hugo.hugo_util import change_front_matter


def test_hugo_title_overrides_title_and_is_stripped() -> None:
    """hugo_title should win over title and not leak into the rendered frontmatter."""
    post = frontmatter.Post(
        "body",
        title="Hashtable Data Structure DS Index",
        hugo_title="Hash Table",
        published=True,
    )

    change_front_matter(post, set(), "dummy.md", {})

    assert post.metadata["title"] == "Hash Table"
    assert "hugo_title" not in post.metadata


def test_title_unchanged_when_no_hugo_title() -> None:
    """Without hugo_title, the original title passes through untouched."""
    post = frontmatter.Post("body", title="Linked List", published=True)

    change_front_matter(post, set(), "dummy.md", {})

    assert post.metadata["title"] == "Linked List"
