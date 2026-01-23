import os

from dotenv import find_dotenv, load_dotenv

from .connection import RefreshTokenSession


def load_session():
    dotenv_path = find_dotenv()
    load_dotenv(dotenv_path)

    user_email = os.getenv("VOCAB2_USERNAME", None)
    user_password = os.getenv("VOCAB2_PASSWORD", None)
    base_url = os.getenv("API_BASE_URL", "http://localhost:800")

    return RefreshTokenSession(user_email, user_password, base_url)
