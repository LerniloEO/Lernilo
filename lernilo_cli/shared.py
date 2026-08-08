import os

from dotenv import find_dotenv, load_dotenv
from typer import Exit

from .connection import RefreshTokenSession


def print_user(user: dict):
    indent = 20
    for name, value in (("Email", user.get("email", "N/A")),
                        ("Name", user.get("name", "N/A")),
                        ("Language", user.get("lang", "N/A")),
                        ("Id", user.get("id", "N/A")),
                        ("Superuser", user.get("is_superuser", False))):
        print(f"{name:<{indent}} {value}")


def handle_response(r, success_callback=None):
    as_json = r.json() if r.content else {}
    if 200 <= r.status_code <= 299:
        if success_callback:
            success_callback(as_json)
    elif "detail" in as_json:
        print(f"Error: {as_json['detail']}")
        raise Exit(1)
    else:
        print(f"Error: {r.status_code} - {r.reason}")
        raise Exit(1)


def handle_delete_response(r, entity_name: str, entity_id: str):
    """Handle delete API response with proper success message.

    Args:
        r: The requests Response object
        entity_name: Name of the entity type (e.g., "User")
        entity_id: The ID of the deleted entity

    Raises:
        Exit: Always raises Exit (code 0 for success, 1 for failure)
    """
    if 200 <= r.status_code <= 299:
        print(f"{entity_name} {entity_id} deleted successfully.")
        raise Exit()
    handle_response(r, lambda _: None)


def confirm_delete(entity_name: str, entity_id: str) -> bool:
    """Prompt user for delete confirmation.

    Args:
        entity_name: Name of the entity type (e.g., "user")
        entity_id: The ID or description of the entity to delete

    Returns:
        True if user confirmed, False otherwise
    """
    confirm = input(f"Are you sure you want to delete {entity_name} '{entity_id}'? [y/N]: ")
    return confirm.lower() == 'y'


def check_update_dict(update_dict: dict):
    """Check if update dictionary has any fields and exit if empty.

    Args:
        update_dict: Dictionary of fields to update

    Raises:
        Exit: If update_dict is empty
    """
    if not update_dict:
        print("No fields to update specified.")
        raise Exit(1)


def load_session():
    dotenv_path = find_dotenv()
    load_dotenv(dotenv_path)

    user_email = os.getenv("LERNILO_USERNAME", None)
    user_password = os.getenv("LERNILO_PASSWORD", None)
    base_url = os.getenv("API_BASE_URL", "localhost:9000")
    use_https = os.getenv("LERNILO_USE_HTTPS", "false")

    assert use_https in {"true", "false"}, f"Invalid value for 'LERNILO_USE_HTTPS': {use_https!r}"
    protocol = "https" if use_https == "true" else "http"

    return RefreshTokenSession(user_email, user_password, base_url, protocol)
