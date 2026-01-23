from uuid import UUID

from click.exceptions import Exit
from email_validator import validate_email, EmailSyntaxError, EmailUndeliverableError


def check_email(email):
    try:
        validate_email(email, check_deliverability=False)
    except (EmailSyntaxError, EmailUndeliverableError) as e:
        print(e.args[0])
        raise Exit(1)
    return email


def check_password(password):
    if not (8 <= len(password) <= 128):
        print("Password not in range 8 to 128")
        raise Exit(1)
    return password


def check_name(name):
    if len(name) > 255:
        print("Name longer than 255 chars!")
        raise Exit(1)
    return name


def check_uuid(value):
    """Validate that value is a valid UUID."""
    if value is None:
        return value
    try:
        UUID(value)
    except ValueError:
        print(f"Invalid UUID format: {value}")
        raise Exit(1)
    return value


def check_optional_email(email):
    if email is None:
        return email
    else:
        return check_email(email)


def check_optional_password(password):
    if password is None:
        return password
    else:
        return check_password(password)


def check_optional_name(name):
    if name is None:
        return name
    else:
        return check_name(name)


def check_optional_uuid(value):
    """Validate that value is a valid UUID or None."""
    if value is None:
        return value
    return check_uuid(value)
