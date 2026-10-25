import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from telos_loader import dump_yaml, load_yaml, InTempDir
from telos.cli import common, init, update


class TestUpdate(InTempDir):
    def test_every_skill_template_renders_into_claude_skills(self):
        templates = Path(common.TEMPLATES_DIR, "skills")
        names = [p.parent.name for p in templates.glob("*/SKILL.md.j2")]
        assert names
        common.Telos().update()
        for name in names:
            assert Path(common.SKILLS_DIR, name, "SKILL.md").exists()
        assert not Path("skills").exists()

    def test_templates_are_found_inside_the_package(self):
        package_dir = Path(common.__file__).parent.parent
        assert Path(common.TEMPLATES_DIR) == package_dir / "templates"
        assert common.TEMPLATES.get_template("AGENTS.md.j2").filename.startswith(str(package_dir))

    def test_update_writes_skills(self):
        assert common.Telos().update() == 0
        assert Path(common.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(common.SKILLS_DIR, "telos-propose", "SKILL.md").exists()
        assert Path(common.SKILLS_DIR, "telos-run", "SKILL.md").exists()

    def test_hire_and_init_skills_share_experts_partial(self):
        common.Telos().update()
        heading = "Which experts should join the interview?"
        for name in ("telos-experts-hire", "telos-init"):
            text = Path(common.SKILLS_DIR, name, "SKILL.md").read_text()
            assert heading in text
            assert "{{" not in text and "{%" not in text

    def test_speak_skill_rendered(self):
        common.Telos().update()
        text = Path(common.SKILLS_DIR, "telos-experts-speak", "SKILL.md").read_text()
        assert "{{" not in text and "{%" not in text
        assert "idea.md" in text and "persona.md" in text

    def test_skills_describe_expert_layout(self):
        common.Telos().update()
        init = Path(common.SKILLS_DIR, "telos-init", "SKILL.md").read_text()
        expert = Path(common.SKILLS_DIR, "telos-experts-hire", "SKILL.md").read_text()
        assert "Skip experts" in init
        assert "Skip experts" not in expert
        for text in (init, expert):
            for name in ("persona.md", "paths.md", "topics.md", "rules.md"):
                assert name in text
            assert "experts.md" in text
        assert "no expert files" in init
        assert "Business Analyst" in init and "too" in init
        propose = Path(common.SKILLS_DIR, "telos-propose", "SKILL.md").read_text()
        assert "experts.md" in propose and "topics.md" in propose
        for text in (init, expert, propose):
            assert "Expert panel discussion" in text
        assert "## Affects" in propose

    def test_update_merges_allowlist_on_new_file(self):
        common.Telos().update()
        settings = json.loads(Path(".claude/settings.json").read_text())
        assert settings == {"permissions": {"allow": common.CLAUDE_ALLOW}}
        assert "Read(board/**)" in common.CLAUDE_ALLOW

    def test_update_preserves_existing_entries(self):
        path = Path(".claude/settings.json")
        path.parent.mkdir()
        path.write_text(json.dumps({
            "model": "x",
            "permissions": {"allow": ["Bash(git:*)", "Read(board/**)"], "deny": ["Bash(rm:*)"]},
        }))
        common.Telos().update()
        settings = json.loads(path.read_text())
        allow = settings["permissions"]["allow"]
        assert allow[:2] == ["Bash(git:*)", "Read(board/**)"]
        assert allow.count("Read(board/**)") == 1
        assert set(common.CLAUDE_ALLOW) <= set(allow)
        assert settings["model"] == "x"
        assert settings["permissions"]["deny"] == ["Bash(rm:*)"]

    def test_update_no_duplicates_on_second_run(self):
        common.Telos().update()
        first = Path(".claude/settings.json").read_text()
        common.Telos().update()
        assert Path(".claude/settings.json").read_text() == first

    def test_update_preserves_invalid_json(self):
        path = Path(".claude/settings.json")
        path.parent.mkdir()
        path.write_text("{not json")
        assert common.Telos().update() == 0
        assert path.read_text() == "{not json"

    def test_update_removes_stale_skills(self):
        stale = Path(common.SKILLS_DIR, "telos-gone", "SKILL.md")
        mine = Path(common.SKILLS_DIR, "mine", "SKILL.md")
        for path in (stale, mine):
            path.parent.mkdir(parents=True)
            path.write_text("x")
        common.Telos().update()
        assert not stale.parent.exists()
        assert mine.exists()
        assert Path(common.SKILLS_DIR, "telos-idea", "SKILL.md").exists()

    def test_update_writes_add_overlap_rule(self):
        common.Telos().update()
        text = Path(common.SKILLS_DIR, "telos-ready", "SKILL.md").read_text()
        assert "shared file" in text
        assert "dependencies.md" in text
        for board in ("todo", "inprogress", "review", "done"):
            assert f"board/{board}" in text
        assert "priority" in text and "slug order" in text
        assert "{{" not in text

    def test_update_writes_add_overlap_spec(self):
        common.Telos().update()
        text = Path("spec", "telos.md").read_text()
        assert "names a file the new plan touches" in text
        assert "{{" not in text

    def test_update_writes_done_conflict_spec(self):
        common.Telos().update()
        text = Path("spec", "telos.md").read_text()
        assert "test-merges" in text
        assert "{{" not in text


class TestUpdateAgents(InTempDir):
    def test_update_adds_detected_agents_and_keeps_default(self):
        both = ["claude", "copilot"]
        with mock.patch.object(update, "detect_agents", return_value=both):
            update.cmd_update(SimpleNamespace())
            assert common.Telos().config["agent"]["default"] == "claude"
            config = load_yaml(Path(".telos.yaml").read_text())
            assert config["agent"]["claude"]["cli"] == "claude"
            assert config["agent"]["copilot"]["cli"] == "copilot"
            config["agent"]["default"] = "copilot"
            Path(".telos.yaml").write_text(dump_yaml(config))
            update.cmd_update(SimpleNamespace())
        assert common.Telos().config["agent"]["default"] == "copilot"
