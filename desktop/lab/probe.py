"""Readiness and --check. A direct, pinned TLS socket per request. No redirects."""

import http.client
import io
import json
import ssl
from contextlib import closing
from http.cookies import SimpleCookie
from urllib.parse import urlencode

import speech
from prepare import DISPLAY, HOST

ENTRY = "/practice/desktop/"


def require(ok):
    if not ok:
        raise RuntimeError


class Probe:
    def __init__(self, port, version, authority, leaf):
        self.port, self.version, self.leaf = port, version, leaf
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.load_verify_locations(cadata=authority)
        self.cookies = SimpleCookie()

    def request(self, path, *, form=None, status=200, compat=False):
        headers = {"X-StudyTracker-Client": f"desktop/{self.version}"}
        if compat:
            headers["Accept"] = "application/json"
        elif self.cookies:
            headers["Cookie"] = "; ".join(
                f"{m.key}={m.coded_value}" for m in self.cookies.values() if m.value
            )
        if form:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        with closing(
            http.client.HTTPSConnection(HOST, self.port, context=self.context, timeout=3)
        ) as conn:
            conn.connect()
            require(conn.sock.getpeercert(binary_form=True) == self.leaf)
            conn.request(
                "POST" if form else "GET", path, urlencode(form) if form else None, headers
            )
            response = conn.getresponse()
            require(response.status == status)
            require(response.getheader("X-StudyTracker-Desktop") == "1")
            require(response.getheader("Location") == (ENTRY if status == 302 else None))
            cookies = response.headers.get_all("Set-Cookie", [])
            if compat:
                require(not cookies and not response.getheader("Content-Encoding"))
                require(
                    response.getheader("Content-Type")
                    in ("application/json", "application/json; charset=utf-8")
                )
            for cookie in cookies:
                self.cookies.load(cookie)
            limit = 1024 if compat else 2_000_000
            data = response.read(limit + 1)
            require(len(data) <= limit)
            return data

    def ready(self):
        raw = self.request(ENTRY + "compat", compat=True)
        require(raw.count(b":") == 4 and type(json.loads(raw)["protocol"]) is int)
        require(
            json.loads(raw)
            == dict(protocol=1, channel="desktop", version=self.version, status="ready")
        )

    def login(self, data):
        require(b'name="password"' in self.request(ENTRY))
        seed = json.loads((data / "seed.json").read_bytes())
        self.request(
            "/login",
            form={"username": seed["pwa1"]["users"]["b"]["username"], "password": seed["password"]},
            status=302,
        )
        require(self.cookies["session"]["secure"])
        desk = self.request(ENTRY)
        require(b"data-desktop-home" in desk and DISPLAY.encode() in desk)
        require("PWA合成".encode() not in desk)

    def exercises(self):
        snapshot = json.loads(self.request("/api/practice/tasks"))
        require(snapshot["ok"] and snapshot["verified"] and snapshot["name"] == DISPLAY)
        tasks = [item for group in snapshot["groups"].values() for item in group]
        for kind in ("reading", "listening", "words"):
            field = "desktop_" + kind
            item = next(task for task in tasks if task.get(field))
            suffix = f"words/tasks/{item['id']}"
            if kind != "words":
                details = item[field]
                suffix = f"{kind}/{item['id']}/{details['material']}/{details['scope']}"
            page = self.request(ENTRY + suffix)
            require(b"practice_account.js" in page and "PWA合成".encode() not in page)
            if kind == "listening":
                audio = self.request(ENTRY + suffix + "/audio/" + details["version"])
                speech.validate(io.BytesIO(audio))

    def check(self, data):
        self.login(data)
        self.exercises()
        self.request(ENTRY + "logout", status=302)
        require(b'name="password"' in self.request(ENTRY))
