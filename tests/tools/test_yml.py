from telos_loader import InTempDir
from telos.tools.yml import Yml


class TestYml(InTempDir):
    def test_load_missing_file_is_none(self):
        self.assertIsNone(Yml.load("missing.yml"))

    def test_round_trip_keeps_comment(self):
        Yml.dump("a.yml", Yml.loads("a: 1  # keep\n"))
        self.assertEqual(Yml.dumps(Yml.load("a.yml")), "a: 1  # keep\n")

    def test_save_drops_key_and_keeps_comment(self):
        document = Yml.loads("a: 1  # keep\nb: 2\n")
        Yml.save("a.yml", document, {"a": 1})
        self.assertEqual(Yml.dumps(Yml.load("a.yml")), "a: 1  # keep\n")

    def test_save_without_document_writes_data(self):
        Yml.save("a.yml", None, {"a": {"b": 1}})
        self.assertEqual(Yml.dumps(Yml.load("a.yml")), "a:\n  b: 1\n")
