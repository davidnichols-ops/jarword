"""Tests for project management."""


import pytest
from jarword_core.project import create_project, open_project


class TestProject:
    def test_create_project(self, tmp_path):
        p = create_project(tmp_path / "test-project")
        assert p.name == "test-project"
        assert p.jarword_dir.exists()
        assert p.documents_dir.exists()
        assert p.db_path.exists()

    def test_create_project_with_name(self, tmp_path):
        p = create_project(tmp_path / "dir", name="My Custom Project")
        assert p.name == "My Custom Project"

    def test_open_project(self, tmp_path):
        p = create_project(tmp_path / "test-project")
        p2 = open_project(tmp_path / "test-project")
        assert p2.id == p.id
        assert p2.name == p.name

    def test_open_nonexistent_project(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            open_project(tmp_path / "nonexistent")

    def test_project_store(self, tmp_path):
        p = create_project(tmp_path / "test-project")
        with p.store() as store:
            projects = store.list_projects()
            assert len(projects) == 1
            assert projects[0]["name"] == "test-project"

    def test_project_auto_id(self, tmp_path):
        p1 = create_project(tmp_path / "a")
        p2 = create_project(tmp_path / "b")
        assert p1.id != p2.id
