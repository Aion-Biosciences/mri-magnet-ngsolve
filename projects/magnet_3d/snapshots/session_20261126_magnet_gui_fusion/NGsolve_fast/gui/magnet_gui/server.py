"""Loopback-only GUI with managed, explicitly started local FEM jobs."""
from __future__ import annotations

import argparse
import copy
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import unquote, urlsplit
import webbrowser

from . import __version__
from .repository import Repository
from .schema import validate_project, project_digest
from .storage import ProjectStore

MAX_REQUEST = 12 * 1024 * 1024
GUI_ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("magnet_gui")


class App:
    def __init__(self, root, project_dir=None):
        self.root = Path(root).resolve()
        self.repository = Repository(self.root)
        self.projects = ProjectStore(project_dir or GUI_ROOT / "projects")
        self.geometry_lock = threading.Lock()
        self.cache = {}
        from .jobs import JobManager
        self.jobs = JobManager(self.root, self.validate, self.trusted_source, self.projects.directory)

    def trusted_source(self, project):
        source = project.get("source", {})
        if not isinstance(source, dict) or not source.get("run_id"):
            return None
        try:
            canonical = self.repository.load_case(source["run_id"])
            if source.get("hash") == canonical["source"]["hash"]:
                return canonical
        except (ValueError, KeyError, OSError, TypeError):
            pass
        return None

    def validate(self, project):
        errors = validate_project(project)
        if errors:
            return dict(status="failed", method="schema", issues=errors, pairs=[], input_hash=None)
        key = project_digest(project)
        with self.geometry_lock:
            if key in self.cache:
                return copy.deepcopy(self.cache[key])
            from .geometry import check_geometry
            started = time.monotonic()
            result = check_geometry(project, trusted_source=self.trusted_source(project))
            result["elapsed_s"] = time.monotonic() - started
            result["schema_errors"] = []
            self.cache[key] = copy.deepcopy(result)
            if len(self.cache) > 24:
                del self.cache[next(iter(self.cache))]
            return result

    def _array_generated(self, project, recipe):
        """Generate detached display geometry with the same ownership checks."""
        errors = validate_project(project)
        if errors:
            raise ValueError("\n".join(errors[:20]))
        from .array_recipe import generate_array, validate_recipe
        from .array_migration import initialize_recipe
        errors = validate_recipe(recipe)
        if errors:
            raise ValueError("\n".join(errors[:20]))
        baseline_recipe = project.get("array_recipe") or initialize_recipe(project)["recipe"]
        if set(recipe.get("managed_body_ids", [])) != set(baseline_recipe["managed_body_ids"]):
            raise ValueError("配列の置換対象が確定済み条件と一致しません。確定条件から候補を作り直してください。")
        candidate = generate_array(project, recipe)
        resolved = candidate["project"]
        errors = validate_project(resolved)
        if errors:
            raise ValueError("\n".join(errors[:20]))
        candidate["base_hash"] = project_digest(project)
        candidate["recipe_hash"] = project_digest(candidate["recipe"])
        return candidate

    def array_draft(self, project, recipe):
        """Unverified live display only: never call CAD or certify application."""
        candidate = self._array_generated(project, recipe)
        candidate["geometry_only"] = True
        candidate["applicable"] = False
        return candidate

    def array_candidate(self, project, recipe):
        """Build and verify a detached candidate; never saves or starts a solve."""
        candidate = self._array_generated(project, recipe)
        resolved = candidate["project"]
        candidate["validation"] = self.validate(resolved)
        candidate["envelope"] = None
        if candidate["recipe"]["clearance"]["check_mode"] == "full_rotation":
            candidate["envelope"] = self.envelope(resolved)
        candidate["applicable"] = candidate["validation"]["status"] == "passed" and (
            candidate["envelope"] is None or candidate["envelope"]["status"] in ("certified", "not_applicable"))
        return candidate

    def outer_generated(self, project, recipe):
        """Resize a detached outer group; preserve all accepted inner inputs."""
        errors = validate_project(project)
        if errors:
            raise ValueError("\n".join(errors[:20]))
        from .outer_magnets import resize_outer_magnets
        candidate = resize_outer_magnets(project, recipe)
        candidate["outer_rotation"] = candidate["summary"].get("outer_rotation")
        errors = validate_project(candidate["project"])
        if errors:
            raise ValueError("\n".join(errors[:20]))
        candidate["base_hash"] = project_digest(project)
        candidate["recipe_hash"] = project_digest(candidate["recipe"])
        return candidate

    def outer_candidate(self, project, recipe):
        candidate = self.outer_generated(project, recipe)
        candidate["validation"] = self.validate(candidate["project"])
        candidate["envelope"] = None
        if candidate["project"].get("array_recipe", {}).get("clearance", {}).get("check_mode") == "full_rotation":
            candidate["envelope"] = self.envelope(candidate["project"])
        candidate["applicable"] = candidate["validation"]["status"] == "passed" and (
            candidate["envelope"] is None or candidate["envelope"]["status"] in ("certified", "not_applicable"))
        return candidate

    def envelope(self, project):
        from .geometry import check_rotation_envelope
        with self.geometry_lock:
            return check_rotation_envelope(project, trusted_source=self.trusted_source(project))


class Handler(BaseHTTPRequestHandler):
    server_version = "MagnetStudio/" + __version__

    def __init__(self, *args, app, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def log_message(self, fmt, *args):
        LOG.info("%s %s", self.client_address[0], fmt % args)

    def _trusted_request(self, mutation=False):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return False
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{host}":
            return False
        if mutation and self.headers.get("Sec-Fetch-Site") == "cross-site":
            return False
        return True

    def _headers(self, code, mime, length):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()

    def _json(self, value, code=200):
        data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._headers(code, "application/json; charset=utf-8", len(data))
        self.wfile.write(data)

    def _file(self, path):
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(path.name)
        mime = {".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".css": "text/css"}.get(path.suffix.lower())
        mime = mime or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self._headers(200, mime, path.stat().st_size)
        with path.open("rb") as stream:
            while block := stream.read(128 * 1024):
                self.wfile.write(block)

    def _body(self):
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise ValueError("JSON request required")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= MAX_REQUEST:
            raise ValueError("Request size outside allowed range")
        def reject(value):
            raise ValueError(f"Non-finite JSON: {value}")
        result = json.loads(self.rfile.read(size).decode("utf-8"), parse_constant=reject)
        if not isinstance(result, dict):
            raise ValueError("JSON object required")
        return result

    def _discard_rejected_body(self):
        # On Windows, closing with unread request bytes can reset TCP before
        # the client receives the 403 response. Drain bounded bodies without
        # parsing them or performing any application operation.
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if not 0 < size <= MAX_REQUEST:
            return
        previous_timeout = self.connection.gettimeout()
        try:
            self.connection.settimeout(2)
            self.rfile.read(size)
        except OSError:
            pass
        finally:
            self.connection.settimeout(previous_timeout)

    def do_GET(self):
        try:
            if not self._trusted_request():
                return self._json({"error": "Local same-origin requests only"}, 403)
            path = unquote(urlsplit(self.path).path)
            parts = path.strip("/").split("/")
            if path == "/api/health":
                return self._json(dict(app="magnet-studio", version=__version__, scope="viewer-design-and-solver", solver_enabled=True, workspace=str(self.app.root),
                                       geometry_backend="Open CASCADE", project_directory=str(self.app.projects.directory)))
            if path == "/api/cases":
                return self._json(self.app.repository.list_cases())
            if path == '/api/jobs':
                return self._json(self.app.jobs.list())
            if len(parts) == 3 and parts[:2] == ['api', 'jobs']:
                return self._json(self.app.jobs.get(parts[2]))
            if len(parts) == 3 and parts[:2] == ["api", "cases"]:
                return self._json(self.app.repository.load_case(parts[2]))
            if len(parts) == 3 and parts[:2] == ["api", "results"]:
                result = self.app.repository.results(parts[2])
                if parts[2].startswith('gui_'):
                    result.update(self.app.jobs.result_archive.status(self.app.jobs._run(parts[2])))
                return self._json(result)
            if len(parts) == 4 and parts[:2] == ["api", "fields"]:
                return self._json(self.app.repository.field(parts[2], parts[3]))
            if len(parts) == 5 and parts[:2] == ["api", "cases"] and parts[3] == "assets":
                return self._file(self.app.repository.asset_path(parts[2], parts[4]))
            if path == "/api/projects":
                for error in self.app.jobs.result_archive.backfill():
                    LOG.warning('%s: %s', error['job_id'], error['error'])
                return self._json(self.app.projects.list())
            if len(parts) == 3 and parts[:2] == ["api", "projects"]:
                return self._json(self.app.projects.load(parts[2]))
            if path.startswith("/api/"):
                return self._json({"error": "Unknown operation"}, 404)
            if path.startswith("/vendor/three/"):
                root = (GUI_ROOT / "node_modules/three").resolve()
                relative = path.removeprefix("/vendor/three/")
                if not (relative.startswith("build/") or relative.startswith("examples/jsm/")):
                    raise ValueError("Unknown asset")
            else:
                root = (GUI_ROOT / "web").resolve()
                relative = path.lstrip("/") or "index.html"
            target = (root / relative).resolve()
            if not target.is_relative_to(root):
                raise ValueError("Invalid asset path")
            return self._file(target)
        except (FileNotFoundError, KeyError) as exc:
            self._json({"error": f"見つかりません: {exc}"}, 404)
        except (ValueError, TypeError) as exc:
            self._json({"error": str(exc)}, 400)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:
            LOG.exception("GET failed")
            self._json({"error": f"読込に失敗しました: {exc}"}, 500)

    def do_POST(self):
        try:
            if not self._trusted_request(mutation=True):
                self._discard_rejected_body()
                return self._json({"error": "Local same-origin requests only"}, 403)
            path = urlsplit(self.path).path
            data = self._body()
            parts = path.strip('/').split('/')
            if path == '/api/jobs':
                return self._json(self.app.jobs.start(data['project'], data['mode'], data.get('options')), 202)
            if len(parts) == 4 and parts[:2] == ['api', 'jobs'] and parts[3] == 'cancel':
                return self._json(self.app.jobs.cancel(parts[2]))
            if path == "/api/outer/initialize":
                errors = validate_project(data["project"])
                if errors:
                    return self._json({"error": "\n".join(errors[:20])}, 422)
                from .outer_magnets import describe_outer_magnets
                return self._json(describe_outer_magnets(data["project"]))
            if path in ("/api/outer/draft", "/api/outer/preview", "/api/outer/apply"):
                try:
                    if path.endswith("/draft"):
                        candidate = self.app.outer_generated(data["project"], data["recipe"])
                        return self._json({**candidate, "geometry_only": True, "applicable": False})
                    candidate = self.app.outer_candidate(data["project"], data["recipe"])
                except (ValueError, TypeError, KeyError) as exc:
                    return self._json({"error": str(exc), "applicable": False}, 422)
                if path.endswith("/apply") and not candidate["applicable"]:
                    return self._json({**candidate, "rejected": True,
                                       "error": "外側磁石の干渉・隙間・支持条件を満たさないため適用できません。候補の診断を確認してください。"}, 409)
                return self._json(candidate)
            if path == "/api/array/initialize":
                project = data["project"]
                errors = validate_project(project)
                if errors:
                    return self._json({"error": "\n".join(errors[:20])}, 422)
                from .array_migration import initialize_recipe
                return self._json(initialize_recipe(project))
            if path == "/api/array/draft":
                try:
                    return self._json(self.app.array_draft(data["project"], data["recipe"]))
                except (ValueError, TypeError, KeyError) as exc:
                    return self._json({"error": str(exc), "geometry_only": True,
                                       "applicable": False}, 422)
            if path in ("/api/array/preview", "/api/array/apply"):
                candidate = self.app.array_candidate(data["project"], data["recipe"])
                if path.endswith("/apply") and not candidate["applicable"]:
                    return self._json({**candidate, "rejected": True,
                                       "error": "配置条件を満たさないため適用できません。候補の診断を確認してください。"}, 409)
                return self._json(candidate)
            if path == "/api/validate":
                return self._json(self.app.validate(data["project"]))
            if path == "/api/envelope":
                project = data["project"]
                errors = validate_project(project)
                if errors:
                    return self._json({"error": "\n".join(errors[:20])}, 422)
                return self._json(self.app.envelope(project))
            if path == "/api/import":
                project = data["project"]
                if project.get("format") == "magnet-studio-project":
                    project = project["project"]
                errors = validate_project(project)
                if errors:
                    return self._json({"error": "\n".join(errors[:20]), "errors": errors}, 422)
                return self._json({"project": project, "errors": []})
            if path == "/api/edit":
                original = data["project"]
                errors = validate_project(original)
                if errors:
                    return self._json({"error": "\n".join(errors[:20])}, 422)
                from .geometry import edit_project
                project = edit_project(original, data["command"], trusted_source=self.app.trusted_source(original))
                errors = validate_project(project)
                if errors:
                    return self._json({"error": "\n".join(errors[:20])}, 422)
                validation = self.app.validate(project) if data.get("guard", True) else None
                if validation and validation["status"] != "passed":
                    return self._json({"error": "干渉防止により変更を取り消しました。診断を確認してください。", "validation": validation, "rejected": True}, 409)
                envelope = None
                if validation and project.get("array_recipe", {}).get("clearance", {}).get("check_mode") == "full_rotation":
                    envelope = self.app.envelope(project)
                    if envelope["status"] not in ("certified", "not_applicable"):
                        return self._json({"error": "変更後の全回転範囲を保証できないため、変更を取り消しました。", "validation": validation,
                                           "envelope": envelope, "rejected": True}, 409)
                return self._json({"project": project, "validation": validation, "envelope": envelope})
            if path == "/api/projects":
                return self._json(self.app.projects.save(data["project"], data.get("name")), 201)
            return self._json({"error": "Unknown operation"}, 404)
        except (ValueError, TypeError, KeyError) as exc:
            self._json({"error": str(exc)}, 400)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:
            LOG.exception("POST failed")
            self._json({"error": f"操作に失敗しました: {exc}"}, 500)


def make_server(root, port=8768, project_dir=None):
    app = App(root, project_dir)
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, app=app))
    server.daemon_threads = True
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=GUI_ROOT.parent)
    parser.add_argument("--port", type=int, default=8768)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--project-dir", type=Path)
    args = parser.parse_args(argv)
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    logs = GUI_ROOT / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(logs / "server.log", encoding="utf-8")])
    server = make_server(args.root, args.port, args.project_dir)
    url = f"http://127.0.0.1:{server.server_port}/"
    LOG.info("Started %s; explicit local FEM job API enabled", url)
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
