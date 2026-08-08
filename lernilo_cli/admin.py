from typing import Annotated, Optional

from rich import print as rich_print
from rich.table import Table
from typer import Typer, Option, Exit, Argument

from .connection import RefreshTokenSession
from .shared import (
    print_user, handle_response, check_update_dict,
    load_session
)
from .validators import (
    check_email, check_password, check_name,
    check_optional_email, check_optional_password, check_optional_name,
    check_uuid
)

admin = Typer(name="Admin", help="Admin Access")
admin_users = Typer(name="User Manager", help="Manages users")


# ============ USER MANAGEMENT ============

@admin_users.command("register", help="Registers a new user")
def register(
        email: Annotated[str, Option(prompt=True, callback=check_email)],
        password: Annotated[
            str, Option(prompt=True, confirmation_prompt=True, hide_input=True, callback=check_password)],
        name: Annotated[str, Option(prompt=True, callback=check_name)],
        lang: Annotated[str, Option(help="The language code")] = "eng",
        superuser: Annotated[bool, Option("--superuser/--no-superuser", help="Grant superuser privileges")] = False,
):
    """Register a new user (admin only)."""
    session = load_session()

    r = session.post("/admin/register", json=dict(
        password=password, email=email, is_superuser=superuser, name=name, lang=lang))
    handle_response(r, print_user)


def load_users(session: RefreshTokenSession, email: str | None = None, limit: int = 100, offset: int = 0):
    """Load users from the API."""
    params = {"limit": limit, "offset": offset}
    if email is not None:
        params["email"] = email
    r = session.get("/admin/users", params=params)
    r.raise_for_status()
    return r.json()


@admin_users.command("list", help="List all users")
def list_users(
        limit: Annotated[int, Option(help="Maximum number of users to return")] = 100,
        offset: Annotated[int, Option(help="Number of users to skip")] = 0,
        email: Annotated[Optional[str], Option(help="Filter by email")] = None
):
    """List all users with optional filtering."""
    session = load_session()

    table = Table("Name", "Email", "Language", "IsSuperuser", "ID")
    users_data = load_users(session, email=email, limit=limit, offset=offset)
    for user in users_data.get("users", []):
        table.add_row(
            user.get("name", "N/A"),
            user.get("email", "N/A"),
            user.get("lang", "N/A"),
            str(user.get("is_superuser", False)),
            user.get("id", "N/A")
        )

    rich_print(table)
    print(f"Total: {users_data.get('count', len(users_data.get('users', [])))}")


@admin_users.command("get", help="Get a specific user by ID")
def get_user(
        user_id: Annotated[str, Argument(callback=check_uuid, help="User UUID")]
):
    """Get details of a specific user."""
    session = load_session()
    r = session.get(f"/admin/users/{user_id}")
    handle_response(r, print_user)


def _update_user(session, user_id, password, name, email, lang, is_superuser):
    update_dict = {}
    if password is not None:
        update_dict["password"] = password
    if name is not None:
        update_dict["name"] = name
    if email is not None:
        update_dict["email"] = email
    if lang is not None:
        update_dict["lang"] = lang
    if is_superuser is not None:
        update_dict["is_superuser"] = is_superuser

    check_update_dict(update_dict)

    r = session.patch(f"/admin/users/{user_id}", json=update_dict)
    handle_response(r, print_user)


@admin_users.command("update", help="Update a user")
def update_user(
        user_id: Annotated[str, Argument(callback=check_uuid, help="User UUID to update")],
        email: Annotated[Optional[str], Option(callback=check_optional_email, help="New email")] = None,
        password: Annotated[Optional[str], Option(callback=check_optional_password, help="New password")] = None,
        name: Annotated[Optional[str], Option(callback=check_optional_name, help="New name")] = None,
        lang: Annotated[Optional[str], Option(help="New language")] = None,
        is_superuser: Annotated[Optional[bool], Option("--superuser/--no-superuser", help="Superuser status")] = None
):
    """Update an existing user."""
    session = load_session()

    _update_user(session, user_id, password, name, email, lang, is_superuser)


@admin_users.command("update-by-email", help="Update a user by email")
def update_user_by_email(
        current_email: Annotated[str, Option(prompt=True, callback=check_email, help="Current email of the user")],
        email: Annotated[Optional[str], Option(callback=check_optional_email, help="New email")] = None,
        password: Annotated[Optional[str], Option(callback=check_optional_password, help="New password")] = None,
        name: Annotated[Optional[str], Option(callback=check_optional_name, help="New name")] = None,
        lang: Annotated[Optional[str], Option(help="New language")] = None,
        is_superuser: Annotated[Optional[bool], Option("--superuser/--no-superuser", help="Superuser status")] = None
):
    """Update an existing user by looking up their email."""
    session = load_session()

    # Find user by email
    users_data = load_users(session, email=current_email)
    users = users_data.get("users", [])
    if not users:
        print(f"No user found with email: {current_email}")
        raise Exit(1)

    user_id = users[0]["id"]

    _update_user(session, user_id, password, name, email, lang, is_superuser)


@admin_users.command("delete", help="Delete a user")
def delete_user(
        user_id: Annotated[str, Argument(callback=check_uuid, help="User UUID to delete")],
        force: Annotated[bool, Option("--force", "-f", help="Skip confirmation")] = False
):
    """Delete a user by ID."""
    session = load_session()

    if not force:
        # Get user info first
        r = session.get(f"/admin/users/{user_id}")
        if r.status_code == 200:
            user = r.json()
            confirm = input(f"Are you sure you want to delete user '{user.get('email', user_id)}'? [y/N]: ")
            if confirm.lower() != 'y':
                print("Cancelled.")
                raise Exit()
        else:
            print(f"User not found: {user_id}")
            raise Exit(1)

    r = session.delete(f"/admin/users/{user_id}")
    if 200 <= r.status_code <= 299:
        print(f"User {user_id} deleted successfully.")
        raise Exit()
    handle_response(r, lambda _: None)


# Register all sub-typers
admin.add_typer(admin_users, name="users", help="Manages users")
