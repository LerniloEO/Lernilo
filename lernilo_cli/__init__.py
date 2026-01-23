from typer import Typer

from .admin import admin
from .user import users

typer = Typer(name="Vocabulary Trainer Access")

typer.add_typer(admin, name="admin", help="Admin Access")
typer.add_typer(users, name="user", help="Users access to everything")
