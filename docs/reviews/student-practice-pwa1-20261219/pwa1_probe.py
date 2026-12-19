"""PWA-1 value probe (runs inside pwa1_child.py with the app object; stdlib only at import).

The D0 compatibility probe reduces responses to shapes (status, keys, types, a few literal
fields). This probe records the VALUES of the surfaces the pilot touches, for the same
synthetic accounts, so that a comparison between two trees catches a field that keeps its
name and type but changes its value:

* the install entry, manifest, identity and QR sign-in entry for A, C, staff and anonymous;
* the W5 desk APIs for A;
* the published mini program's home list and task details for A and C (Bearer from the
  simulated WeChat login);
* an old Cambridge link and a stale jijing link opened before sign-in: the 403 page's login
  target and where the password sign-in sends the student afterwards;
* static link inventories of the pages around the pilot, and full normalised HTML of the
  pages of an account outside the pilot.

Everything that is random per run (CSRF values, Bearer tokens) is replaced, and every task
token and owner key is replaced by a stable label, so the output can be kept as evidence.
"""

from __future__ import annotations

import hashlib
import json
import re
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit

START = "/practice/app/"
MANIFEST = START + "manifest.webmanifest"
R, L = "ielts10_test1_reading", "ielts10_test1"
TODAY = "/api/miniprogram/student/tasks/today"
# The Flask test client's own origin: an absolute Location on it is the same address as the
# relative one. Every other origin, a different port included, is kept as part of the address.
TEST_ORIGIN = "http://localhost"
HOPS = 5  # redirects followed after a sign-in before the chain counts as a loop
CSRF = re.compile(r'((?:data-csrf|value|content)=")([A-Za-z0-9_\-.]{24,})(")')


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "form" and attrs.get("action"):
            self.links.append("form:" + attrs["action"])


class Probe:
    def __init__(self, app, manifest):
        self.app, self.m = app, manifest
        self.pwa = manifest["pwa1"]
        self.labels: dict[str, str] = {}
        for key, group in self.pwa["tasks"].items():
            for name, task in group.items():
                for field, value in task.items():
                    if "token" in field:
                        self.labels[value] = f"<token:{key}.{name}>"
        self.out: dict = {}

    # ---- normalisation ----

    def norm(self, text: str) -> str:
        for value, label in sorted(self.labels.items(), key=lambda item: -len(item[0])):
            text = text.replace(value, label)
        return CSRF.sub(lambda m: m.group(1) + "<random>" + m.group(3), text)

    def norm_json(self, value):
        return json.loads(self.norm(json.dumps(value, ensure_ascii=False, sort_keys=True)))

    def canon(self, value: str) -> str:
        """Origin (unless it is the test client's own), path, sorted query and fragment. Only the
        order of query parameters and the known test origin are normalised: a different host,
        scheme or port, a lost ``#install`` or a changed business parameter stays visible."""
        if not value:
            return ""
        parts = urlsplit(value)
        origin = f"{parts.scheme}://{parts.netloc}" if (parts.scheme or parts.netloc) else ""
        if origin.lower() == TEST_ORIGIN:
            origin = ""
        query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
        return self.norm(origin + parts.path + ("?" + query if query else "")
                         + ("#" + parts.fragment if parts.fragment else ""))

    def follow(self, client, response) -> dict:
        """Follow a redirect chain one Location at a time on this client. A Location that leaves
        the test origin is recorded and never requested."""
        chain, left = [], False
        for _ in range(HOPS):
            target = response.headers.get("Location", "")
            chain.append({"status": response.status_code, "location": self.canon(target)})
            if not (300 <= response.status_code < 400 and target):
                break
            parts = urlsplit(target)
            if (parts.scheme or parts.netloc) and f"{parts.scheme}://{parts.netloc}".lower() != TEST_ORIGIN:
                left = True
                break
            response = client.get(parts.path + ("?" + parts.query if parts.query else ""))
        else:
            chain.append({"status": response.status_code, "location": "<more redirects>"})
        return {"chain": chain, "left_test_origin": left, "final_status": response.status_code,
                "final": self.page(response) if not left else {}}

    def location(self, response) -> str:
        return self.canon(response.headers.get("Location", ""))

    def page(self, response) -> dict:
        body = response.get_data(as_text=True)
        entry = {"status": response.status_code, "location": self.location(response),
                 "cache": response.headers.get("Cache-Control", ""), "type": response.mimetype}
        if response.mimetype == "text/html":
            text = self.norm(body)
            parser = _Links()
            parser.feed(text)
            entry["links"] = sorted(set(parser.links))
            entry["html_sha256"] = hashlib.sha256(text.encode()).hexdigest()
            entry["markers"] = {name: marker in text for name, marker in (
                ("manifest_link", 'rel="manifest"'), ("install_link", 'id="installLink"'),
                ("qr_entry", 'id="qrLoginToggle"'), ("desk", 'class="sp-desk"'),
                ("classic_tasks", 'id="practiceAssignedTasks"'), ("app_window", "data-app-window"))}
        elif response.mimetype and "json" in response.mimetype:
            entry["json"] = self.norm_json(response.get_json(silent=True))
        return entry

    # ---- accounts ----

    def web(self, key):
        client = self.app.test_client()
        users = self.pwa["users"]
        username = users[key]["username"] if key in users else self.m["users"][key]["username"]
        response = client.post("/login", data={"username": username, "password": self.m["password"]})
        self.out[f"{key}.login"] = {"status": response.status_code, "location": self.location(response)}
        return client

    def bearer(self, key):
        client = self.app.test_client()
        response = client.post("/api/wechat/login", json={"code": f"synthetic-pwa1_{key}"})
        data = response.get_json(silent=True) or {}
        token = data.get("token") or (data.get("data") or {}).get("token")
        self.out[f"{key}.mp.login"] = {"status": response.status_code, "token": bool(token)}
        return client, {"Authorization": f"Bearer {token}"}

    def owner(self, client) -> str:
        data = client.get("/api/practice/identity").get_json(silent=True) or {}
        return data.get("owner_key") or ""

    def get(self, name, client, path, **kwargs):
        self.out[name] = self.page(client.get(path, **kwargs))

    # ---- groups ----

    def pilot_surfaces(self):
        actors = {"anonymous": self.app.test_client()}
        for key in ("a", "c", "teacher", "parent", "admin"):
            actors[key] = self.web(key)
        # Every owner key is a per-run HMAC: label each before anything is recorded.
        for key, client in actors.items():
            value = self.owner(client)
            if value:
                self.labels[value] = f"<owner:{key}>"
        owner_a = next((v for v, label in self.labels.items() if label == "<owner:a>"), "")
        for key, client in actors.items():
            self.get(f"{key}.app_entry", client, START)
            self.get(f"{key}.manifest", client, MANIFEST)
            head = client.head(MANIFEST, headers={"X-Practice-Owner": owner_a or "none"})
            self.out[f"{key}.manifest_head_owner_a"] = head.status_code
            self.out[f"{key}.identity"] = self.norm_json(client.get("/api/practice/identity").get_json(silent=True))
            self.get(f"{key}.practice", client, "/practice")
            self.get(f"{key}.practice_classic", client, "/practice?layout=classic")
            self.get(f"{key}.student_today", client, "/student/today")
            self.get(f"{key}.reading_tests", client, "/reading/tests")
        for name, query in (("app", {"next": START, "entry": "qr"}), ("designated", {"next": "/practice", "entry": "qr"}),
                            ("plain", {})):
            self.get(f"anonymous.login_{name}", self.app.test_client(), "/login", query_string=query)
        return actors

    def desk_apis(self, client):
        for name, path in (("tasks", "/api/practice/tasks"), ("recent", "/api/practice/recent"),
                           ("mock_exams", "/api/practice/mock-exams"), ("history", "/api/practice/history?limit=10"),
                           ("library_reading", "/api/practice/library/reading"),
                           ("library_listening", "/api/practice/library/listening")):
            self.get(f"a.desk.{name}", client, path)

    def mini_program(self):
        for key in ("a", "c"):
            client, auth = self.bearer(key)
            self.get(f"{key}.mp.today", client, TODAY, headers=auth)
            for name, task in self.pwa["tasks"][key].items():
                self.get(f"{key}.mp.task_{name}", client, f"/api/miniprogram/student/tasks/{task['id']}", headers=auth)

    def old_links(self):
        a = self.pwa["tasks"]["a"]
        reading = f"/reading/test/{R}?task_id={a['reading']['id']}&token={a['reading']['reading_access_token']}&passage=2"
        listening = (f"/listening/test/{L}?task_id={a['listening']['id']}"
                     f"&token={a['listening']['listening_access_token']}&section=2")
        stale = f"/listening/jijing/{self.m.get('jijing_part') or 'jijing_10_test_22_part_1_1663'}?task_id={a['jijing']['id']}&token=synthetic-stale"
        for name, link in (("reading", reading), ("listening", listening), ("jijing_stale", stale)):
            anonymous = self.app.test_client()
            denied = anonymous.get(link)
            text = denied.get_data(as_text=True)
            found = re.search(r'href="(/login\?[^"]+)"', text)
            login_href = found.group(1).replace("&amp;", "&") if found else ""
            self.out[f"old_link.{name}.anonymous"] = {"status": denied.status_code, "login_href": self.norm(login_href)}
            next_value = dict(parse_qsl(urlsplit(login_href).query)).get("next", "")
            client = self.app.test_client()
            back = client.post("/login", data={"username": self.pwa["users"]["a"]["username"],
                                               "password": self.m["password"], "next": next_value})
            walked = self.follow(client, back)
            self.out[f"old_link.{name}.after_login"] = {
                "status": back.status_code, "location": self.location(back),
                "returns_to_link": self.location(back) == self.canon(link),
                "chain": walked["chain"], "left_test_origin": walked["left_test_origin"]}
            # Where the student actually lands by following those Locations, not a direct request.
            landed = walked["final"]
            self.out[f"old_link.{name}.signed_in"] = {"status": walked["final_status"],
                                                      "html_sha256": landed.get("html_sha256"),
                                                      "markers": landed.get("markers")}

    def run(self):
        actors = self.pilot_surfaces()
        self.desk_apis(actors["a"])
        self.mini_program()
        self.old_links()
        return self.out


def run(app, manifest):
    return Probe(app, manifest).run()
