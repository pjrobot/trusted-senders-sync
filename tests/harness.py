"""Real, headless Thunderbirds on throwaway profiles, told what to do over local HTTP, and a
throwaway Dovecot for them to share. Never touches your own profile or mailbox."""
import http.server
import imaplib
import json
import os
import pathlib
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADDON = ROOT / "addon"
DRIVER = ROOT / "tests/driver"
DOVECOT = "docker.io/dovecot/dovecot@sha256:9d18926dae1304cc7daff288c62bb85dbb438375bfa52ee025c47d6eed1863bd"  # 2.4.5
USER, PASSWORD = "me@example.org", "test-only"
OTHER_USER = "other@example.org"  # Dovecot takes any name with that password
POLL_SECONDS = 3
OLD_FOLDER = "Trusted senders sync"
PREFS = {
    "extensions.autoDisableScopes": 0,
    "mail.provider.suppress_dialog_on_startup": True,
    "mail.shell.checkDefaultClient": False,
    "datareporting.policy.dataSubmissionEnabled": False,
    "app.update.enabled": False,
    "mail.accountmanager.localfoldersserver": "server1",
    "mail.account.account1.server": "server1",
    "mail.server.server1.type": "none",
    "mail.server.server1.hostname": "Local Folders",
    "mail.server.server1.userName": "nobody",
    "mail.server.server1.name": "Local Folders",
    "mail.server.server1.directory-rel": "[ProfD]Mail/Local Folders",
}


def wait_until(check, timeout=20):
    """Polls until check() is true; the last value is returned either way."""
    end = time.monotonic() + timeout
    while not (value := check()) and time.monotonic() < end:
        time.sleep(0.2)
    return value


class Mailbox:
    def __init__(self):
        self.id = subprocess.check_output(
            ["podman", "run", "-d", "--rm", "-e", f"USER_PASSWORD={PASSWORD}", "-p", "127.0.0.1::31143", DOVECOT],
            text=True).strip()
        ports = subprocess.check_output(["podman", "port", self.id, "31143"], text=True)
        self.port = int(ports.strip().rsplit(":", 1)[1])
        if not wait_until(self._up):
            raise AssertionError("Dovecot did not start")

    def _up(self):
        try:
            self.connect().logout()
            return True
        except (OSError, imaplib.IMAP4.error):
            return False

    def connect(self, user=USER):
        imap = imaplib.IMAP4("127.0.0.1", self.port)
        imap.login(user, PASSWORD)
        return imap

    def messages(self, folder="x-trusted-senders-sync", user=USER):
        """[(flags, text)] of the messages not marked deleted."""
        with self.connect(user) as imap:
            if imap.select(f'"{folder}"', readonly=True)[0] != "OK":
                return []
            ids = imap.search(None, "UNDELETED")[1][0].split()
            return [(m[0].decode(), m[1].decode()) for i in ids
                    for m in imap.fetch(i, "(FLAGS BODY.PEEK[])")[1] if isinstance(m, tuple)]

    def stop(self):
        subprocess.run(["podman", "stop", "-t", "1", self.id], capture_output=True)


class Thunderbirds:
    """The local server the driver add-ons ask for work, and the homes they run in."""

    def __init__(self, mailbox=None, poll_seconds=POLL_SECONDS, failing_saves=0, second_account=False, press_start=True,
                 old_version=False):
        self.mailbox, self.poll_seconds, self.failing_saves = mailbox, poll_seconds, failing_saves
        self.second_account, self.press_start = second_account, press_start
        self.old_version = old_version
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.images, self.running, self.queues = [], {}, {}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.images.append(pathlib.PurePath(self.path).stem)
                self.send_response(204)
                self.end_headers()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                todo, done = outer.queues[self.path.rsplit("/", 1)[1]]
                done.put(body)
                data = json.dumps(todo.get()).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except BrokenPipeError:
                    pass

            def log_message(self, *_):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.http.block_on_close = False
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def profile(self, name):
        return pathlib.Path(self.tmp.name) / name / "profile"

    def start(self, *names):
        for name in names:
            self._launch(name)
        for name in names:
            self._answer(name, 40)

    def _launch(self, name):
        profile = self.profile(name)
        if not profile.exists():
            (profile / "extensions").mkdir(parents=True)
            prefs = PREFS | {"mail.accountmanager.accounts": "account1"}
            if self.mailbox:
                prefs |= {
                    "mail.accountmanager.accounts": "account2,account1",
                    "mail.accountmanager.defaultaccount": "account2",
                    "mail.account.account2.server": "server2",
                    "mail.account.account2.identities": "id1",
                    "mail.identity.id1.useremail": USER,
                    "mail.identity.id1.valid": True,
                    "mail.server.server2.type": "imap",
                    "mail.server.server2.hostname": "127.0.0.1",
                    "mail.server.server2.port": self.mailbox.port,
                    "mail.server.server2.socketType": 0,
                    "mail.server.server2.authMethod": 3,
                    "mail.server.server2.userName": USER,
                    "mail.server.server2.name": USER,
                    "mail.server.server2.login_at_startup": False,
                    "mail.server.server2.max_cached_connections": 2,  # Dovecot allows 10 per user
                    "mail.server.server2.directory-rel": "[ProfD]ImapMail/test",
                }
            if self.second_account:
                prefs["mail.accountmanager.accounts"] += ",account3"
                prefs["mail.account.account3.server"] = "server3"
                prefs |= {k.replace("server2", "server3"): v for k, v in prefs.items()
                          if k.startswith("mail.server.server2.")}
                prefs |= {
                    "mail.server.server3.userName": OTHER_USER,
                    "mail.server.server3.name": OTHER_USER,
                    "mail.server.server3.directory-rel": "[ProfD]ImapMail/other",
                }
            (profile / "user.js").write_text(
                "".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in prefs.items()))
            self._build(name, profile / "extensions")
        self.queues[name] = (queue.Queue(), queue.Queue())
        home = profile.parent
        env = {k: v for k, v in os.environ.items()
               if k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        env |= {"HOME": str(home), "XDG_CONFIG_HOME": f"{home}/.config", "XDG_CACHE_HOME": f"{home}/.cache"}
        with open(home / "log", "a") as log:
            self.running[name] = subprocess.Popen(
                ["thunderbird", "--headless", "--no-remote", "--profile", profile],
                env=env, stdout=log, stderr=subprocess.STDOUT)

    def _build(self, name, folder):
        """The add-on as it is, plus the driver, polling faster than the real one."""
        manifest = json.loads((ADDON / "manifest.json").read_text())
        manifest["permissions"].append("http://127.0.0.1/*")
        # Newer than any release, or a policy on this machine that installs the add-on would replace it.
        manifest["version"] = "999.0" if self.old_version else "999.1"
        manifest["background"]["scripts"] = ["driver/background.js"]
        manifest["experiment_apis"]["driver"] = {
            "schema": "driver/schema.json",
            "parent": {"scopes": ["addon_parent"], "paths": [["driver"]], "script": "driver/api.js"},
        }
        config = {"NAME": name, "PASSWORD": PASSWORD, "URL_BASE": f"http://127.0.0.1:{self.http.server_port}",
                  "FAILING_SAVES": self.failing_saves, "PRESS_START": self.press_start and bool(self.mailbox)}
        background, polls = re.subn(r"POLL_MINUTES = \d+;", f"POLL_MINUTES = {self.poll_seconds / 60};",
                                    (ADDON / "background.js").read_text())
        assert polls == 1
        if self.old_version:  # keeps its list where 0.2.0 did
            background, names = re.subn(r'\bFOLDER = ".*?";', f'FOLDER = "{OLD_FOLDER}";', background, count=1)
            background, olds = re.subn(r'\bOLD_FOLDER = ".*?";', 'OLD_FOLDER = "-";', background)
            assert names == olds == 1
        with zipfile.ZipFile(folder / f"{manifest['browser_specific_settings']['gecko']['id']}.xpi", "w") as xpi:
            xpi.writestr("manifest.json", json.dumps(manifest))
            xpi.writestr("background.js", background)
            xpi.writestr("driver/config.js", "".join(f"export const {k} = {json.dumps(v)};\n" for k, v in config.items()))
            for path in ADDON.rglob("*"):
                if path.is_file() and path.name not in ("manifest.json", "background.js"):
                    xpi.write(path, path.relative_to(ADDON))
            for path in DRIVER.iterdir():
                xpi.write(path, f"driver/{path.name}")

    def update(self, *names):
        """Quits them and swaps 0.2.0 for the add-on as it is, with only what 0.2.0 kept in storage."""
        self.old_version = self.press_start = False
        for name in names:
            self.tell(name, "asOldVersion")
            self.quit(name)
            self._build(name, self.profile(name) / "extensions")

    def _answer(self, name, timeout=20):
        try:
            answer = self.queues[name][1].get(timeout=timeout)
        except queue.Empty:
            raise AssertionError(f"{name} did not answer:\n{self.log(name)}") from None
        if answer and "error" in answer:
            raise AssertionError(f"{name}: {answer['error']}")
        return answer and answer["ok"]

    def tell(self, name, action, /, **args):
        self.queues[name][0].put({"action": action, **args})
        return self._answer(name)

    def trust(self, name, *emails, trusted=True):
        for email in emails:
            self.tell(name, "set", email=email, trusted=trusted)

    def senders(self, name):
        return self.tell(name, "list")

    def quit(self, name):
        self.queues[name][0].put({"action": "quit"})
        self.running.pop(name).wait(20)

    def log(self, name):
        return (self.profile(name).parent / "log").read_text()[-4000:]

    def close(self):
        for process in self.running.values():
            process.kill()
            process.wait()
        self.http.shutdown()
        self.http.server_close()
        self.tmp.cleanup()


def missing():
    return [tool for tool in ("thunderbird", "podman") if not shutil.which(tool)]
