"""Sign in to Google and call the few Google APIs this skill needs. Standard library only.

Secrets stay on this computer. They are never printed, logged or returned by a tool.
"""
import base64
import getpass
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# Fixed on purpose. A client file names its own addresses, and a forged one could collect the login.
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
HOSTS = {"searchconsole.googleapis.com", "www.googleapis.com", "pagespeedonline.googleapis.com",
         "chromeuxreport.googleapis.com", "oauth2.googleapis.com", "status.search.google.com"}
SCOPE = "https://www.googleapis.com/auth/"
READ = SCOPE + "webmasters.readonly"
CHANGE = SCOPE + "webmasters"
VERIFY = SCOPE + "siteverification.verify_only"
MAX_ANSWER = 64 * 1024 * 1024
SIGN_IN_SECONDS = 300


class GoogleError(Exception):
    """A request Google refused, in words a user can act on."""

    def __init__(self, message, status=0, reason=""):
        super().__init__(message)
        self.status, self.reason = status, reason


class Unanswered(GoogleError):
    """No usable answer arrived. After a change this means the outcome is unknown."""


def home():
    chosen = os.environ.get("GOOGLE_SEARCH_SEO_HOME")
    if chosen:
        return Path(chosen)
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "google-search-seo"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "google-search-seo"


def read_json(name, default):
    try:
        return json.loads((home() / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as error:
        raise GoogleError(f"{home() / name} cannot be read ({type(error).__name__}). Move it away and connect again.") from None


def write_json(name, value):
    """Replace a private file in one step, readable by this user only."""
    folder = home()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".new-")  # Created with mode 0600.
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=1, ensure_ascii=False)
        os.replace(temporary, folder / name)
    except BaseException:
        os.unlink(temporary)
        raise


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


# A service account signs its own request with RSA. Python has no RSA, but signing is one modular power.
def der_items(data):
    """Split one level of DER into (tag, content) pairs."""
    items, at = [], 0
    while at < len(data):
        tag, size, at = data[at], data[at + 1], at + 2
        if size & 0x80:
            count = size & 0x7F
            size, at = int.from_bytes(data[at:at + count], "big"), at + count
        if at + size > len(data):
            raise ValueError("truncated")
        items.append((tag, data[at:at + size]))
        at += size
    return items


def sign_rs256(pem, message):
    try:
        body = "".join(line for line in pem.strip().splitlines() if "-----" not in line)
        parts = der_items(der_items(base64.b64decode(body, validate=True))[0][1])
        inner = der_items(der_items(parts[2][1])[0][1])  # PKCS#8 wraps the RSA key in an octet string.
        modulus, private = (int.from_bytes(inner[i][1], "big") for i in (1, 3))
        size = (modulus.bit_length() + 7) // 8
        block = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(message).digest()
        padded = b"\x00\x01" + b"\xff" * (size - len(block) - 3) + b"\x00" + block
        if size < len(block) + 11:
            raise ValueError("short key")
        return pow(int.from_bytes(padded, "big"), private, modulus).to_bytes(size, "big")
    except (ValueError, IndexError, AttributeError):
        raise GoogleError("The private key in the service account file cannot be used. Download a new JSON key.") from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # A redirect could carry the login to another host.


OPENER = urllib.request.build_opener(NoRedirect)


def send(method, url, body=None, headers=None, timeout=60):
    """One request. Returns decoded JSON, raises GoogleError for a refusal and Unanswered without an answer."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise GoogleError(f"Refused to call {parts.hostname}.")
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers or {}, Accept="application/json"))
    try:
        with OPENER.open(request, timeout=timeout) as answer:
            data = answer.read(MAX_ANSWER + 1)
    except urllib.error.HTTPError as error:
        with error:
            raise refusal(error.code, error.read(65536), error.headers) from None
    except (OSError, urllib.error.URLError) as error:
        reason = getattr(error, "reason", error)
        raise Unanswered(f"No answer from {parts.hostname}: {str(reason)[:200]}") from None
    if len(data) > MAX_ANSWER:
        raise GoogleError("The answer is too large. Ask for fewer rows.")
    try:
        return json.loads(data) if data.strip() else {}
    except ValueError:
        raise Unanswered(f"{parts.hostname} sent an unreadable answer.") from None


def refusal(status, data, headers):
    """Turn Google's error into the next step."""
    try:
        answer = json.loads(data)
    except ValueError:
        answer = {}
    detail = answer.get("error") if isinstance(answer, dict) else None
    if isinstance(detail, str):  # The sign-in service uses a flat form.
        message, reason = str(answer.get("error_description") or detail), detail
    else:
        detail = detail if isinstance(detail, dict) else {}
        message, reason = str(detail.get("message") or f"HTTP {status}"), ""
        for item in (detail.get("details") or []) + (detail.get("errors") or []):
            reason = reason or str(item.get("reason") or "")
    message = " ".join(message.split())[:600]
    hint = ""
    if reason == "invalid_grant" and "account not found" in message:
        hint = "Google does not know this service account. Download a new key from the project where it exists."
    elif reason == "invalid_grant":
        hint = ("The sign-in has expired or was withdrawn. Connect again. If this happens every seven days, "
                "publish the app in Google Cloud under Google Auth Platform, Audience.")
    elif reason in ("SERVICE_DISABLED", "accessNotConfigured"):
        hint = "Turn on this API in the Google Cloud project that owns the sign-in, then wait a few minutes."
    elif reason in ("ACCESS_TOKEN_SCOPE_INSUFFICIENT", "insufficientPermissions") and "scope" in message.lower():
        hint = "This sign-in does not include the needed right. Connect again and allow it."
    elif status == 403:
        hint = "Check that this account may use exactly this property, and with which permission."
    elif status == 429:
        hint = "A Google limit is reached. Try again later or ask for less."
    elif status == 404:
        hint = "Google does not know this property or address in this account."
    error = GoogleError(f"Google answered {status}: {message}" + (f" {hint}" if hint else ""), status, reason)
    wait = (headers or {}).get("Retry-After", "")
    error.wait = min(int(wait), 30) if wait.isdigit() else None
    return error


class Account:
    """The stored sign-in. Access tokens live in memory only."""

    def __init__(self):
        self.token, self.until, self.lock = None, 0, threading.Lock()

    @staticmethod
    def stored():
        return read_json("settings.json", {})

    def forget_token(self):
        self.token = None

    def describe(self):
        account = self.stored().get("account")
        key = "yes" if api_key() else "no"
        if not account:
            return dict(connected=False, api_key=key)
        result = dict(connected=True, kind=account["kind"], changes_allowed=CHANGE in account["scopes"],
                      verification_allowed=VERIFY in account["scopes"], api_key=key)
        if account["kind"] == "service_account":
            result["email"] = account["email"]
        return result

    def scopes(self):
        account = self.stored().get("account")
        return set(account["scopes"]) if account else set()

    def bearer(self):
        with self.lock:
            if self.token and time.time() < self.until - 60:
                return self.token
            account = self.stored().get("account")
            if not account:
                raise GoogleError("Not connected to Google yet. Use the connect tool, see references/connect.md.")
            if account["kind"] == "oauth":
                form = dict(client_id=account["client_id"], client_secret=account["client_secret"],
                            refresh_token=account["refresh_token"], grant_type="refresh_token")
            else:
                form = dict(grant_type="urn:ietf:params:oauth:grant-type:jwt-bearer", assertion=self_signed(account))
            answer = token_request(form)
            self.token, self.until = answer["access_token"], time.time() + int(answer.get("expires_in", 3600))
            return self.token


def token_request(form):
    answer = send("POST", TOKEN_URL, urllib.parse.urlencode(form).encode("ascii"),
                  {"Content-Type": "application/x-www-form-urlencoded"})
    if not isinstance(answer, dict) or not isinstance(answer.get("access_token"), str):
        raise GoogleError("Google's sign-in service sent no access token.")
    return answer


def self_signed(account):
    key = load_key_file(Path(account["key_file"]))
    now = int(time.time())
    head = b64(json.dumps({"alg": "RS256", "typ": "JWT", "kid": key.get("private_key_id", "")}).encode())
    claims = b64(json.dumps({"iss": key["client_email"], "scope": " ".join(account["scopes"]), "aud": TOKEN_URL,
                             "iat": now, "exp": now + 3600}).encode())
    message = f"{head}.{claims}"
    return f"{message}.{b64(sign_rs256(key['private_key'], message.encode('ascii')))}"


def load_key_file(path):
    """Read a Google JSON file: a desktop client or a service account key."""
    try:
        if path.stat().st_size > 100_000:
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        raise GoogleError(f"{path} is not a readable JSON file from Google Cloud.") from None
    if data.get("type") == "service_account" and all(isinstance(data.get(k), str) for k in ("client_email", "private_key")):
        return data
    client = data.get("installed")
    if isinstance(client, dict) and all(isinstance(client.get(k), str) for k in ("client_id", "client_secret")):
        return client
    if "web" in data:
        raise GoogleError("This client has the type “Web application”. Create one with the type “Desktop app”.")
    raise GoogleError("Expected the JSON file of a “Desktop app” client or of a service account.")


def api_key():
    return os.environ.get("GOOGLE_API_KEY") or Account.stored().get("api_key")


def store(**changes):
    settings = dict(Account.stored(), **changes)
    write_json("settings.json", {k: v for k, v in settings.items() if v is not None})


def wanted_scopes(allow_changes):
    # openid lets PageSpeed Insights count requests against the user's own project.
    return ["openid"] + ([CHANGE, VERIFY] if allow_changes else [READ])


class SignIn:
    """Desktop sign-in: a local address waits for Google's answer, protected by state and PKCE."""

    def __init__(self, client, allow_changes, done=None):
        self.client, self.done = client, done
        self.scopes = wanted_scopes(allow_changes)
        self.state, self.verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        self.result, self.finished = None, threading.Event()
        self.deadline = time.time() + SIGN_IN_SECONDS
        outer = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 10

            def do_GET(self):
                outer.answer(self)

            def log_message(self, *args):
                pass  # The address contains the one-time code.

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.server.timeout = 1
        self.redirect = f"http://127.0.0.1:{self.server.server_port}"
        challenge = b64(hashlib.sha256(self.verifier.encode("ascii")).digest())
        self.url = AUTH_URL + "?" + urllib.parse.urlencode(dict(
            client_id=client["client_id"], redirect_uri=self.redirect, response_type="code", scope=" ".join(self.scopes),
            state=self.state, code_challenge=challenge, code_challenge_method="S256", access_type="offline", prompt="consent"))
        threading.Thread(target=self.wait, daemon=True).start()

    def wait(self):
        try:
            while not self.finished.is_set():
                if time.time() > self.deadline:
                    self.result = "The sign-in was not completed within five minutes. Start it again."
                    break
                self.server.handle_request()
        finally:
            self.server.server_close()
            self.finished.set()

    def answer(self, handler):
        given = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(handler.path).query).items()}
        if not hmac.compare_digest(given.get("state", "").encode(), self.state.encode()):
            handler.send_error(404)
            return
        try:
            if "code" not in given:
                raise GoogleError(f"Google reported: {given.get('error', 'no code')[:100]}. Nothing was stored.")
            answer = token_request(dict(client_id=self.client["client_id"], client_secret=self.client["client_secret"],
                                        code=given["code"], code_verifier=self.verifier, redirect_uri=self.redirect,
                                        grant_type="authorization_code"))
            if not answer.get("refresh_token"):
                raise GoogleError("Google sent no lasting sign-in. Remove the app at myaccount.google.com/permissions and connect again.")
            # A person can untick single rights on Google's page, so store what was granted.
            granted = [s for s in str(answer.get("scope") or " ".join(self.scopes)).split() if s in self.scopes]
            if not {READ, CHANGE} & set(granted):
                raise GoogleError("Access to Search Console was not ticked on Google's page. Connect again and tick it.")
            store(account=dict(kind="oauth", client_id=self.client["client_id"], client_secret=self.client["client_secret"],
                               refresh_token=answer["refresh_token"], scopes=granted))
            if self.done:
                self.done()
            self.result, text = "connected", "Connected. You can close this tab and go back to Claude."
        except GoogleError as error:
            self.result, text = str(error), "The sign-in did not work. Claude shows the reason."
        page = f"<!doctype html><meta charset=utf-8><title>Search Console</title><p>{text}</p>".encode()
        handler.send_response(200)
        for name, value in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(page))),
                            ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store")):
            handler.send_header(name, value)
        handler.end_headers()
        handler.wfile.write(page)
        self.finished.set()


class Google:
    """Authorized calls with patient reads and strictly single writes."""

    def __init__(self, account=None, sleep=time.sleep):
        self.account, self.sleep = account or Account(), sleep

    def call(self, method, url, body=None, *, change=False, auth=True, headers=None, timeout=60):
        data = None if body is None else json.dumps(body).encode("utf-8")
        extra = dict(headers or {})
        if data is not None:
            extra["Content-Type"] = "application/json"
        renewed, attempt = False, 0
        while True:
            if auth:
                try:
                    extra["Authorization"] = "Bearer " + self.account.bearer()
                except Unanswered as error:  # Nothing was sent yet, so the outcome is not in doubt.
                    raise GoogleError(str(error)) from None
            try:
                return send(method, url, data, extra, timeout)
            except GoogleError as error:
                # 401 means the request was not carried out, so one try with a new token is safe for changes too.
                if auth and error.status == 401 and not renewed:
                    renewed = True
                    self.account.forget_token()
                    continue
                passing = isinstance(error, Unanswered) or error.status in (429, 500, 502, 503, 504)
                if change and (isinstance(error, Unanswered) or error.status >= 500):
                    raise Unanswered(f"{error} The change may or may not have happened.", error.status) from None
                if change or not passing or attempt == 2 or "per day" in str(error):
                    raise
                wait = getattr(error, "wait", None)
                self.sleep(wait if wait is not None else 1 + 3 * attempt)
                attempt += 1


def disconnect():
    """Withdraw the sign-in at Google and delete it here."""
    settings = Account.stored()
    account = settings.get("account")
    if not account:
        return "Nothing was connected."
    note = "The service account file itself was not touched. Delete it in Google Cloud if it is no longer needed."
    if account["kind"] == "oauth":
        try:
            send("POST", REVOKE_URL, urllib.parse.urlencode({"token": account["refresh_token"]}).encode("ascii"),
                 {"Content-Type": "application/x-www-form-urlencoded"})
            note = "Google confirmed the withdrawal."
        except GoogleError as error:
            note = f"Google did not confirm the withdrawal ({error}). Remove the app at myaccount.google.com/permissions."
    store(account=None)
    return f"Deleted the stored sign-in. {note}"


def ask_api_key():
    key = getpass.getpass("Google API key (input stays hidden): ").strip()
    if not key:
        raise GoogleError("No key entered. Nothing was stored.")
    store(api_key=key)
