"""Atomic, append-only project snapshots; never writes to a source run."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import datetime, timezone
from uuid import uuid4

from .schema import validate_project, project_digest


def _json_read(path):
    def reject(value):
        raise ValueError(f"Non-finite JSON value: {value}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)


class ProjectStore:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()

    def _path(self, identifier):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", identifier):
            raise ValueError("Invalid saved-project ID")
        return self.directory / (identifier + ".json")

    def save(self, project, name=None):
        errors = validate_project(project)
        if errors:
            raise ValueError("\n".join(errors[:20]))
        saved = copy.deepcopy(project)
        if name is not None:
            if not isinstance(name, str) or not name.strip() or len(name) > 200:
                raise ValueError("プロジェクト名は1〜200文字で指定してください")
            saved["name"] = name.strip()
        identifier = datetime.now(timezone.utc).strftime("project_%Y%m%dT%H%M%S_") + uuid4().hex[:10]
        record = {
            "format": "magnet-studio-project", "version": 1,
            "id": identifier, "saved_at": datetime.now(timezone.utc).isoformat(),
            "digest": project_digest(saved), "project": saved,
        }
        self.directory.mkdir(parents=True, exist_ok=True)
        destination = self._path(identifier)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory, suffix=".tmp", delete=False) as stream:
                temp = Path(stream.name)
                json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, destination)
        finally:
            if temp and temp.exists():
                temp.unlink()
        return dict(id=identifier, name=saved["name"], path=str(destination), project=saved, saved_at=record["saved_at"])

    def load(self, identifier):
        record = _json_read(self._path(identifier))
        if record.get("format") != "magnet-studio-project" or record.get("version") != 1:
            raise ValueError("Unknown project file format")
        project = record["project"]
        if record.get("digest") != project_digest(project):
            raise ValueError("保存ファイルの整合性が確認できません")
        errors = validate_project(project)
        if errors:
            raise ValueError("\n".join(errors[:20]))
        return project

    def list(self):
        if not self.directory.exists():
            return []
        items = []
        paths = list(self.directory.glob('project_*.json')) + list(self.directory.glob('result_*.json'))
        for path in paths:
            try:
                record = _json_read(path)
                project = record["project"]
                if record.get('format') != 'magnet-studio-project' or record.get('version') != 1 or record.get('digest') != project_digest(project):
                    continue
                archive = record.get('result_archive')
                items.append(dict(id=path.stem, name=project["name"], revision=project["revision"],
                                  saved_at=record["saved_at"], body_count=len(project["bodies"]),
                                  filename=path.name, kind='optimization_result' if archive else 'project', result_archive=archive))
            except (ValueError, OSError, KeyError, TypeError):
                continue
        return sorted(items, key=lambda item:(item.get('result_archive') or {}).get('started_at', item['saved_at']), reverse=True)
