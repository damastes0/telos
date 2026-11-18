import io
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.constructor import DuplicateKeyError
from ruamel.yaml.error import YAMLError

from ..error import fail

__all__ = ["Yml"]


class Yml:
    _yml = YAML()
    _yml.width = 4096

    @classmethod
    def load(cls, file: str):
        path = Path(file).expanduser()
        if not path.exists():
            return None
        try:
            loaded = cls._yml.load(path.read_text())
        except DuplicateKeyError as error:
            fail(
                f"{file}: {error.problem} at line {error.problem_mark.line + 1}",
                f"merge the duplicate entries in {file} into one",
            )
        except YAMLError as error:
            fail(
                f"{file} is not valid YAML",
                f"fix the syntax in {file}",
                why=str(error),
            )
        except OSError as error:
            fail(
                f"cannot read {file}",
                f"check that {file} exists and is readable: chmod u+r {file}",
                why=str(error),
            )
        if loaded is not None and not isinstance(loaded, dict):
            fail(
                f"{file}: top level must be a mapping, got {loaded!r}",
                f"edit the top level of {file}",
            )
        return loaded

    @classmethod
    def dump(cls, file: str, data) -> None:
        with open(file, "w") as stream:
            cls._yml.dump(data, stream)

    @classmethod
    def loads(cls, text: str):
        return cls._yml.load(text)

    @classmethod
    def dumps(cls, data) -> str:
        stream = io.StringIO()
        cls._yml.dump(data, stream)
        return stream.getvalue()

    @classmethod
    def save(cls, file: str, document, data) -> CommentedMap:
        if not isinstance(document, CommentedMap):
            document = CommentedMap()
        cls._sync_mapping(document, data)
        cls.dump(file, document)
        return document

    @classmethod
    def _sync_mapping(cls, target, source):
        for key in [key for key in target if key not in source]:
            del target[key]
        for key, value in source.items():
            if isinstance(value, dict) and isinstance(target.get(key), CommentedMap):
                cls._sync_mapping(target[key], value)
            elif key not in target or target[key] != value:
                target[key] = value
