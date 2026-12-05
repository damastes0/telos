import re
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import dump_yaml, load_yaml, InTempDir
from telos.agents import Agents
from telos.cli import update
from telos import telos as telos_module
from telos.task import TYPES
from telos.config import CONFIG_PATH
from telos.telos import SKILLS_DIR, TEMPLATES, TEMPLATES_DIR, Telos


def definition(text, term):
    """The `- `<term>` - ...` bullet with its indented lines, or None."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(f"- `<{term}>` - ")), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and (lines[end] == "" or lines[end].startswith(" ")):
        end += 1
    return "\n".join(lines[start:end]).rstrip()


def prose(text):
    """`text` without its front matter and fenced blocks."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    return re.sub(r"^ *```.*?^ *```", "", text, flags=re.S | re.M)


def long_sentences(text, limit=20):
    """Sentences of `text` with more than `limit` words.

    A code span counts as one word.
    A sentence ends at `.`, `?`, `!` or `:` before a space, or at the end of a line.
    """
    text = prose(text)
    text = re.sub(r"`[^`\n]*`", "CODE", text)
    found = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-#]+|\d+\.)\s+", "", line)
        for sentence in re.split(r"(?<=[.?!:])\s+", line):
            if len(sentence.split()) > limit:
                found.append(sentence)
    return found


class TestUpdate(InTempDir):
    def test_every_skill_template_renders_into_claude_skills(self):
        templates = Path(TEMPLATES_DIR, "skills")
        names = [p.parent.name for p in templates.glob("*/SKILL.md.j2")]
        assert names
        Telos().update()
        for name in names:
            assert Path(SKILLS_DIR, name, "SKILL.md").exists()
        assert not Path("skills").exists()

    def test_templates_are_found_inside_the_package(self):
        package_dir = Path(telos_module.__file__).parent
        assert Path(TEMPLATES_DIR) == package_dir / "templates"
        assert TEMPLATES.get_template("skills/telos-run/SKILL.md.j2").filename.startswith(str(package_dir))

    def test_update_writes_skills(self):
        assert Telos().update() == 0
        assert Path(SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(SKILLS_DIR, "telos-propose", "SKILL.md").exists()
        assert Path(SKILLS_DIR, "telos-run", "SKILL.md").exists()

    def test_rendered_skills_are_self_contained(self):
        Telos().update()
        for path in Path(SKILLS_DIR).glob("telos-*/**/*.md"):
            text = path.read_text()
            assert "{%" not in text and "{{" not in text, path

    def test_shared_definitions_are_imported_not_copied(self):
        shared = Path(TEMPLATES_DIR, "skills", "definitions.md").read_text()
        terms = [line.split("`")[1].strip("<>") for line in shared.splitlines() if line.startswith("- `<")]
        assert terms
        for path in Path(TEMPLATES_DIR, "skills").glob("**/*.md.j2"):
            text = path.read_text()
            for term in terms:
                assert definition(text, term) is None, (path.name, term)
            assert "# Blocked: <short title>" not in text, path

    def test_definitions_sections_only_call_macros(self):
        for path in Path(TEMPLATES_DIR, "skills").glob("**/*.md.j2"):
            text = path.read_text()
            assert "\n## Definitions\n" in text, path
            section = text.split("\n## Definitions\n")[1].split("\n## ")[0]
            for line in section.strip().splitlines():
                assert line.startswith(("{% import", "{{ d.")), (path, line)

    def test_definitions_render_in_every_skill_that_imports_them(self):
        Telos().update()
        text = Path(SKILLS_DIR, "telos-apply", "SKILL.md").read_text()
        assert "- `<slug>` - 2-5 words" in text
        assert "❓ **Any adjustments?**" in text
        assert "# Blocked: <short title>" in text

    def test_every_skill_has_allowed_tools_and_the_bash_rule(self):
        skills = list(Path(TEMPLATES_DIR, "skills").glob("*/SKILL.md.j2"))
        assert skills
        for path in skills:
            text = path.read_text()
            front_matter = text.split("---")[1]
            assert "\nallowed-tools:" in front_matter, path
        for path in Path(TEMPLATES_DIR, "skills").glob("**/*.md.j2"):
            assert "Run one command per Bash call. Write files with Write" in path.read_text(), path

    def test_every_skill_follows_the_template_structure(self):
        for path in Path(TEMPLATES_DIR, "skills").glob("*/SKILL.md.j2"):
            text = path.read_text()
            title = path.parent.name.replace("-", " ").title()
            assert f"\n# {title}\n" in text, path
        for path in Path(TEMPLATES_DIR, "skills").glob("**/*.md.j2"):
            text = path.read_text()
            sections = [line for line in prose(text).splitlines() if line in ("## Definitions", "## Output", "## Steps")]
            assert sections == ["## Definitions", "## Output", "## Steps"], path

    def test_skill_sentences_have_20_words_or_fewer(self):
        Telos().update()
        for path in Path(SKILLS_DIR).glob("telos-*/**/*.md"):
            assert long_sentences(path.read_text()) == [], path

    def test_propose_and_plan_skills_list_every_type(self):
        Telos().update()
        for name in ("telos-propose", "telos-plan"):
            text = Path(SKILLS_DIR, name, "SKILL.md").read_text()
            for type_name in TYPES:
                assert f"`{type_name}`" in text, (name, type_name)

    def test_propose_skill_has_affects_section(self):
        Telos().update()
        propose = Path(SKILLS_DIR, "telos-propose", "SKILL.md").read_text()
        assert "## Affects" in propose

    def test_update_does_not_create_claude_settings(self):
        Telos().update()
        assert not Path(".claude/settings.json").exists()

    def test_update_removes_stale_skills(self):
        stale = Path(SKILLS_DIR, "telos-gone", "SKILL.md")
        mine = Path(SKILLS_DIR, "mine", "SKILL.md")
        for path in (stale, mine):
            path.parent.mkdir(parents=True)
            path.write_text("x")
        Telos().update()
        assert not stale.parent.exists()
        assert mine.exists()
        assert Path(SKILLS_DIR, "telos-idea", "SKILL.md").exists()

    def test_planning_skills_carry_the_plan_path_rule(self):
        rules = {
            "telos-propose": (
                "Name every file in the steps and Notes of `implementation.md` as a `<plan path>`.",
                "Name every file of `<task project>` in its steps and Notes as a `<plan path>`.",
            ),
            "telos-plan": (
                "Name every file of the subtask's project in the steps and Notes as a `<plan path>`.",
                "Grounding: every file of the subtask's project in an `implementation.md` is a `<plan path>`.",
            ),
            "telos-ready": (
                "Name every file of the project of the task in the steps and Notes as a `<plan path>`.",
                "A file of the task's project in any form other than `<plan path>` fails the check.",
                "Grounding: every file of the task's project in `implementation.md` is a `<plan path>`.",
            ),
        }
        Telos().update()
        for name, sentences in rules.items():
            text = Path(SKILLS_DIR, name, "SKILL.md").read_text()
            assert "`src/<path>`" in definition(text, "plan path"), name
            for sentence in sentences:
                assert sentence in text, (name, sentence)
            assert "{{" not in text, name

    def test_update_writes_add_overlap_rule(self):
        Telos().update()
        text = Path(SKILLS_DIR, "telos-ready", "SKILL.md").read_text()
        assert "shared file" in text
        assert "dependencies.md" in text
        for board in ("ready", "inprogress", "review", "done"):
            assert f"board/{board}" in text
        assert "priority" in text and "slug order" in text
        assert "only if it is missing" in text
        assert "overwrites an" not in text
        assert "{{" not in text

    def test_update_writes_ready_hint_that_revisits_before_planning(self):
        Telos().update()
        text = Path(SKILLS_DIR, "telos-ready", "SKILL.md").read_text()
        assert text.count("hint `telos revisit <slug>` then `telos plan <slug>`") == 3
        assert "hint `telos plan <slug>`" not in text


class TestUpdateRendersNoTelosSpecOrAgentsMd(InTempDir):
    def test_update_writes_neither_spec_telos_nor_agents_md(self):
        Telos().update()
        assert not Path("spec", "telos.md").exists()
        assert not Path("AGENTS.md").exists()

    def test_existing_agents_md_is_left_unchanged(self):
        original = b"# Mine\n\nUse tabs."
        Path("AGENTS.md").write_bytes(original)
        Telos().update()
        assert Path("AGENTS.md").read_bytes() == original


class TestUpdateAgents(InTempDir):
    def test_update_adds_detected_agents_and_keeps_default(self):
        both = ["claude", "copilot"]
        with mock.patch.object(Agents, "detect", return_value=both):
            update.cmd_update(SimpleNamespace())
            assert Telos().config["agent"]["default"] == "claude"
            config = load_yaml(Path(CONFIG_PATH).read_text())
            assert config["agent"]["claude"]["cli"] == "claude"
            assert config["agent"]["copilot"]["cli"] == "copilot"
            config["agent"]["default"] = "copilot"
            Path(CONFIG_PATH).write_text(dump_yaml(config))
            update.cmd_update(SimpleNamespace())
        assert Telos().config["agent"]["default"] == "copilot"


class TestMigrateIdeas(InTempDir):
    def test_update_moves_idea_only_dirs_to_ideas(self):
        for name, files in {"raw": ["idea.md"], "sharp": ["idea.md", "description.md"]}.items():
            Path("board/propose", name).mkdir(parents=True)
            for file in files:
                Path("board/propose", name, file).write_text("x")
        Telos().update()
        assert Path("board/ideas/raw/idea.md").exists()
        assert not Path("board/propose/raw").exists()
        assert Path("board/propose/sharp/idea.md").exists()

    def test_update_refuses_on_a_name_clash_and_moves_nothing(self):
        for board in ("ideas", "propose"):
            Path("board", board, "raw").mkdir(parents=True)
            Path("board", board, "raw", "idea.md").write_text("x")
        Path("board/propose/other").mkdir()
        Path("board/propose/other/idea.md").write_text("x")
        self.assert_error(
            lambda: Telos().update(), "cannot move idea raw", "telos update"
        )
        assert Path("board/propose/other/idea.md").exists()


class TestMigrateReady(InTempDir):
    def test_update_moves_todo_tasks_to_ready_and_removes_todo(self):
        Path("board/todo/a").mkdir(parents=True)
        Path("board/todo/a/implementation.md").write_text("x")
        Path("board/todo/.gitkeep").touch()
        Telos().update()
        assert Path("board/ready/a/implementation.md").exists()
        assert not Path("board/todo").exists()
        assert Path("board/ready/.gitkeep").exists()

    def test_update_refuses_on_a_name_clash_and_moves_nothing(self):
        Path("board/todo/a").mkdir(parents=True)
        Path("board/ready/a").mkdir(parents=True)
        Path("board/todo/b").mkdir()
        self.assert_error(
            lambda: Telos().update(), "cannot move a to board/ready", "telos update"
        )
        assert Path("board/todo/a").is_dir() and Path("board/todo/b").is_dir()
        assert not Path("board/ready/b").exists()

    def test_update_refuses_when_todo_holds_a_non_task_and_moves_nothing(self):
        Path("board/todo/a").mkdir(parents=True)
        Path("board/todo/notes.txt").write_text("x")
        self.assert_error(
            lambda: Telos().update(), "cannot remove board/todo: it holds notes.txt", "telos update"
        )
        assert Path("board/todo/a").is_dir()
        assert not Path("board/ready/a").exists()

    def test_update_creates_ready_when_neither_exists(self):
        Telos().update()
        assert Path("board/ready/.gitkeep").exists()
        assert not Path("board/todo").exists()
