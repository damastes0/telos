import json
import os
from pathlib import Path

from telos_loader import telos, InTempDir, make_task


class TestUpdate(InTempDir):
    def test_update_writes_skills(self):
        assert telos.Telos().update() == 0
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-propose", "SKILL.md").exists()

    def test_update_renders_sandbox_allow(self):
        t = telos.Telos()
        t.config["sandbox"] = {"allow": ["~/venv"]}
        t.update()
        settings = json.loads(Path(".claude/settings.json").read_text())
        venv = os.path.expanduser("~/venv")
        assert settings["sandbox"]["filesystem"]["allowRead"] == [venv]
        assert settings["sandbox"]["filesystem"]["allowWrite"] == [venv]

    def test_update_migrates_task_names(self):
        make_task("propose", "FEAT-idea")
        make_task("backlog", "P1-src-BUG-fix", dependencies=["P0-telos-DOC-first"])
        make_task("backlog", "P0-telos-DOC-first")
        make_task("backlog", "P2-src-REF-clash")
        make_task("backlog", "P3-src-TEST-clash")

        assert telos.Telos().update() == 0

        def read(path):
            return Path(path).read_text()

        assert read("board/propose/idea/type.md") == "feature\n"
        assert read("board/backlog/fix/type.md") == "bug\n"
        assert read("board/backlog/fix/priority.md") == "1\n"
        assert read("board/backlog/fix/repository.md") == "src\n"
        assert read("board/backlog/first/repository.md") == "telos\n"
        assert read("board/backlog/fix/dependencies.md") == "first\n"
        # two old names with the same slug: both stay as they are
        assert Path("board/backlog/P2-src-REF-clash").is_dir()
        assert Path("board/backlog/P3-src-TEST-clash").is_dir()
        assert not Path("board/backlog/P2-src-REF-clash/type.md").exists()

        assert telos.Telos().update() == 0

    def test_update_refuses_while_old_named_task_is_active(self):
        make_task("backlog", "P1-src-BUG-fix")
        make_task("todo", "P1-src-FEAT-running")

        assert telos.Telos().update() != 0

        assert Path("board/backlog/P1-src-BUG-fix").is_dir()
        assert not Path("board/backlog/fix").exists()
        assert not Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()

    def test_update_merges_ideas_into_propose(self):
        Path(".telos.yaml").write_text("agent: {model: opus}\nboards:\n  ideas: {model: haiku}\n  review: {model: sonnet}\n")
        for slug in ("a", "clash"):
            Path("board/ideas", slug).mkdir(parents=True)
            Path("board/ideas", slug, "idea.md").write_text(slug)
        Path("board/propose/clash").mkdir(parents=True)

        assert telos.Telos().update() == 0

        assert Path("board/propose/a/idea.md").read_text() == "a"
        assert not Path("board/ideas/a").exists()
        assert Path("board/ideas/clash/idea.md").exists()
        config = telos.Telos().config
        assert config["skills"]["idea"]["model"] == "haiku"
        assert config["skills"]["review"]["model"] == "sonnet"
        assert "boards" not in config

        assert telos.Telos().update() == 0
