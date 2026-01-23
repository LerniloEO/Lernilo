from typing import Annotated, Optional

from rich import print as rich_print
from rich.table import Table
from typer import Typer, Option, Exit, Argument

from .connection import RefreshTokenSession
from .load_session import load_session
from .shared import (
    print_user, print_vocab, print_list,
    handle_response, handle_delete_response,
    confirm_delete, check_update_dict
)
from .validators import (
    check_email, check_password, check_name,
    check_optional_email, check_optional_password, check_optional_name,
    check_uuid
)

admin = Typer(name="Admin", help="Admin Access")
admin_users = Typer(name="User Manager", help="Manages users")
admin_vocabs = Typer(name="Vocabulary Manager", help="Manages vocabularies")
admin_lists = Typer(name="List Manager", help="Manages vocabulary lists")



# ============ USER MANAGEMENT ============

@admin_users.command("register", help="Registers a new user")
def register(
        email: Annotated[str, Option(prompt=True, callback=check_email)],
        password: Annotated[
            str, Option(prompt=True, confirmation_prompt=True, hide_input=True, callback=check_password)],
        name: Annotated[str, Option(prompt=True, callback=check_name)],
        superuser: Annotated[bool, Option("--superuser/--no-superuser", help="Grant superuser privileges")] = False,
):
    """Register a new user (admin only)."""
    session = load_session()

    r = session.post("/admin/register", json=dict(
        password=password, email=email, is_superuser=superuser, name=name))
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

    table = Table("Name", "Email", "IsSuperuser", "ID")
    users_data = load_users(session, email=email, limit=limit, offset=offset)
    for user in users_data.get("users", []):
        table.add_row(
            user.get("name", "N/A"),
            user.get("email", "N/A"),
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


@admin_users.command("update", help="Update a user")
def update_user(
        user_id: Annotated[str, Argument(callback=check_uuid, help="User UUID to update")],
        email: Annotated[Optional[str], Option(callback=check_optional_email, help="New email")] = None,
        password: Annotated[Optional[str], Option(callback=check_optional_password, help="New password")] = None,
        name: Annotated[Optional[str], Option(callback=check_optional_name, help="New name")] = None,
        is_superuser: Annotated[Optional[bool], Option("--superuser/--no-superuser", help="Superuser status")] = None
):
    """Update an existing user."""
    session = load_session()

    update_dict = {}
    if password is not None:
        update_dict["password"] = password
    if name is not None:
        update_dict["name"] = name
    if email is not None:
        update_dict["email"] = email
    if is_superuser is not None:
        update_dict["is_superuser"] = is_superuser

    check_update_dict(update_dict)

    r = session.patch(f"/admin/users/{user_id}", json=update_dict)
    handle_response(r, print_user)


@admin_users.command("update-by-email", help="Update a user by email")
def update_user_by_email(
        current_email: Annotated[str, Option(prompt=True, callback=check_email, help="Current email of the user")],
        email: Annotated[Optional[str], Option(callback=check_optional_email, help="New email")] = None,
        password: Annotated[Optional[str], Option(callback=check_optional_password, help="New password")] = None,
        name: Annotated[Optional[str], Option(callback=check_optional_name, help="New name")] = None,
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

    update_dict = {}
    if password is not None:
        update_dict["password"] = password
    if name is not None:
        update_dict["name"] = name
    if email is not None:
        update_dict["email"] = email
    if is_superuser is not None:
        update_dict["is_superuser"] = is_superuser

    check_update_dict(update_dict)

    r = session.patch(f"/admin/users/{user_id}", json=update_dict)
    handle_response(r, print_user)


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


# ============ VOCABULARY MANAGEMENT ============

@admin_vocabs.command("list", help="List all vocabularies")
def list_vocabs(
        limit: Annotated[int, Option(help="Maximum number of vocabs to return")] = 100,
        offset: Annotated[int, Option(help="Number of vocabs to skip")] = 0,
        list_id: Annotated[Optional[str], Option(help="Filter by list ID")] = None
):
    """List all vocabularies with optional filtering."""
    session = load_session()

    params = {"limit": limit, "offset": offset}
    if list_id is not None:
        params["list_id"] = list_id

    r = session.get("/admin/vocabs", params=params)
    r.raise_for_status()
    vocabs = r.json()

    table = Table("ID", "Source", "Translation")
    for vocab in vocabs if isinstance(vocabs, list) else vocabs["vocabularies"]:
        table.add_row(
            vocab.get("id", "N/A"),
            vocab.get("source", "N/A"),
            vocab.get("translation", "N/A")
        )

    rich_print(table)


@admin_vocabs.command("get", help="Get a specific vocabulary")
def get_vocab(
        vocab_id: Annotated[str, Argument(callback=check_uuid, help="Vocabulary UUID")]
):
    """Get details of a specific vocabulary."""
    session = load_session()
    r = session.get(f"/admin/vocabs/{vocab_id}")
    handle_response(r, print_vocab)


@admin_vocabs.command("create", help="Create a new vocabulary")
def create_vocab(
        source: Annotated[str, Option(prompt=True, help="Source word/phrase")],
        translation: Annotated[str, Option(prompt=True, help="Translation")],
        list_id: Annotated[str, Option(prompt=True, callback=check_uuid, help="List UUID to add vocabulary to")]
):
    """Create a new vocabulary entry."""
    session = load_session()

    r = session.post("/admin/vocabs", json=dict(
        source=source, translation=translation, list_id=list_id))
    handle_response(r, print_vocab)


@admin_vocabs.command("update", help="Update a vocabulary")
def update_vocab(
        vocab_id: Annotated[str, Argument(callback=check_uuid, help="Vocabulary UUID to update")],
        source: Annotated[Optional[str], Option(help="New source word/phrase")] = None,
        translation: Annotated[Optional[str], Option(help="New translation")] = None,
        list_id: Annotated[Optional[str], Option(callback=check_uuid, help="New list ID")] = None
):
    """Update an existing vocabulary."""
    session = load_session()

    update_dict = {}
    if source is not None:
        update_dict["source"] = source
    if translation is not None:
        update_dict["translation"] = translation
    if list_id is not None:
        update_dict["list_id"] = list_id

    check_update_dict(update_dict)

    r = session.patch(f"/admin/vocabs/{vocab_id}", json=update_dict)
    handle_response(r, print_vocab)


@admin_vocabs.command("delete", help="Delete a vocabulary")
def delete_vocab(
        vocab_id: Annotated[str, Argument(callback=check_uuid, help="Vocabulary UUID to delete")],
        force: Annotated[bool, Option("--force", "-f", help="Skip confirmation")] = False
):
    """Delete a vocabulary by ID."""
    session = load_session()

    if not force:
        if not confirm_delete("vocabulary", vocab_id):
            print("Cancelled.")
            raise Exit()

    r = session.delete(f"/admin/vocabs/{vocab_id}")
    handle_delete_response(r, "Vocabulary", vocab_id)


# ============ LIST MANAGEMENT ============

@admin_lists.command("list", help="List all vocabulary lists")
def list_lists(
        limit: Annotated[int, Option(help="Maximum number of lists to return")] = 100,
        offset: Annotated[int, Option(help="Number of lists to skip")] = 0,
        user_id: Annotated[Optional[str], Option(help="Filter by user ID")] = None
):
    """List all vocabulary lists with optional filtering."""
    session = load_session()

    params = {"limit": limit, "offset": offset}
    if user_id is not None:
        params["user"] = user_id

    r = session.get("/admin/lists", params=params)
    r.raise_for_status()
    lists = r.json()

    table = Table("ID", "Name", "Owner ID")
    for lst in lists if isinstance(lists, list) else lists["lists"]:
        table.add_row(
            lst.get("name", "N/A"),
            lst.get("owner_id", "N/A"),
            lst.get("id", "N/A")
        )

    rich_print(table)


@admin_lists.command("get", help="Get a specific vocabulary list")
def get_list(
        list_id: Annotated[str, Argument(callback=check_uuid, help="List UUID")]
):
    """Get details of a specific vocabulary list."""
    session = load_session()
    r = session.get(f"/admin/lists/{list_id}")
    handle_response(r, print_list)


@admin_lists.command("create", help="Create a new vocabulary list")
def create_list(
        name: Annotated[str, Option(prompt=True, help="List name")],
        user_id: Annotated[Optional[str], Option(callback=check_uuid, help="Owner user ID (optional)")] = None
):
    """Create a new vocabulary list."""
    session = load_session()

    params = {}
    if user_id is not None:
        params["user_id"] = user_id

    r = session.post("/admin/lists", json=dict(name=name), params=params if params else None)
    handle_response(r, print_list)


@admin_lists.command("update", help="Update a vocabulary list")
def update_list(
        list_id: Annotated[str, Argument(callback=check_uuid, help="List UUID to update")],
        name: Annotated[Optional[str], Option(help="New list name")] = None
):
    """Update an existing vocabulary list."""
    session = load_session()

    update_dict = {}
    if name is not None:
        update_dict["name"] = name

    check_update_dict(update_dict)

    r = session.patch(f"/admin/lists/{list_id}", json=update_dict)
    handle_response(r, print_list)


@admin_lists.command("delete", help="Delete a vocabulary list")
def delete_list(
        list_id: Annotated[str, Argument(callback=check_uuid, help="List UUID to delete")],
        force: Annotated[bool, Option("--force", "-f", help="Skip confirmation")] = False
):
    """Delete a vocabulary list by ID."""
    session = load_session()

    if not force:
        if not confirm_delete("list", list_id):
            print("Cancelled.")
            raise Exit()

    r = session.delete(f"/admin/lists/{list_id}")
    handle_delete_response(r, "List", list_id)


# Register all sub-typers
admin.add_typer(admin_users, name="users", help="Manages users")
admin.add_typer(admin_vocabs, name="vocabs", help="Manages vocabularies")
admin.add_typer(admin_lists, name="lists", help="Manages vocabulary lists")
