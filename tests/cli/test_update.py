import contextlib
import io
import re
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import dump_yaml, load_yaml, make_src, InTempDir
from telos.cli import init, update
from telos import telos as telos_module
from telos.board import TYPES
from telos.config import CONFIG_PATH, LEGACY_CONFIG_PATH, PROJECTS_PATH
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
        assert TEMPLATES.get_template("AGENTS.md.j2").filename.startswith(str(package_dir))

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

    def test_update_writes_add_overlap_spec(self):
        Telos().update()
        text = Path("spec", "telos.md").read_text()
        assert "names a file the new plan touches" in text
        assert "{{" not in text

    def test_update_writes_done_conflict_spec(self):
        Telos().update()
        text = Path("spec", "telos.md").read_text()
        assert "test-merges" in text
        assert "{{" not in text


class TestUpdateAgentsMd(InTempDir):
    LINE = "read `spec/telos.md`"

    def test_missing_file_is_created_from_the_template(self):
        Telos().update()
        text = Path("AGENTS.md").read_text()
        assert text.startswith("# Agents") and self.LINE in text

    def test_user_lines_are_kept_and_the_telos_line_is_appended(self):
        Path("AGENTS.md").write_text("# Mine\n\nUse tabs.")
        Telos().update()
        text = Path("AGENTS.md").read_text()
        assert text.startswith("# Mine\n\nUse tabs.\n")
        assert text.count(self.LINE) == 1

    def test_file_with_the_telos_line_is_left_unchanged(self):
        original = f"Use tabs.\nSee {self.LINE} now.\n"
        Path("AGENTS.md").write_text(original)
        Telos().update()
        assert Path("AGENTS.md").read_text() == original


class TestUpdateAgents(InTempDir):
    def test_update_adds_detected_agents_and_keeps_default(self):
        both = ["claude", "copilot"]
        with mock.patch.object(update, "detect_agents", return_value=both):
            update.cmd_update(SimpleNamespace())
            assert Telos().config["agent"]["default"] == "claude"
            config = load_yaml(Path(CONFIG_PATH).read_text())
            assert config["agent"]["claude"]["cli"] == "claude"
            assert config["agent"]["copilot"]["cli"] == "copilot"
            config["agent"]["default"] = "copilot"
            Path(CONFIG_PATH).write_text(dump_yaml(config))
            update.cmd_update(SimpleNamespace())
        assert Telos().config["agent"]["default"] == "copilot"


class TestMigrateConfig(InTempDir):
    LEGACY = (
        "# my config\n"
        "env:\n  A: b  # extra env\n"
        "project:\n  src:\n    repo: r  # the repo\n    branch: main\n    mode: rw\n"
    )

    def test_update_splits_the_legacy_file_and_a_second_update_is_a_no_op(self):
        Path(LEGACY_CONFIG_PATH).write_text(self.LEGACY)
        Telos().update()
        assert not Path(LEGACY_CONFIG_PATH).exists()
        config = Path(CONFIG_PATH).read_text()
        projects = Path(PROJECTS_PATH).read_text()
        assert "# my config" in config and "# extra env" in config
        assert "project" not in config
        assert "# the repo" in projects
        assert load_yaml(projects)["main"]["branch"] == "main"
        assert "src" not in load_yaml(projects)
        Telos().update()
        assert Path(CONFIG_PATH).read_text() == config
        assert Path(PROJECTS_PATH).read_text() == projects

    def test_legacy_top_level_src_moves_to_projects(self):
        Path(LEGACY_CONFIG_PATH).write_text("src: {repo: r, branch: main}\n")
        Telos().update()
        assert load_yaml(Path(PROJECTS_PATH).read_text())["main"]["repo"] == "r"
        assert "src" not in load_yaml(Path(CONFIG_PATH).read_text())

    def test_new_layout_wins_and_the_legacy_file_is_left_alone(self):
        Path(LEGACY_CONFIG_PATH).write_text(self.LEGACY)
        Path(CONFIG_PATH).parent.mkdir()
        Path(CONFIG_PATH).write_text("env:\n  NEW: 1\n")
        Telos().update()
        assert Path(LEGACY_CONFIG_PATH).read_text() == self.LEGACY
        assert Telos().config["env"] == {"NEW": 1}

    def test_a_command_works_on_a_workspace_with_only_the_legacy_file(self):
        Path(LEGACY_CONFIG_PATH).write_text("src: {repo: r, branch: main}\n")
        assert Telos().base_branch("main") == "main"
        assert Path(LEGACY_CONFIG_PATH).exists() and not Path(CONFIG_PATH).exists()

    def test_a_task_with_a_legacy_project_file_works_before_update(self):
        make_src("src")
        Path(LEGACY_CONFIG_PATH).write_text("src: {repo: r, branch: develop}\n")
        Path("board/ready/a").mkdir(parents=True)
        Path("board/ready/a/project.md").write_text("src\n")
        telos = Telos()
        assert telos.board.ready.task("a").project == "main"
        assert telos.repo("main").path == "src"
        assert telos.repo("main").rev("develop")

    def test_save_never_writes_the_legacy_file(self):
        Path(LEGACY_CONFIG_PATH).write_text(self.LEGACY)
        Telos().save()
        assert Path(LEGACY_CONFIG_PATH).read_text() == self.LEGACY
        assert "# extra env" in Path(CONFIG_PATH).read_text()
        assert "# the repo" in Path(PROJECTS_PATH).read_text()


class TestMigrateMain(InTempDir):
    def old_workspace(self, clone="src"):
        """A workspace from before the rename: `src` is the default project."""
        Path(LEGACY_CONFIG_PATH).write_text("src: {repo: r, branch: develop}\n")
        make_src(clone)
        for board in ("archive", "parked", "ready"):
            Path("board", board, "a").mkdir(parents=True)
            Path("board", board, "a", "project.md").write_text("src\n")
        Path("board/ready/lib_task").mkdir()
        Path("board/ready/lib_task/project.md").write_text("lib\n")
        Path("spec/src/features").mkdir(parents=True)
        Path("spec/src/features/a.md").write_text("# a\n")

    def update(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            Telos().update()
        return out.getvalue()

    def test_update_renames_src_to_main_everywhere(self):
        self.old_workspace()
        self.update()
        assert Path("projects/main/.git").is_dir()
        assert not Path("src").exists() and not Path("projects/src").exists()
        assert list(load_yaml(Path(PROJECTS_PATH).read_text())) == ["main"]
        for board in ("archive", "parked", "ready"):
            assert Path("board", board, "a", "project.md").read_text().strip() == "main"
        assert Path("board/ready/lib_task/project.md").read_text() == "lib\n"
        assert Path("spec/main/features/a.md").is_file()
        assert not Path("spec/src").exists()

    def test_a_second_update_changes_nothing(self):
        self.old_workspace()
        self.update()
        out = self.update()
        assert "moved" not in out and "renamed" not in out and "set project" not in out

    def test_update_renames_the_entry_in_the_projects_file(self):
        Path(PROJECTS_PATH).parent.mkdir()
        Path(CONFIG_PATH).write_text("env: {}\n")
        Path(PROJECTS_PATH).write_text("src:\n  repo: r  # the repo\n  branch: main\n")
        make_src("projects/src")
        self.update()
        projects = Path(PROJECTS_PATH).read_text()
        assert load_yaml(projects)["main"]["branch"] == "main"
        assert "src" not in load_yaml(projects)
        assert "# the repo" in projects
        assert Path("projects/main/.git").is_dir()

    def refuses(self, what):
        self.assert_error(self.update, what, "then run telos update")

    def test_refuses_when_projects_main_exists(self):
        self.old_workspace("projects/src")
        make_src("projects/main")
        self.refuses("cannot move projects/src/ to projects/main/")
        assert Path("board/ready/a/project.md").read_text() == "src\n"
        assert Path("spec/src/features/a.md").is_file()

    def test_refuses_when_spec_main_features_exists(self):
        self.old_workspace()
        Path("spec/main/features").mkdir(parents=True)
        self.refuses("cannot move spec/src/features/ to spec/main/features/")
        assert Path("board/ready/a/project.md").read_text() == "src\n"
        assert Path("src/.git").is_dir()
        assert Path(LEGACY_CONFIG_PATH).is_file()
        assert not Path("projects/src").exists() and not Path(PROJECTS_PATH).exists()

    def test_refuses_when_projects_main_exists_before_moving_the_legacy_clone(self):
        self.old_workspace()
        make_src("projects/main")
        self.refuses("cannot move src/ to projects/main/")
        assert Path("src/.git").is_dir()
        assert Path(LEGACY_CONFIG_PATH).is_file()
        assert not Path("projects/src").exists()

    def test_legacy_file_with_only_a_main_entry_updates(self):
        Path(LEGACY_CONFIG_PATH).write_text("project:\n  main: {repo: b}\n")
        self.update()
        assert list(load_yaml(Path(PROJECTS_PATH).read_text())) == ["main"]
        assert not Path(LEGACY_CONFIG_PATH).exists()

    def test_refuses_when_both_entries_exist(self):
        Path(PROJECTS_PATH).parent.mkdir()
        Path(CONFIG_PATH).write_text("env: {}\n")
        Path(PROJECTS_PATH).write_text("src: {repo: a}\nmain: {repo: b}\n")
        self.refuses("cannot rename project src to main")
        assert "src" in load_yaml(Path(PROJECTS_PATH).read_text())

    def test_refuses_a_legacy_file_with_both_entries_and_keeps_it(self):
        legacy = "project:\n  src: {repo: a}\n  main: {repo: b}\n"
        Path(LEGACY_CONFIG_PATH).write_text(legacy)
        self.refuses("cannot rename project src to main")
        assert Path(LEGACY_CONFIG_PATH).read_text() == legacy
        assert not Path(PROJECTS_PATH).exists()

    def test_save_refuses_while_both_entries_exist(self):
        Path(PROJECTS_PATH).parent.mkdir()
        Path(CONFIG_PATH).write_text("env: {}\n")
        Path(PROJECTS_PATH).write_text("src: {repo: a}\nmain: {repo: b}\n")
        self.assert_error(Telos().save, "cannot rename project src to main", "then run telos update")
        assert "src" in load_yaml(Path(PROJECTS_PATH).read_text())

    def test_features_dir_uses_the_legacy_dir_before_update(self):
        from telos.cli.common import features_dir

        self.old_workspace()
        assert features_dir(Telos(), "main") == "spec/src/features"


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
