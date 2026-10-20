from pathlib import Path

from telos_loader import telos, InTempDir


class TestUpdate(InTempDir):
    def test_update_writes_skills(self):
        assert telos.Telos().update() == 0
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-propose", "SKILL.md").exists()
        assert Path(telos.SKILLS_DIR, "telos-run", "SKILL.md").exists()

    def test_update_writes_no_settings_json(self):
        telos.Telos().update()
        assert not Path(".claude/settings.json").exists()

    def test_update_removes_stale_skills(self):
        stale = Path(telos.SKILLS_DIR, "telos-gone", "SKILL.md")
        mine = Path(telos.SKILLS_DIR, "mine", "SKILL.md")
        for path in (stale, mine):
            path.parent.mkdir(parents=True)
            path.write_text("x")
        telos.Telos().update()
        assert not stale.parent.exists()
        assert mine.exists()
        assert Path(telos.SKILLS_DIR, "telos-idea", "SKILL.md").exists()

    def test_update_writes_add_overlap_rule(self):
        telos.Telos().update()
        text = Path(telos.SKILLS_DIR, "telos-add", "SKILL.md").read_text()
        assert "shared file" in text
        assert "dependencies.md" in text
        for board in ("todo", "inprogress", "review", "done"):
            assert f"board/{board}" in text
        assert "priority" in text and "slug order" in text
        assert "{{" not in text

    def test_update_writes_add_overlap_spec(self):
        telos.Telos().update()
        text = Path("spec", "telos.md").read_text()
        assert "names a file the new plan touches" in text
        assert "{{" not in text

    def test_update_writes_done_conflict_spec(self):
        telos.Telos().update()
        text = Path("spec", "telos.md").read_text()
        assert "test-merges" in text
        assert "{{" not in text
