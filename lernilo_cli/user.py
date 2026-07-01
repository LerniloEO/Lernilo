import json
from typing import Annotated, Optional

import requests
from rich import print as rich_print
from rich.table import Table
from typer import Typer, Option, Exit, Argument

from .shared import (
    print_user, print_vocab, print_list,
    handle_response, handle_delete_response,
    confirm_delete, check_update_dict,
    load_session
)
from .validators import (
    check_email, check_password, check_name,
    check_optional_email, check_optional_name,
    check_uuid
)

users = Typer(name="user", help="Users access to everything")
account = Typer(name="Account Manager", help="Manages user account")
vocabs = Typer(name="Vocabulary Manager", help="Manages vocabularies")
lists = Typer(name="List Manager", help="Manages vocabulary lists")
practice = Typer(name="Practice", help="Practice vocabulary")


# ============ ACCOUNT MANAGEMENT (No Auth Required for Signup) ============

@account.command("signup", help="Sign up for a new account")
def signup(
        email: Annotated[str, Option(prompt=True, callback=check_email)],
        password: Annotated[
            str, Option(prompt=True, confirmation_prompt=True, hide_input=True, callback=check_password)],
        name: Annotated[str, Option(prompt=True, callback=check_name)]
):
    """Sign up for a new account (no authentication required)."""
    session = load_session()
    r = requests.post(f"{session.base_url}/login/signup", json=dict(
        password=password, email=email, name=name))
    handle_response(r, print_user)


@account.command("me", help="Get current user information")
def get_me():
    """Get information about the current logged-in user."""
    session = load_session()
    r = session.get("/me")
    handle_response(r, print_user)


@account.command("update", help="Update current user information")
def update_me(
        name: Annotated[Optional[str], Option(callback=check_optional_name, help="New display name")] = None,
        email: Annotated[Optional[str], Option(callback=check_optional_email, help="New email")] = None
):
    """Update the current user's information."""
    session = load_session()

    update_dict = {}
    if name is not None:
        update_dict["name"] = name
    if email is not None:
        update_dict["email"] = email

    check_update_dict(update_dict)

    r = session.patch("/me", json=update_dict)
    handle_response(r, print_user)


@account.command("change-password", help="Change password")
def change_password(
        current_password: Annotated[
            str, Option(prompt=True, hide_input=True, callback=check_password, help="Current password")],
        new_password: Annotated[
            str, Option(prompt=True, confirmation_prompt=True, hide_input=True, callback=check_password,
                        help="New password")]
):
    """Change the current user's password."""
    session = load_session()

    r = session.post("/login/change-password", json=dict(
        current_password=current_password, new_password=new_password))
    if 200 <= r.status_code <= 299:
        print("Password changed successfully.")
        raise Exit()
    handle_response(r, lambda _: None)


@account.command("delete", help="Delete current user account")
def delete_me(
        force: Annotated[bool, Option("--force", "-f", help="Skip confirmation")] = False
):
    """Delete the current user's account."""
    session = load_session()

    if not force:
        confirm = input("Are you sure you want to delete your account? This cannot be undone. [y/N]: ")
        if confirm.lower() != 'y':
            print("Cancelled.")
            raise Exit()

    r = session.delete("/me")
    if 200 <= r.status_code <= 299:
        print("Account deleted successfully.")
        raise Exit()
    handle_response(r, lambda _: None)


# ============ VOCABULARY MANAGEMENT ============

@vocabs.command("list", help="List all your vocabularies")
def list_vocabs(
        limit: Annotated[int, Option(help="Maximum number of vocabs to return")] = 100,
        offset: Annotated[int, Option(help="Number of vocabs to skip")] = 0,
        list_id: Annotated[Optional[str], Option(callback=check_uuid, help="Filter by list ID")] = None
):
    """List all vocabularies for the current user."""
    session = load_session()

    params = {"limit": limit, "offset": offset}
    if list_id is not None:
        params["list_id"] = list_id

    r = session.get("/vocabs", params=params)
    r.raise_for_status()
    vocabs_data = r.json()

    table = Table("ID", "Source", "Translation")
    items = vocabs_data if isinstance(vocabs_data, list) else vocabs_data["vocabularies"]
    for vocab in items:
        table.add_row(
            vocab.get("source", "N/A"),
            vocab.get("translation", "N/A"),
            vocab.get("id", "N/A")
        )

    rich_print(table)


@vocabs.command("get", help="Get a specific vocabulary")
def get_vocab(
        vocab_id: Annotated[str, Argument(callback=check_uuid, help="Vocabulary UUID")]
):
    """Get details of a specific vocabulary."""
    session = load_session()
    r = session.get(f"/vocabs/{vocab_id}")
    handle_response(r, print_vocab)


@vocabs.command("create", help="Create a new vocabulary")
def create_vocab(
        source: Annotated[str, Option(prompt=True, help="Source word/phrase")],
        translation: Annotated[str, Option(prompt=True, help="Translation")],
        list_id: Annotated[str, Option(prompt=True, callback=check_uuid, help="List UUID to add vocabulary to")]
):
    """Create a new vocabulary entry."""
    session = load_session()

    r = session.post("/vocabs", json=dict(
        source=source, translation=translation, list_id=list_id))
    handle_response(r, print_vocab)


@vocabs.command("update", help="Update a vocabulary")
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

    r = session.patch(f"/vocabs/{vocab_id}", json=update_dict)
    handle_response(r, print_vocab)


@vocabs.command("delete", help="Delete a vocabulary")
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

    r = session.delete(f"/vocabs/{vocab_id}")
    handle_delete_response(r, "Vocabulary", vocab_id)


# ============ LIST MANAGEMENT ============

@lists.command("list", help="List all your vocabulary lists")
def list_lists(
        limit: Annotated[int, Option(help="Maximum number of lists to return")] = 100,
        offset: Annotated[int, Option(help="Number of lists to skip")] = 0
):
    """List all vocabulary lists for the current user."""
    session = load_session()

    params = {"limit": limit, "offset": offset}

    r = session.get("/lists", params=params)
    r.raise_for_status()
    lists_data = r.json()

    table = Table("ID", "Name")
    items = lists_data if isinstance(lists_data, list) else lists_data["lists"]
    for lst in items:
        table.add_row(
            lst.get("id", "N/A"),
            lst.get("name", "N/A")
        )

    rich_print(table)


@lists.command("get", help="Get a specific vocabulary list")
def get_list(
        list_id: Annotated[str, Argument(callback=check_uuid, help="List UUID")]
):
    """Get details of a specific vocabulary list."""
    session = load_session()
    r = session.get(f"/lists/{list_id}")
    handle_response(r, print_list)


@lists.command("create", help="Create a new vocabulary list")
def create_list(
        name: Annotated[str, Option(prompt=True, help="List name")]
):
    """Create a new vocabulary list."""
    session = load_session()

    r = session.post("/lists", json=dict(name=name))
    handle_response(r, print_list)


@lists.command("update", help="Update a vocabulary list")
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

    r = session.patch(f"/lists/{list_id}", json=update_dict)
    handle_response(r, print_list)


@lists.command("delete", help="Delete a vocabulary list")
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

    r = session.delete(f"/lists/{list_id}")
    handle_delete_response(r, "List", list_id)


# ============ PRACTICE ============

@practice.command("start", help="Start a practice session")
def start_practice(
        list_id: Annotated[str, Option(prompt=True, callback=check_uuid, help="Vocabulary list UUID to practice")]
):
    """Start a practice session for a vocabulary list."""
    session = load_session()

    r = session.get("/practice", params={"vocab_list_id": list_id})
    handle_response(r, handle_practice)


@practice.command("run", help="Start an interactive practice session.")
def run_practice(
        timeout: Annotated[int, Option(help="Socket timeout in seconds")] = 5
):
    """Start an interactive practice session."""
    from .practice import main as ws_main
    raise Exit(ws_main(timeout=timeout))


def input_int(prompt: str, le: int, gt: int = 0):
    while True:
        user_input = input(prompt)
        try:
            if gt < int(user_input) <= le:
                return int(user_input)
            else:
                print(f"Not in range: {gt} < input <= {le}")
        except ValueError:
            print("Please input a valid number!")


RATINGS = ("Wrong", "Partially correct", "Correct")


def validate_answer(answer, practice_type):
    session = load_session()
    r = session.post("/practice/check", json={"answer": answer, "practice_type": practice_type})
    handle_response(r, lambda rating: print(f"Rating: {RATINGS[rating]}"), exit_after_callback=False)


def handle_practice(practice_data):
    print(json.dumps(practice_data, indent=2))
    for part in practice_data:
        match part["type"]:
            case "multiple_choice":
                title = part["title"]
                options = part["options"]

                print(title)
                for i, option in enumerate(options, 1):
                    print(f"[{i}] {option:>2}")

                answer = options[input_int(">>> ", len(options)) - 1]
                validate_answer(answer, part)

            case _:
                print(f"Unknown type: {part["type"]!r}. Skipping.")

    raise Exit()


# Register all sub-typers
users.add_typer(account, name="account", help="Manages the user's account")
users.add_typer(vocabs, name="vocabs", help="Manages vocabularies")
users.add_typer(lists, name="lists", help="Manages vocabulary lists")
users.add_typer(practice, name="practice", help="Practice vocabulary")
