from typing import Annotated, Optional

import requests
from rich import print as rich_print
from rich.tree import Tree
from typer import Typer, Option, Exit, Argument

from .shared import print_user, handle_response, check_update_dict, load_session
from .validators import (
    check_email, check_password, check_name,
    check_optional_email, check_optional_name
)

users = Typer(name="user", help="Users access to everything")
account = Typer(name="Account Manager", help="Manages user account")
practice = Typer(name="Practice", help="Practice")


# ============ ACCOUNT MANAGEMENT (No Auth Required for Signup) ============

@account.command("signup", help="Sign up for a new account")
def signup(
        email: Annotated[str, Option(prompt=True, callback=check_email)],
        password: Annotated[
            str, Option(prompt=True, confirmation_prompt=True, hide_input=True, callback=check_password)],
        name: Annotated[str, Option(prompt=True, callback=check_name)],
        lang: Annotated[str, Option(prompt=True)] = "eng"
):
    """Sign up for a new account (no authentication required)."""
    session = load_session()
    r = requests.post(f"{session.base_url}/login/signup", json=dict(
        password=password, email=email, name=name, lang=lang))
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
        email: Annotated[Optional[str], Option(callback=check_optional_email, help="New email")] = None,
        lang: Annotated[Optional[str], Option(help="New language")] = None
):
    """Update the current user's information."""
    session = load_session()

    update_dict = {}
    if name is not None:
        update_dict["name"] = name
    if email is not None:
        update_dict["email"] = email
    if lang is not None:
        update_dict["lang"] = lang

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


@practice.command("sentence")
def print_sentence_information(
        sentence_id: Annotated[str, Argument(help="Sentence ID")],
):
    def print_information(sentence):
        tree = Tree(f"[green]{sentence["content"]}[/] by [red]{sentence["author"]}[/]")

        for translation in sentence["translations"]:
            tree.add(
                f"[blue]{translation["lang"]}[/]"
                f" [green]{translation["content"]}[/]"
                f" by [red]{translation["author"]}[/]"
            )

        rich_print(tree)

    session = load_session()
    r = session.get("/course/sentence", params={"sentence_id": sentence_id})
    handle_response(r, print_information)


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


# Register all sub-typers
users.add_typer(account, name="account", help="Manages the user's account")
users.add_typer(practice, name="practice", help="Practice")
