"""Load and resolve vlog templates from YAML files."""

from pathlib import Path

import yaml

from .models import Template

# Built-in templates directory (project root / templates/)
_BUILTIN_DIR = Path(__file__).resolve().parent.parent.parent / "templates"


class TemplateEngine:
    """Loads and resolves templates from one or more directories."""

    def __init__(self, template_dirs: list[Path] | None = None):
        self.template_dirs = template_dirs or [_BUILTIN_DIR]

    def list_templates(self) -> list[Template]:
        """Return all available templates from all template directories."""
        templates: list[Template] = []
        for d in self.template_dirs:
            if not d.is_dir():
                continue
            for f in sorted(d.glob("*.yaml")):
                templates.append(self._load_file(f))
        return templates

    def load(self, name_or_path: str) -> Template:
        """Load a template by name (looks up in template dirs) or by file path."""
        # Try as a direct file path first
        p = Path(name_or_path)
        if p.is_file() and p.suffix in (".yaml", ".yml"):
            return self._load_file(p)

        # Look up by name in template directories
        for d in self.template_dirs:
            for suffix in (".yaml", ".yml"):
                candidate = d / f"{name_or_path}{suffix}"
                if candidate.is_file():
                    return self._load_file(candidate)

        available = [t.name for t in self.list_templates()]
        raise FileNotFoundError(
            f"Template '{name_or_path}' not found. Available: {', '.join(available)}"
        )

    def _load_file(self, path: Path) -> Template:
        """Load and validate a single YAML template file."""
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        return Template(**data)
