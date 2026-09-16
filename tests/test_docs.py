from pathlib import Path

ROOT = Path(__file__).parents[1]
INSTALL_DOCS = (
    "README.md",
    "CONTRIBUTING.md",
    "RELEASING.md",
    "AGENTS.md",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    "skills/hackernews/SKILL.md",
    "skills/install-hackernews/SKILL.md",
)
SOURCE_SKILLS = ("hackernews", "install-hackernews")
ENVIRONMENT_BYPASSES = (
    "pip install",
    "pip show",
    "pipx install",
    "conda install",
)


def test_install_guidance_uses_uv_isolation():
    for relative_path in INSTALL_DOCS:
        content = (ROOT / relative_path).read_text(encoding="utf-8").lower()
        for command in ENVIRONMENT_BYPASSES:
            assert command not in content, f"{relative_path} contains {command!r}"


def test_source_skills_have_required_frontmatter():
    for skill_name in SOURCE_SKILLS:
        content = (ROOT / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = content.split("---", 2)[1]
        assert f"name: {skill_name}" in frontmatter
        assert "description:" in frontmatter
