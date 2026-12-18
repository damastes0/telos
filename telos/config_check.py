import shutil
from dataclasses import dataclass

from .config import (
    CONFIG_DEFAULT,
    CONFIG_PATH,
    AgentSettings,
    ArchiveSettings,
    Config,
    SkillSettings,
)


@dataclass
class ConfigWarning:
    what: str
    fix: str

    def __str__(self) -> str:
        return f"warning: {self.what}\nfix: {self.fix}"


class ConfigCheck:
    def __init__(
        self,
        local: dict,
        settings: Config,
        agent_names: list[str],
        skill_names: list[str],
    ):
        self.local = local
        self.settings = settings
        self.agent_names = agent_names
        self.skill_names = skill_names

    def warnings(self) -> list[ConfigWarning]:
        return [
            *self.unknown_sections(),
            *self.unknown_keys("archive", self.section("archive"), ArchiveSettings),
            *self.unknown_agents(),
            *self.unknown_skills(),
            *self.unusable_agents(),
        ]

    def section(self, name: str) -> dict:
        return self.local.get(name) or {}

    def unknown_sections(self) -> list[ConfigWarning]:
        known = ", ".join(CONFIG_DEFAULT)
        return [
            ConfigWarning(
                f"{CONFIG_PATH}: unknown section {name}",
                f"delete {name} from {CONFIG_PATH}, or rename it to one of {known}",
            )
            for name in self.local
            if name not in CONFIG_DEFAULT
        ]

    def unknown_keys(self, path: str, values, kind: type) -> list[ConfigWarning]:
        if not isinstance(values, dict):
            return []
        known = kind.__dataclass_fields__
        return [
            ConfigWarning(
                f"{CONFIG_PATH}: unknown key {path}.{key}",
                f"delete {path}.{key} from {CONFIG_PATH}, or rename it to one of {', '.join(known)}",
            )
            for key in values
            if key not in known
        ]

    def unknown_agents(self) -> list[ConfigWarning]:
        found = []
        for name, values in self.section("agent").items():
            if name in ("default", "model"):
                continue
            if name in self.agent_names:
                found += self.unknown_keys(f"agent.{name}", values, AgentSettings)
            else:
                found.append(
                    ConfigWarning(
                        f"{CONFIG_PATH}: unknown agent agent.{name}",
                        f"delete agent.{name} from {CONFIG_PATH}, "
                        f"or rename it to one of {', '.join(self.agent_names)}",
                    )
                )
        return found

    def unknown_skills(self) -> list[ConfigWarning]:
        found = []
        for name, values in self.section("skills").items():
            if name in self.skill_names:
                found += self.unknown_keys(f"skills.{name}", values, SkillSettings)
            else:
                found.append(
                    ConfigWarning(
                        f"{CONFIG_PATH}: unknown skill skills.{name}",
                        f"delete skills.{name} from {CONFIG_PATH}, "
                        f"or rename it to one of {', '.join(sorted(self.skill_names))}",
                    )
                )
        return found

    def agent_references(self) -> list[tuple[str, str]]:
        references = [("agent.default", self.section("agent").get("default"))]
        for name, values in self.section("skills").items():
            if isinstance(values, dict):
                references.append((f"skills.{name}.agent", values.get("agent")))
        return [(key, agent) for key, agent in references if agent]

    def unusable_agents(self) -> list[ConfigWarning]:
        found = []
        for key, agent in self.agent_references():
            if agent not in self.agent_names:
                found.append(
                    ConfigWarning(
                        f"{CONFIG_PATH}: {key} names unknown agent {agent}",
                        f"set {key} to one of {', '.join(self.agent_names)} in {CONFIG_PATH}",
                    )
                )
                continue
            cli = str(self.settings.agent_settings(agent).cli or agent)
            if not shutil.which(cli):
                found.append(
                    ConfigWarning(
                        f"{CONFIG_PATH}: {key} is {agent}, but {cli} is not on PATH",
                        f"install {cli}, or set agent.{agent}.cli in {CONFIG_PATH} "
                        f"to the path of the {agent} CLI",
                    )
                )
        return found
