# Factwise Team Project Planner

This project implements the supplied `UserBase`, `TeamBase`, and
`ProjectBoardBase` APIs in [`planner.py`](./planner.py).  The `Planner` facade
exposes all APIs from one object, while `UserManager`, `TeamManager`, and
`ProjectBoardManager` can also be used independently.

## Design choices

- The public boundary remains JSON-in/JSON-out, matching the base classes.
- Records are stored in `db/planner.json`. Writes use a temporary file and an
  atomic replace, which keeps the local store valid if a write is interrupted.
- IDs are UUIDs and timestamps are UTC ISO-8601 strings.
- A team creator is automatically its first member. Tasks must be assigned to
  a member of the board's team. Closing a board is allowed only after every
  task is `COMPLETE`.
- Django is included as the required application framework dependency and its
  validation primitives are available to the implementation; persistence is
  intentionally file-based as required by the assignment.

## Usage

```python
from planner import Planner

planner = Planner()
user = planner.create_user('{"name":"alice","display_name":"Alice"}')
```

Install dependencies with `pip install -r requirements.txt`. Runtime data is
created under `db/`; board exports are written under `out/`.

## Run the web tool

Start the local Django server from this directory:

```powershell
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in a browser. The page provides forms for
creating users, teams, boards, and tasks, plus buttons for inspecting users
and teams. The **IDs & records** section displays every user ID, team ID, and
board ID needed by the forms. The JSON endpoints are under `/api/`; invalid JSON and invalid
domain operations return HTTP 400 responses with an `error` message.

## Submission archive

Create the final archive from this directory while excluding `.git`, `db`,
`out`, caches, and installed dependencies. For example, on PowerShell:

```powershell
Compress-Archive -Path planner.py,user_base.py,team_base.py,project_board_base.py,README.md,ProblemStatement.md,requirements.txt,__init__.py -DestinationPath factwise-planner.zip
```
