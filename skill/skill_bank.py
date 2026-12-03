from pathlib import Path

class SkillPackage:

    path: Path
    name: str
    description: str
    inputs: list[str]
    outputs: list[str]
    has_script: bool= None



class SkillBank:
    """
    SkillBank: persistent registry of all available skill packages.

Responsibilities
----------------
* Load skills from the skill bank directory on disk (SKILL_BANK_DIR).
* Register new skills after they pass evaluation.
* Serve a catalog (name + description) for injection into the agent's
  system prompt.
* Load a specific skill's full body on demand (read_skill).
* Maintain skill metadata: usage count, failure count.
* Support management operations: remove, merge (stubs for Phase 7),
  and prune.

The in-memory registry is a dict keyed by the kebab-case skill name.
All writes are immediately flushed to disk so that a crash never leaves
the bank in an inconsistent state.
"""

    def __init__(self, skill_bank_dir: Path):
        self.skill_bank_dir = skill_bank_dir
        self.skill_bank_dir.mkdir(parents=True, exist_ok=True)

    def skill_path(self, skill_name: str) -> Path:
        """Return the path to the skill's directory."""
        return self.skill_bank_dir / skill_name


    def read_skill(self, name: str) -> str:
        """Return the full body of the skill."""
        with self.skill_path(name).open("r", encoding="utf-8") as f:
            return f.read()

    def catalog_markdown(self) -> str:
        """Return the catalog as a Markdown table for prompt injection."""
        lines = ["| Skill Name | Description |", "|------------|-------------|"]
        for pkg in self.skill_bank_dir.iterdir():
            name = pkg.name
            description = pkg.description.replace("\n"," ")
            lines.append(f"|{name} | {description} |")
        return "\n".join(lines)
            