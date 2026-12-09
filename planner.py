"""Concrete implementation of the Factwise team project planner APIs.

The public API deliberately accepts and returns JSON strings, as required by
the supplied base classes.  A small JSON document is used for local
persistence; writes are atomic so a process interruption cannot leave a
partially-written database file.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List

from django.core.exceptions import ValidationError

try:  # Support both direct-module and package imports.
    from .project_board_base import ProjectBoardBase
    from .team_base import TeamBase
    from .user_base import UserBase
except ImportError:  # pragma: no cover - used when executed from this folder.
    from project_board_base import ProjectBoardBase
    from team_base import TeamBase
    from user_base import UserBase


_ROOT = Path(__file__).resolve().parent
_DB_FILE = _ROOT / "db" / "planner.json"
_OUT_DIR = _ROOT / "out"
_STATUSES = {"OPEN", "IN_PROGRESS", "COMPLETE"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _id() -> str:
    return str(uuid.uuid4())


class _Store:
    """Thread-safe JSON persistence shared by all manager instances."""

    def __init__(self, path: Path = _DB_FILE) -> None:
        self.path = path
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> Dict[str, List[Dict[str, Any]]]:
        with self._lock:
            if not self.path.exists():
                return {"users": [], "teams": [], "boards": [], "tasks": []}
            try:
                with self.path.open(encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError("Planner database is unreadable") from exc
            return {key: list(data.get(key, [])) for key in ("users", "teams", "boards", "tasks")}

    def save(self, data: Dict[str, List[Dict[str, Any]]]) -> None:
        with self._lock:
            fd, temporary = tempfile.mkstemp(prefix="planner-", suffix=".json", dir=self.path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, indent=2)
                    handle.write("\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, self.path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)


class _Api:
    def __init__(self, store: _Store | None = None) -> None:
        self._store = store or _Store()

    @staticmethod
    def _request(request: str) -> Dict[str, Any]:
        if not isinstance(request, str):
            raise ValueError("request must be a JSON string")
        try:
            value = json.loads(request)
        except json.JSONDecodeError as exc:
            raise ValueError("request must contain valid JSON") from exc
        if not isinstance(value, dict):
            raise ValueError("request JSON must be an object")
        return value

    @staticmethod
    def _required(data: Dict[str, Any], field: str) -> Any:
        if field not in data:
            raise ValueError(f"missing required field: {field}")
        return data[field]

    @staticmethod
    def _text(value: Any, field: str, maximum: int) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string")
        if len(value) > maximum:
            raise ValueError(f"{field} cannot exceed {maximum} characters")
        return value

    @staticmethod
    def _find(items: Iterable[Dict[str, Any]], item_id: Any, kind: str) -> Dict[str, Any]:
        for item in items:
            if item.get("id") == item_id:
                return item
        raise ValueError(f"unknown {kind} id: {item_id}")

    @staticmethod
    def _result(value: Any) -> str:
        return json.dumps(value, separators=(",", ":"))

    @staticmethod
    def _validate_list(value: Any, field: str) -> List[str]:
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError(f"{field} must be a list of ids")
        if len(value) > 50:
            raise ValueError(f"a maximum of 50 users can be changed at once")
        if len(value) != len(set(value)):
            raise ValueError(f"{field} cannot contain duplicate ids")
        return value


class UserManager(_Api, UserBase):
    def create_user(self, request: str) -> str:
        body = self._request(request)
        name = self._text(self._required(body, "name"), "name", 64)
        display = self._text(self._required(body, "display_name"), "display_name", 128)
        data = self._store.load()
        if any(user["name"] == name for user in data["users"]):
            raise ValueError("user name must be unique")
        user = {"id": _id(), "name": name, "display_name": display, "creation_time": _now()}
        data["users"].append(user)
        self._store.save(data)
        return self._result({"id": user["id"]})

    def list_users(self) -> str:
        data = self._store.load()
        return self._result([{k: user[k] for k in ("name", "display_name", "creation_time")} for user in data["users"]])

    def describe_user(self, request: str) -> str:
        data = self._store.load()
        user = self._find(data["users"], self._required(self._request(request), "id"), "user")
        return self._result({k: user[k] for k in ("name", "display_name", "creation_time")})

    def update_user(self, request: str) -> str:
        body = self._request(request)
        data = self._store.load()
        user = self._find(data["users"], self._required(body, "id"), "user")
        changes = self._required(body, "user")
        if not isinstance(changes, dict):
            raise ValueError("user must be an object")
        if "name" in changes and changes["name"] != user["name"]:
            raise ValueError("user name cannot be updated")
        if "display_name" in changes:
            user["display_name"] = self._text(changes["display_name"], "display_name", 128)
        self._store.save(data)
        return self._result({})

    def get_user_teams(self, request: str) -> str:
        data = self._store.load()
        user_id = self._required(self._request(request), "id")
        self._find(data["users"], user_id, "user")
        return self._result([{k: team[k] for k in ("name", "description", "creation_time")} for team in data["teams"] if user_id in team["users"]])


class TeamManager(_Api, TeamBase):
    def create_team(self, request: str) -> str:
        body = self._request(request)
        name = self._text(self._required(body, "name"), "name", 64)
        description = self._text(self._required(body, "description"), "description", 128)
        admin = self._required(body, "admin")
        data = self._store.load()
        self._find(data["users"], admin, "user")
        if any(team["name"] == name for team in data["teams"]):
            raise ValueError("team name must be unique")
        team = {"id": _id(), "name": name, "description": description, "creation_time": _now(), "admin": admin, "users": [admin]}
        data["teams"].append(team)
        self._store.save(data)
        return self._result({"id": team["id"]})

    def list_teams(self) -> str:
        data = self._store.load()
        return self._result([{k: team[k] for k in ("name", "description", "creation_time", "admin")} for team in data["teams"]])

    def describe_team(self, request: str) -> str:
        data = self._store.load()
        team = self._find(data["teams"], self._required(self._request(request), "id"), "team")
        return self._result({k: team[k] for k in ("name", "description", "creation_time", "admin")})

    def update_team(self, request: str) -> str:
        body = self._request(request)
        data = self._store.load()
        team = self._find(data["teams"], self._required(body, "id"), "team")
        changes = self._required(body, "team")
        if not isinstance(changes, dict):
            raise ValueError("team must be an object")
        if "name" in changes:
            name = self._text(changes["name"], "name", 64)
            if name != team["name"] and any(other["name"] == name for other in data["teams"]):
                raise ValueError("team name must be unique")
            team["name"] = name
        if "description" in changes:
            team["description"] = self._text(changes["description"], "description", 128)
        if "admin" in changes:
            self._find(data["users"], changes["admin"], "user")
            team["admin"] = changes["admin"]
            if changes["admin"] not in team["users"]:
                team["users"].append(changes["admin"])
        self._store.save(data)
        return self._result({})

    def add_users_to_team(self, request: str) -> str:
        return self._change_members(request, add=True)

    def remove_users_from_team(self, request: str) -> str:
        return self._change_members(request, add=False)

    def _change_members(self, request: str, add: bool) -> str:
        body = self._request(request)
        data = self._store.load()
        team = self._find(data["teams"], self._required(body, "id"), "team")
        users = self._validate_list(self._required(body, "users"), "users")
        for user_id in users:
            self._find(data["users"], user_id, "user")
        if add and len(set(team["users"]) | set(users)) > 50:
            raise ValueError("a team cannot contain more than 50 users")
        if not add and team["admin"] in users:
            raise ValueError("team admin cannot be removed")
        team["users"] = list(dict.fromkeys(team["users"] + users)) if add else [u for u in team["users"] if u not in users]
        self._store.save(data)
        return self._result({})

    def list_team_users(self, request: str) -> str:
        data = self._store.load()
        team = self._find(data["teams"], self._required(self._request(request), "id"), "team")
        users = {user["id"]: user for user in data["users"]}
        return self._result([{k: users[user_id][k] for k in ("id", "name", "display_name")} for user_id in team["users"]])


class ProjectBoardManager(_Api, ProjectBoardBase):
    def create_board(self, request: str) -> str:
        body = self._request(request)
        name = self._text(self._required(body, "name"), "name", 64)
        description = self._text(self._required(body, "description"), "description", 128)
        team_id = self._required(body, "team_id")
        data = self._store.load()
        self._find(data["teams"], team_id, "team")
        if any(board["team_id"] == team_id and board["name"] == name for board in data["boards"]):
            raise ValueError("board name must be unique for a team")
        board = {"id": _id(), "name": name, "description": description, "team_id": team_id, "creation_time": _now(), "status": "OPEN", "end_time": None}
        data["boards"].append(board)
        self._store.save(data)
        return self._result({"id": board["id"]})

    def close_board(self, request: str) -> str:
        data = self._store.load()
        board = self._find(data["boards"], self._required(self._request(request), "id"), "board")
        if board["status"] == "CLOSED":
            raise ValueError("board is already closed")
        if any(task["board_id"] == board["id"] and task["status"] != "COMPLETE" for task in data["tasks"]):
            raise ValueError("all tasks must be complete before closing a board")
        board["status"], board["end_time"] = "CLOSED", _now()
        self._store.save(data)
        return self._result({})

    def add_task(self, request: str) -> str:
        body = self._request(request)
        title = self._text(self._required(body, "title"), "title", 64)
        description = self._text(self._required(body, "description"), "description", 128)
        board_id = self._required(body, "board_id")
        user_id = self._required(body, "user_id")
        data = self._store.load()
        board = self._find(data["boards"], board_id, "board")
        team = self._find(data["teams"], board["team_id"], "team")
        self._find(data["users"], user_id, "user")
        if board["status"] != "OPEN":
            raise ValueError("tasks can only be added to open boards")
        if user_id not in team["users"]:
            raise ValueError("task user must be a member of the board team")
        if any(task["board_id"] == board_id and task["title"] == title for task in data["tasks"]):
            raise ValueError("task title must be unique for a board")
        task = {"id": _id(), "board_id": board_id, "title": title, "description": description, "user_id": user_id, "creation_time": _now(), "status": "OPEN"}
        data["tasks"].append(task)
        self._store.save(data)
        return self._result({"id": task["id"]})

    def update_task_status(self, request: str) -> str:
        body = self._request(request)
        data = self._store.load()
        task = self._find(data["tasks"], self._required(body, "id"), "task")
        status = self._required(body, "status")
        if status not in _STATUSES:
            raise ValueError("status must be OPEN, IN_PROGRESS, or COMPLETE")
        board = self._find(data["boards"], task["board_id"], "board")
        if board["status"] != "OPEN":
            raise ValueError("tasks on a closed board cannot be updated")
        task["status"] = status
        self._store.save(data)
        return self._result({})

    def list_boards(self, request: str) -> str:
        data = self._store.load()
        team_id = self._required(self._request(request), "id")
        self._find(data["teams"], team_id, "team")
        return self._result([{"id": board["id"], "name": board["name"]} for board in data["boards"] if board["team_id"] == team_id and board["status"] == "OPEN"])

    def export_board(self, request: str) -> str:
        data = self._store.load()
        board = self._find(data["boards"], self._required(self._request(request), "id"), "board")
        users = {user["id"]: user for user in data["users"]}
        tasks = [task for task in data["tasks"] if task["board_id"] == board["id"]]
        lines = [f"BOARD: {board['name']}", "=" * (len(board["name"]) + 7), f"Description: {board['description']}", f"Status: {board['status']}", f"Created: {board['creation_time']}"]
        if board["end_time"]:
            lines.append(f"Closed: {board['end_time']}")
        lines.extend(["", "TASKS", "-----"])
        for task in tasks:
            assignee = users.get(task["user_id"], {}).get("display_name", task["user_id"])
            lines.extend([f"[{task['status']}] {task['title']}", f"  Assignee: {assignee}", f"  Description: {task['description']}", f"  Created: {task['creation_time']}", ""])
        _OUT_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{board['id']}.txt"
        (_OUT_DIR / filename).write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return self._result({"out_file": filename})


class Planner(UserManager, TeamManager, ProjectBoardManager):
    """Facade exposing all planner APIs from one object."""

    def __init__(self, store: _Store | None = None) -> None:
        _Api.__init__(self, store)


User = UserManager
Team = TeamManager
ProjectBoard = ProjectBoardManager

__all__ = ["Planner", "UserManager", "TeamManager", "ProjectBoardManager", "User", "Team", "ProjectBoard"]
