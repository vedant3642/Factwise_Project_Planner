from django.urls import path

from .views import (
    add_members,
    add_task,
    close_board,
    create_board,
    create_team,
    create_user,
    export_board,
    index,
    list_boards_details,
    list_boards,
    list_teams_details,
    list_team_users,
    list_teams,
    list_users_details,
    list_users,
    remove_members,
    update_task_status,
)


urlpatterns = [
    path("", index, name="index"),
    path("api/users", list_users, name="list-users"),
    path("api/users/details", list_users_details, name="list-user-details"),
    path("api/users/create", create_user, name="create-user"),
    path("api/teams", list_teams, name="list-teams"),
    path("api/teams/details", list_teams_details, name="list-team-details"),
    path("api/teams/create", create_team, name="create-team"),
    path("api/teams/<str:team_id>/users", list_team_users, name="list-team-users"),
    path("api/teams/<str:team_id>/users/add", add_members, name="add-members"),
    path("api/teams/<str:team_id>/users/remove", remove_members, name="remove-members"),
    path("api/boards", list_boards, name="list-boards"),
    path("api/boards/details", list_boards_details, name="list-board-details"),
    path("api/boards/create", create_board, name="create-board"),
    path("api/boards/<str:board_id>/close", close_board, name="close-board"),
    path("api/boards/<str:board_id>/export", export_board, name="export-board"),
    path("api/tasks/create", add_task, name="add-task"),
    path("api/tasks/<str:task_id>/status", update_task_status, name="update-task-status"),
]
