from itertools import islice
from typing import Annotated, Optional

import requests
from rich import print as rich_print
from rich.tree import Tree
from typer import Typer, Option, Exit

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


@practice.command("course", help="Display course structure")
def course_structure():
    def print_course(units, used_sentences, current_unit):
        tree = Tree("Course")
        for unit in units:
            headline = f"[green]{unit["name"]}" \
                if unit["id"] != current_unit \
                else f"[red]{unit["name"]} <- Your current unit"

            unit_tree = tree.add(headline)
            for sentence_id in unit["example_sentences"]:
                sentence = tuple(islice(filter(lambda x: x["id"] == sentence_id, used_sentences), 1))[0]
                unit_tree.add(f"[blue]{sentence["content"]}[/] by [green]{sentence["author"]}[/]")

        rich_print(tree)

    def fetch_used_sentences(course):
        used_sentences = tuple(sentence for unit in course["units"] for sentence in unit["example_sentences"])
        handle_response(
            session.get(
                "/course/sentences",
                params={"ids": used_sentences}
            ), lambda used_sentences: print_course(course["units"], used_sentences, course["current_unit"])
        )

    session = load_session()
    r = session.get("/course/structure")
    handle_response(r, fetch_used_sentences)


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
