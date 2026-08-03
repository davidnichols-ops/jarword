"""Project management — a Jarvis Word project is a directory with a SQLite store.

A project directory looks like:
    my-project/
    ├── .jarvis/
    │   ├── db.sqlite        # GraphStore
    │   ├── config.toml      # project-level config
    │   └── events.jsonl     # event log (optional)
    └── documents/           # ingested source files

Projects are created with `jarvis init` or programmatically.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from jarvis_core.graph.store import GraphStore


class Project(BaseModel):
    """A Jarvis Word project."""

    id: str = Field(default_factory=lambda: f"proj_{uuid.uuid4().hex[:12]}")
    name: str
    path: str
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict = Field(default_factory=dict)

    @property
    def jarvis_dir(self) -> Path:
        return Path(self.path) / ".jarvis"

    @property
    def db_path(self) -> Path:
        return self.jarvis_dir / "db.sqlite"

    @property
    def documents_dir(self) -> Path:
        return Path(self.path) / "documents"

    def store(self) -> GraphStore:
        return GraphStore(self.db_path)


def create_project(path: str | Path, name: str | None = None) -> Project:
    """Create a new Jarvis Word project at the given path."""
    path = Path(path).resolve()
    path.mkdir(parents=True, exist_ok=True)

    project = Project(
        name=name or path.name,
        path=str(path),
    )

    # Create directory structure
    project.jarvis_dir.mkdir(exist_ok=True)
    project.documents_dir.mkdir(exist_ok=True)

    # Register in store
    with project.store() as store:
        store.create_project(project.id, project.name, str(path), project.metadata)

    return project


def open_project(path: str | Path) -> Project:
    """Open an existing Jarvis Word project."""
    path = Path(path).resolve()
    jarvis_dir = path / ".jarvis"
    if not jarvis_dir.exists():
        raise FileNotFoundError(f"No Jarvis Word project at {path} (missing .jarvis/)")

    db_path = jarvis_dir / "db.sqlite"
    with GraphStore(db_path) as store:
        projects = store.list_projects()
        if not projects:
            raise ValueError(f"Project database at {db_path} has no projects")
        p = projects[0]
        return Project(
            id=p["id"],
            name=p["name"],
            path=p["path"],
            created_at=p["created_at"],
            metadata=__parse_metadata(p.get("metadata", "{}")),
        )


def __parse_metadata(s: str) -> dict:
    import json
    try:
        return json.loads(s) if s else {}
    except (json.JSONDecodeError, TypeError):
        return {}
