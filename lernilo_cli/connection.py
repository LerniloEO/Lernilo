import logging

import requests
from urllib3.util import parse_url


class TokenRenewFailed(Exception):
    pass


logger = logging.getLogger("TokenRefresher")
logger.setLevel("DEBUG")


class RefreshTokenSession(requests.Session):
    def __init__(self, username, password, base_url):
        super().__init__()

        self.username = username
        self.password = password

        self.base_url = base_url
        self.login_url = f"{base_url}/login/login"
        self.refresh_url = f"{base_url}/login/refresh"

        self.refresh_token = None
        self.access_token = None

        self.max_retries = 3
        self.current_retries_root = 0
        self.current_retries_refresh_token = 0
        self.current_retries_access_token = 0

    def request(
            self,
            method,
            url,
            params=None,
            data=None,
            headers=None,
            cookies=None,
            files=None,
            auth=None,
            timeout=None,
            allow_redirects=True,
            proxies=None,
            hooks=None,
            stream=None,
            verify=None,
            cert=None,
            json=None,
            add_auth: bool = True
    ):
        if add_auth:
            self.renew_tokens()
            headers = headers or {}
            headers |= {"Authorization": f"Bearer {self.access_token}"}

        if parse_url(url).scheme is None:
            url = self.base_url + ("/" if not url.startswith("/") else "") + url

        while True:
            r = super().request(method, url, params, data, headers, cookies, files, auth, timeout, allow_redirects,
                                proxies, hooks, stream, verify, cert, json)

            # If the request is valid or the auth is disabled
            if r.status_code not in (401, 403) or not add_auth:
                break

            logger.info(f"Users request failed with status code {r.status_code}: {r.reason}")

            self.renew_tokens()
            self.current_retries_root += 1
            if self.current_retries_root == self.max_retries:
                break

        self.current_retries_root = 0

        return r

    def renew_refresh_token(self):
        r = super().request("POST", self.login_url, data=dict(username=self.username, password=self.password))
        if r.status_code in (401, 403):
            logger.warning("refresh token renew failed: next try")
            self.current_retries_refresh_token += 1
            if self.current_retries_refresh_token == self.max_retries:
                raise TokenRenewFailed()
            self.renew_tokens(refresh_token=True)
        r.raise_for_status()
        as_json = r.json()
        logger.info("refresh token renew successful")
        self.refresh_token = as_json["refresh_token"]
        self.access_token = as_json["access_token"]
        self.current_retries_refresh_token = 0

    def renew_access_token(self):
        r = super().request("POST", self.refresh_url, json=self.refresh_token)
        if r.status_code in (401, 403):
            logger.warning("access token renew failed: next try")
            self.current_retries_access_token += 1
            if self.current_retries_access_token == self.max_retries:
                raise TokenRenewFailed()
            self.renew_tokens(refresh_token=True, access_token=True)
            return
        r.raise_for_status()
        self.access_token = r.json()
        logger.info("access token renew successful")
        self.current_retries_access_token = 0

    def renew_tokens(self, refresh_token=False, access_token=False):
        if self.refresh_token is None or refresh_token:
            self.renew_refresh_token()
            return
        elif self.access_token is None or access_token:
            self.renew_access_token()

# console_handler = logging.StreamHandler(sys.stderr)
# console_handler.setLevel("DEBUG")
#
# formatter = logging.Formatter("[%(levelname)s] (%(name)s) - %(message)s")
# console_handler.setFormatter(formatter)
#
# logger.addHandler(console_handler)
