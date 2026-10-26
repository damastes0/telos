import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import dump_yaml, load_yaml, InTempDir
from telos.cli import init, update
from telos import telos as telos_module
from telos.telos import CLAUDE_ALLOW, SKILLS_DIR, TEMPLATES, TEMPLATES_DIR, Telos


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

    def test_hire_and_init_skills_share_experts_partial(self):
        Telos().update()
        heading = "Which experts should join the interview?"
        for name in ("telos-experts-hire", "telos-init"):
            text = Path(SKILLS_DIR, name, "SKILL.md").read_text()
            assert heading in text
            assert "{{" not in text and "{%" not in text

    def test_speak_skill_rendered(self):
        Telos().update()
        text = Path(SKILLS_DIR, "telos-experts-speak", "SKILL.md").read_text()
        assert "{{" not in text and "{%" not in text
        assert "idea.md" in text and "persona.md" in text

    def test_skills_describe_expert_layout(self):
        Telos().update()
        init = Path(SKILLS_DIR, "telos-init", "SKILL.md").read_text()
        expert = Path(SKILLS_DIR, "telos-experts-hire", "SKILL.md").read_text()
        assert "Skip experts" in init
        assert "Skip experts" not in expert
        for text in (init, expert):
            for name in ("persona.md", "paths.md", "topics.md", "rules.md"):
                assert name in text
            assert "experts.md" in text
        assert "no expert files" in init
        assert "Business Analyst" in init and "too" in init
        propose = Path(SKILLS_DIR, "telos-propose", "SKILL.md").read_text()
        assert "experts.md" in propose and "topics.md" in propose
        for text in (init, expert, propose):
            assert "Expert panel discussion" in text
        assert "## Affects" in propose

    def test_update_merges_allowlist_on_new_file(self):
        Telos().update()
        settings = json.loads(Path(".claude/settings.json").read_text())
        assert settings == {"permissions": {"allow": CLAUDE_ALLOW}}
        assert "Read(board/**)" in CLAUDE_ALLOW

    def test_update_preserves_existing_entries(self):
        path = Path(".claude/settings.json")
        path.parent.mkdir()
        path.write_text(json.dumps({
            "model": "x",
            "permissions": {"allow": ["Bash(git:*)", "Read(board/**)"], "deny": ["Bash(rm:*)"]},
        }))
        Telos().update()
        settings = json.loads(path.read_text())
        allow = settings["permissions"]["allow"]
        assert allow[:2] == ["Bash(git:*)", "Read(board/**)"]
        assert allow.count("Read(board/**)") == 1
        assert set(CLAUDE_ALLOW) <= set(allow)
        assert settings["model"] == "x"
        assert settings["permissions"]["deny"] == ["Bash(rm:*)"]

    def test_update_no_duplicates_on_second_run(self):
        Telos().update()
        first = Path(".claude/settings.json").read_text()
        Telos().update()
        assert Path(".claude/settings.json").read_text() == first

    def test_update_preserves_invalid_json(self):
        path = Path(".claude/settings.json")
        path.parent.mkdir()
        path.write_text("{not json")
        assert Telos().update() == 0
        assert path.read_text() == "{not json"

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


class TestUpdateAgents(InTempDir):
    def test_update_adds_detected_agents_and_keeps_default(self):
        both = ["claude", "copilot"]
        with mock.patch.object(update, "detect_agents", return_value=both):
            update.cmd_update(SimpleNamespace())
            assert Telos().config["agent"]["default"] == "claude"
            config = load_yaml(Path(".telos.yaml").read_text())
            assert config["agent"]["claude"]["cli"] == "claude"
            assert config["agent"]["copilot"]["cli"] == "copilot"
            config["agent"]["default"] = "copilot"
            Path(".telos.yaml").write_text(dump_yaml(config))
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
