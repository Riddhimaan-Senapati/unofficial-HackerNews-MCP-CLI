"""Tests that the source skills carry the frontmatter the skills CLI needs."""

from pathlib import Path

ROOT = Path(__file__).parents[1]
SOURCE_SKILLS = ("hackernews", "install-hackernews")


def test_source_skills_have_required_frontmatter():
    for skill_name in SOURCE_SKILLS:
        content = (ROOT / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = content.split("---", 2)[1]
        assert f"name: {skill_name}" in frontmatter
        assert "description:" in frontmatter
