"""Project management — a Jarword project is a directory with a SQLite store.

A project directory looks like:
    my-project/
    ├── .jarword/
    │   ├── db.sqlite        # GraphStore
    │   ├── config.toml      # project-level config
    │   └── events.jsonl     # event log (optional)
    └── documents/           # ingested source files

Projects are created with `jarword init` or programmatically.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from jarword_core.graph.store import GraphStore


class Project(BaseModel):
    """A Jarword project."""

    id: str = Field(default_factory=lambda: f"proj_{uuid.uuid4().hex[:12]}")
    name: str
    path: str
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict = Field(default_factory=dict)

    @property
    def jarword_dir(self) -> Path:
        return Path(self.path) / ".jarword"

    @property
    def db_path(self) -> Path:
        return self.jarword_dir / "db.sqlite"

    @property
    def documents_dir(self) -> Path:
        return Path(self.path) / "documents"

    def store(self) -> GraphStore:
        return GraphStore(self.db_path)


def create_project(path: str | Path, name: str | None = None, project_id: str | None = None) -> Project:
    """Create a new Jarword project at the given path."""
    path = Path(path).resolve()
    path.mkdir(parents=True, exist_ok=True)

    project = Project(
        id=project_id or f"proj_{uuid.uuid4().hex[:12]}",
        name=name or path.name,
        path=str(path),
    )

    # Create directory structure
    project.jarword_dir.mkdir(exist_ok=True)
    project.documents_dir.mkdir(exist_ok=True)

    # Register in store
    with project.store() as store:
        store.create_project(project.id, project.name, str(path), project.metadata)

    return project


def open_project(path: str | Path) -> Project:
    """Open an existing Jarword project."""
    path = Path(path).resolve()
    jarword_dir = path / ".jarword"
    if not jarword_dir.exists():
        raise FileNotFoundError(f"No Jarword project at {path} (missing .jarword/)")

    db_path = jarword_dir / "db.sqlite"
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
