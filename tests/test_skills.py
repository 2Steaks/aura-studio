"""Skills must follow the Agent Skills spec (agentskills.io/specification)
and include the sections the project handoff requires."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILLS = sorted(p for p in (ROOT / "skills").iterdir() if (p / "SKILL.md").exists())
REQUIRED_SECTIONS = [
    "Purpose", "Responsibilities", "Required knowledge", "Inputs and outputs",
    "Workflow", "Tools and dependencies", "Quality gates", "Examples",
    "Evaluation criteria", "Delegation guidance",
]
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def parse(path: Path):
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert m, f"{path}: missing YAML frontmatter"
    return yaml.safe_load(m.group(1)), m.group(2)


def test_phase1_skills_present():
    assert {p.name for p in SKILLS} >= {"soundscape-director", "environment-designer", "composition-arranger"}


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_frontmatter(skill):
    fm, _ = parse(skill / "SKILL.md")
    assert fm["name"] == skill.name
    assert NAME_RE.match(fm["name"]) and len(fm["name"]) <= 64
    assert 0 < len(fm["description"]) <= 1024
    assert "Use when" in fm["description"], "description must say when to use it"


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_body(skill):
    _, body = parse(skill / "SKILL.md")
    headings = re.findall(r"^## (.+)$", body, re.M)
    for s in REQUIRED_SECTIONS:
        assert s in headings, f"{skill.name}: missing section '{s}'"
    assert len(body.splitlines()) < 500, "spec: keep SKILL.md under 500 lines"


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_references_resolve(skill):
    _, body = parse(skill / "SKILL.md")
    for ref in re.findall(r"\]\(((?:references|\.\./)[^)#]+)\)", body):
        assert (skill / ref).resolve().exists(), f"{skill.name}: broken link {ref}"
