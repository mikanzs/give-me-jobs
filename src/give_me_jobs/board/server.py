"""The board's HTTP layer: serves the page and its JSON interface on the loopback address only.

Local security:
- only requests naming this machine's own address and the board's port as their Host are answered, which also
  defeats DNS rebinding (another site's name pointed at 127.0.0.1);
- a request another site's page sends (an Origin other than the board's own) is refused;
- every state-changing request must carry the per-launch token embedded in the served page and come from the
  page's own origin;
- no secret is ever sent: the interface reads the tracker, never the settings' keys or passwords, and the
  Preferences say only whether each secret is set or missing."""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import socket
import traceback
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import quote

from .. import preferences
from ..actions import Refused
from ..config import find_root, load_settings, read_settings
from ..db import Tracker
from . import detail, live, model, questions
from . import search as latest_search  # job-board 09

DEFAULT_PORT = 5627  # "JOBS" on a phone keypad
PORTS = [DEFAULT_PORT + i for i in range(10)] + [0]  # the fixed default port, then fallbacks, then any free port
PROBE_SECONDS = 1.0  # how long `gmj ui` waits on a port to learn whether this workspace's board is there
APP = "give-me-jobs board"
LOOPBACK_NAMES = ("127.0.0.1", "localhost")
TOKEN_HEADER = "X-Board-Token"
SAFE_METHODS = ("GET", "HEAD")
ONLY_HERE = "The board answers only from this computer, at its own address."
ANOTHER_SITE = "Refused: this request came from another site."
NO_TOKEN = "Refused: changes are accepted only from the board's own page. Reload the board and try again."
GONE = "This Job isn't on the board any more. Reload the board."
NO_FILE = "That file can't be opened from the board."
NO_RUN = "That Run isn't on the board any more. Reload the board."  # job-board 09
UNREADABLE = "The board couldn't read this change. Reload the board and try again."
MAX_BODY = 256 * 1024  # the largest change the board reads, in bytes

PAGE_POLICY = ("default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; "
               "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
DATA_POLICY = "default-src 'none'; frame-ancestors 'none'"
FILE_POLICY = "default-src 'none'; img-src 'self'; frame-ancestors 'none'"  # a picture may show in its own tab


class BoardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows it would let two servers share one port

    def __init__(self, settings, port: int):
        # live refresh, the board's version: set first, as a port that can't be bound closes the server at once
        self.changes = live.Changes(settings.data_dir / "tracker.db")
        super().__init__(("127.0.0.1", port), Handler)
        self.settings = settings
        self.token = secrets.token_urlsafe(32)  # per launch: embedded in the page, required on every change
        self.clock = datetime.now  # what the board reads as now
        self.ai = None  # the AI the board's changes use; None: the one the Preferences choose
        self.checked = {}  # the Finish setup checks that call the AI or start the browser, as last run (by item)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: no other program can bind the board's port as well
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def reload(self):
        """The Preferences read again from the workspace's files (they load once per launch otherwise); the board
        uses them from now on."""
        self.settings = read_settings(self.settings.root)
        return self.settings

    def server_close(self):
        super().server_close()
        self.changes.close()

    @property
    def port(self) -> int:
        return self.server_address[1]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"


def _template() -> str:
    """The board's page (page.html), before its nonce and token are filled in."""
    return resources.files(__package__).joinpath("page.html").read_text(encoding="utf-8")


def fingerprint(settings) -> str:
    """Which workspace a board serves, as a fingerprint of its folder (never the folder itself)."""
    folder = os.path.normcase(str(settings.root.resolve()))
    return hashlib.sha256(folder.encode("utf-8")).hexdigest()[:16]


class Handler(BaseHTTPRequestHandler):
    server: BoardServer
    server_version = "give-me-jobs board"
    sys_version = ""
    READS = {"/": "_page", "/index.html": "_page", "/api/board": "_board", "/api/instance": "_instance"}
    PATTERNS = [  # reads naming a card (and one of its files) by opaque key: the path's parts are their arguments
        (re.compile(r"/api/cards/([0-9a-f]{16})"), "_card_detail"),
        (re.compile(r"/api/cards/([0-9a-f]{16})/files/([0-9a-f]{16})"), "_card_file"),
    ]
    READS["/api/preferences"] = "_preferences"  # job-board 10: the Preferences page
    WRITES = {("POST", "/api/preferences"): "_save_preferences"}  # (method, path) -> handler; past the guard only
    WRITES[("POST", "/api/move")] = "_move"  # job-board 06: updates by dragging
    WRITES[("POST", "/api/questions/answer")] = "_answer_question"  # job-board 07: Pending questions on the card
    WRITES.update({("POST", f"/api/cover-letter/{change}"): f"_{change}_letter"  # job-board 08: Cover letter approval
                   for change in ("approve", "rewrite", "drop")})

    # ------------------------------------------------------------ the guard every request passes
    def _refusal(self) -> str | None:
        """Why the request is refused, or None when it may go on: a Host other than the board's own address, an
        Origin other than the board's own page, or a change without the page's token and origin."""
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in {f"{name}:{self.server.port}" for name in LOOPBACK_NAMES}:
            return ONLY_HERE
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() != f"http://{host}":
            return ANOTHER_SITE
        if self.command not in SAFE_METHODS:
            token = self.headers.get(TOKEN_HEADER) or ""
            if origin is None or not hmac.compare_digest(token.encode(), self.server.token.encode()):
                return NO_TOKEN
        return None

    def _handle(self) -> None:
        # the body is read first, whatever the answer: a connection closed with a change left unread is reset, and
        # the page would get no answer at all
        self.raw_body = self._read_body()
        refusal = self._refusal()
        if refusal:
            self._json(403, {"error": refusal})
            return
        path = self.path.split("?", 1)[0]
        if (self.command, path) in self.WRITES:
            getattr(self, self.WRITES[(self.command, path)])()
            return
        read, args = self._read(path)
        if read is None:
            self._json(404, {"error": "Not found"})
        elif self.command not in SAFE_METHODS:
            self._json(405, {"error": "The board can't be changed this way."})
        else:
            getattr(self, read)(*args)

    def _read(self, path: str) -> tuple[str | None, tuple]:
        """The read serving this path and its arguments, or (None, ()) when there is none."""
        if path in self.READS:
            return self.READS[path], ()
        for pattern, read in self.PATTERNS:
            match = pattern.fullmatch(path)
            if match:
                return read, match.groups()
        return None, ()

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    # ------------------------------------------------------------ what it serves
    def _instance(self) -> None:
        """Which board this is, so `gmj ui` can tell this workspace's running board from anything else."""
        self._json(200, {"app": APP, "workspace": fingerprint(self.server.settings)})

    def _board(self) -> None:
        self._json(200, self._read_board())

    def _read_board(self) -> dict:
        tracker = Tracker(self.server.settings.data_dir / "tracker.db")
        try:
            return model.board(tracker, self.server.settings, self.server.clock())
        finally:
            tracker.conn.close()

    # ------------------------------------------------------------ job-board 06: updates by dragging
    def _move(self) -> None:
        """A card dragged to another column (see `moves.request`)."""
        from . import moves
        body = self._body()
        if not isinstance(body, dict):
            self._json(400, {"error": UNREADABLE})
            return
        self._json(*moves.request(self.server.settings, body))

    # ------------------------------------------------------------ job-board 08: Cover letter approval
    def _approve_letter(self) -> None:
        self._letter("approve")

    def _rewrite_letter(self) -> None:
        self._letter("rewrite")

    def _drop_letter(self) -> None:
        self._letter("drop")

    def _letter(self, change: str) -> None:
        """A change to a card's Cover letter (see `letter.change`)."""
        from . import letter
        self._json(*letter.change(self.server, change, self._body()))

    # ------------------------------------------------------------ card detail (job-board 05)
    def _card_detail(self, key: str) -> None:
        """What opening a card shows."""
        tracker = Tracker(self.server.settings.data_dir / "tracker.db")
        try:
            row = detail.job(tracker, key)
            if row is None:
                self._json(404, {"error": GONE})
                return
            self._json(200, detail.detail(tracker, self.server.settings, row, self.server.clock()))
        finally:
            tracker.conn.close()

    def _card_file(self, key: str, fkey: str) -> None:
        """One of a card's files, opened from its detail: only a file recorded on that Job and really inside the
        data folder (see detail.servable), and never for another site's page."""
        if (self.headers.get("Sec-Fetch-Site") or "same-origin").lower() not in ("same-origin", "none"):
            self._json(403, {"error": ANOTHER_SITE})
            return
        tracker = Tracker(self.server.settings.data_dir / "tracker.db")
        try:
            found = detail.file(tracker, self.server.settings, key, fkey)
        finally:
            tracker.conn.close()
        if found is None:
            self._json(404, {"error": NO_FILE})
            return
        path, kind, outside = found
        disposition = f"attachment; filename*=UTF-8''{quote(path.name)}" if outside else "inline"
        self._send(200, path.read_bytes(), kind, FILE_POLICY, {"Content-Disposition": disposition})

    # ------------------------------------------------------------ job-board 07: Pending questions on the card
    def _answer_question(self) -> None:
        """The Candidate's answer to one of a card's Pending questions ({card, question, answer, reuse}); the card
        detail as it is now comes back. A refused answer is saved nowhere and says why."""
        body = self._body()
        if not isinstance(body, dict):
            self._json(400, {"error": UNREADABLE})
            return
        tracker = Tracker(self.server.settings.data_dir / "tracker.db")
        try:
            row = detail.job(tracker, str(body.get("card") or ""))
            if row is None:
                self._json(404, {"error": GONE})
                return
            try:
                unblocked = questions.answer(tracker, self.server.settings, row, body.get("question") or "",
                                             body.get("answer"), reuse=body.get("reuse") is True)
            except Refused as refused:
                self._json(400, {"error": str(refused)})
                return
            row = tracker.job(row["uid"])
            self._json(200, {"unblocked": unblocked,
                             "detail": detail.detail(tracker, self.server.settings, row, self.server.clock())})
        finally:
            tracker.conn.close()

    # ------------------------------------------------------------ job-board 10: the Preferences page
    def _preferences(self) -> None:
        """The Preferences page: every field with its value as the files hold it now (the board reads them again),
        and each secret only as set or missing."""
        self._json(200, preferences.view(self.server.reload()))

    def _save_preferences(self) -> None:
        """A change from the Preferences page, checked, then saved to the Candidate's local Preferences only; the
        board reads them again at once. A refused change is saved nowhere and says why."""
        body = self._body()
        if not isinstance(body, dict):
            self._json(400, {"error": UNREADABLE})
            return
        try:
            saved = preferences.save(self.server.reload(), body.get("changes"),
                                     confirm_auto=body.get("confirm_auto") is True)
        except preferences.Refused as refused:
            self._json(400, refused.body())
            return
        self.server.settings = saved.settings
        self._json(200, {"saved": True, "notes": saved.notes, "preferences": preferences.view(saved.settings)})

    # ------------------------------------------------------------ job-board 12: the Finish setup checklist
    READS["/api/setup"] = "_setup"
    WRITES[("POST", "/api/setup")] = "_check_setup"

    def _setup(self) -> None:
        """The Finish setup checklist as opening the board shows it: the doctor's checks on the workspace (the
        environment file and the Preferences read again), but for those that call the AI or start the browser: any
        page may ask this, so they never run here (see `_check_setup`)."""
        from . import checklist
        self._json(200, checklist.view(load_settings(self.server.settings.root), self.server.checked))

    def _check_setup(self) -> None:
        """"Check again": every check of the checklist run now, as `gmj doctor` runs them; only from the board's own
        page, as it spends a call to the AI."""
        from . import checklist
        self._json(200, checklist.check(load_settings(self.server.settings.root), self.server.checked))

    def _read_body(self) -> bytes | None:
        """The request's body as it came (empty when there is none), or None when it is larger than the board reads
        or its size can't be told."""
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if not 0 <= size <= MAX_BODY:
            return None
        return self.rfile.read(size) if size else b""

    def _body(self):
        """The request's JSON body, or None when it can't be read."""
        if not self.raw_body:
            return None
        try:
            return json.loads(self.raw_body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None

    def _page(self) -> None:
        """The page, with this launch's token, and a fresh nonce its own script and style must carry to run."""
        nonce = secrets.token_urlsafe(16)
        html = _template().replace("{{nonce}}", nonce).replace("{{token}}", self.server.token)
        self._send(200, html.encode("utf-8"), "text/html; charset=utf-8", PAGE_POLICY.format(nonce=nonce))

    def _json(self, status: int, body: dict) -> None:
        self._send(status, json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                   DATA_POLICY)

    def _send(self, status: int, data: bytes, kind: str, policy: str, extra: dict | None = None) -> None:
        self.send_response(status)
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", policy)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def log_message(self, format, *args):  # the terminal stays quiet while the board runs
        pass

    # ------------------------------------------------------------ live refresh: what the open page polls
    READS["/api/board/version"] = "_version"

    def _version(self) -> None:
        """The board's version: the page fetches the board again only when it differs from the last one it saw."""
        self._json(200, {"version": self.server.changes.version(self.server.clock())})

    # ------------------------------------------------------------ job-board 09: the Latest search tab
    READS["/api/search"] = "_search"
    PATTERNS.append((re.compile(r"/api/search/([0-9a-f]{16})"), "_search"))  # an earlier Run, by its opaque key

    def _search(self, key: str | None = None) -> None:
        """The Jobs first found in a Run (the latest, or the one picked), ranked, with every Run to pick from."""
        tracker = Tracker(self.server.settings.data_dir / "tracker.db")
        try:
            found = latest_search.search(tracker, self.server.settings, self.server.clock(), key)
        finally:
            tracker.conn.close()
        if found is None:
            self._json(404, {"error": NO_RUN})
        else:
            self._json(200, found)


def start(settings, ports: list[int]) -> BoardServer:
    """The board, bound to the first free port of `ports` on the loopback address (0: any free port)."""
    for port in ports:
        try:
            return BoardServer(settings, port)
        except OSError:
            continue
    raise OSError("no free port for the board")


def _instance_on(port: int) -> dict:
    """What answers /api/instance on this loopback port; {} when nothing does, or something else answers."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=PROBE_SECONDS)
    try:
        conn.request("GET", "/api/instance", headers={"Host": f"127.0.0.1:{port}"})
        answer = conn.getresponse()
        return json.loads(answer.read() or b"{}") if answer.status == 200 else {}
    except (OSError, ValueError, http.client.HTTPException):
        return {}
    finally:
        conn.close()


def running(settings, ports: list[int]) -> str | None:
    """The address of this workspace's board when one is already running on one of `ports` (the first, in their
    order). The ports are asked all at once: Windows takes about 2 s to refuse each one nothing listens on."""
    mine = {"app": APP, "workspace": fingerprint(settings)}
    ports = [port for port in ports if port]
    with ThreadPoolExecutor(max_workers=len(ports) or 1) as pool:
        found = list(pool.map(_instance_on, ports))
    return next((f"http://127.0.0.1:{port}/" for port, answer in zip(ports, found) if answer == mine), None)


BOARD_LOG = Path("logs") / "board.log"  # in the data folder: why the board couldn't start, in full


def could_not_start(error: BaseException) -> str:
    """Why `gmj ui` couldn't start the board, in plain words; the details (the traceback) are added to the board's
    log in the data folder, for whoever helps the Candidate."""
    if isinstance(error, OSError) and "no free port" in str(error):
        why = "every port it can use on this computer is taken. Close other programs, or restart the computer"
    elif isinstance(error, FileNotFoundError):
        why = "this isn't a give-me-jobs folder, or its settings are missing. Run setup again in it"
    else:
        why = (f"something went wrong while it started ({type(error).__name__}). Run setup again; if that doesn't "
               f"help, the details are for whoever helps you")
    try:
        root = find_root()
        try:
            data = read_settings(root).data_dir
        except Exception:  # the settings themselves may be what can't be read
            data = root / "data"
    except FileNotFoundError:
        data = Path.cwd() / "data"
    log = data / BOARD_LOG
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} the board couldn't start\n"
                     f"{''.join(traceback.format_exception(error))}\n")
        where = f" The details are in {log.relative_to(data.parent) if data.parent in log.parents else log}."
    except OSError:
        where = ""
    return f"The Job board couldn't start: {why}.{where}"


def launch(settings, ports: list[int] | None = None) -> tuple[str, BoardServer | None]:
    """`gmj ui`: opens this workspace's board in the browser, reusing the one already running, or starting it on
    the first free port of `ports` (default: the fixed default port first). Returns the board's address and the
    server it started (None when it reused one); the caller serves it."""
    ports = PORTS if ports is None else ports
    url = running(settings, ports)
    if url:
        webbrowser.open(url)
        return url, None
    served = start(settings, ports)
    webbrowser.open(served.url)  # the page loads once the caller serves: the request waits in the socket's queue
    return served.url, served
