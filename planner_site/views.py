import json
from functools import wraps
from typing import Any, Callable

from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from planner import Planner


planner = Planner()


def _error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": message}, status=status)


def _body(request: HttpRequest) -> dict[str, Any]:
    if request.content_type != "application/json":
        raise ValueError("Content-Type must be application/json")
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("request body must contain valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("request body must be a JSON object")
    return payload


def _run(call: Callable[[], str]) -> JsonResponse:
    try:
        result = json.loads(call())
        # Django defaults ``safe=True``, which rejects valid JSON arrays.
        # Several read APIs intentionally return lists.
        return JsonResponse(result, safe=isinstance(result, dict))
    except (ValueError, ValidationError, KeyError, TypeError) as exc:
        return _error(str(exc))
    except RuntimeError as exc:
        return _error(str(exc), 500)


def _json_api(view: Callable[..., JsonResponse]) -> Callable[..., JsonResponse]:
    @wraps(view)
    @csrf_exempt
    def wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        try:
            return view(request, *args, **kwargs)
        except (ValueError, ValidationError, KeyError, TypeError) as exc:
            return _error(str(exc))

    return wrapped


def index(request: HttpRequest) -> HttpResponse:
    return render(request, "index.html")


@_json_api
def list_users(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        return _error("method not allowed", 405)
    return _run(planner.list_users)


@_json_api
def list_users_details(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        return _error("method not allowed", 405)
    users = planner._store.load()["users"]
    return JsonResponse(users, safe=False)


@_json_api
def create_user(request: HttpRequest) -> JsonResponse:
    return _run(lambda: planner.create_user(json.dumps(_body(request))))


@_json_api
def list_teams(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        return _error("method not allowed", 405)
    return _run(planner.list_teams)


@_json_api
def list_teams_details(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        return _error("method not allowed", 405)
    teams = planner._store.load()["teams"]
    return JsonResponse(teams, safe=False)


@_json_api
def create_team(request: HttpRequest) -> JsonResponse:
    return _run(lambda: planner.create_team(json.dumps(_body(request))))


@_json_api
def list_team_users(request: HttpRequest, team_id: str) -> JsonResponse:
    return _run(lambda: planner.list_team_users(json.dumps({"id": team_id})))


@_json_api
def add_members(request: HttpRequest, team_id: str) -> JsonResponse:
    body = _body(request)
    body["id"] = team_id
    return _run(lambda: planner.add_users_to_team(json.dumps(body)))


@_json_api
def remove_members(request: HttpRequest, team_id: str) -> JsonResponse:
    body = _body(request)
    body["id"] = team_id
    return _run(lambda: planner.remove_users_from_team(json.dumps(body)))


@_json_api
def list_boards(request: HttpRequest) -> JsonResponse:
    team_id = request.GET.get("team_id")
    if not team_id:
        return _error("team_id query parameter is required")
    return _run(lambda: planner.list_boards(json.dumps({"id": team_id})))


@_json_api
def list_boards_details(request: HttpRequest) -> JsonResponse:
    if request.method != "GET":
        return _error("method not allowed", 405)
    team_id = request.GET.get("team_id")
    boards = planner._store.load()["boards"]
    if team_id:
        boards = [board for board in boards if board["team_id"] == team_id]
    return JsonResponse(boards, safe=False)


@_json_api
def create_board(request: HttpRequest) -> JsonResponse:
    return _run(lambda: planner.create_board(json.dumps(_body(request))))


@_json_api
def close_board(request: HttpRequest, board_id: str) -> JsonResponse:
    return _run(lambda: planner.close_board(json.dumps({"id": board_id})))


@_json_api
def export_board(request: HttpRequest, board_id: str) -> JsonResponse:
    return _run(lambda: planner.export_board(json.dumps({"id": board_id})))


@_json_api
def add_task(request: HttpRequest) -> JsonResponse:
    return _run(lambda: planner.add_task(json.dumps(_body(request))))


@_json_api
def update_task_status(request: HttpRequest, task_id: str) -> JsonResponse:
    body = _body(request)
    body["id"] = task_id
    return _run(lambda: planner.update_task_status(json.dumps(body)))
