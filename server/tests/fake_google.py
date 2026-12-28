"""A stand-in for Google (its sign-in by code, and Drive), for the tests and
for maOS Admin's browser test: nothing reaches the real one."""

import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, parse_qsl, unquote, urlsplit

CLIENT = "123456-abc.apps.googleusercontent.com"
SECRET = "GOCSPX-abcdefghijkl"


class FakeGoogle:
    def __init__(self):
        self.answers = []             # what the owner does, one per question: an error, or "yes" (none left: "yes")
        self.refuse = {}              # {part of a path: (status, answer)}: Google refuses this
        self.files = {}               # id -> {"id", "name", "parents", "appProperties", "data"}
        self.asked = []               # every call: (method, path)
        self.token = None             # the lasting access given
        self.scope = "https://www.googleapis.com/auth/drive.file"
        self.damage = False           # what arrives is not what was sent
        self.page = 100               # files a page
        self.count = 0
        fake = self

        class H(BaseHTTPRequestHandler):
            def answer(self, status, value=None, headers=None):
                body = b"" if value is None else json.dumps(value).encode("utf-8")
                self.send_response(status)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_one(self):
                url = urlsplit(self.path)
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                fake.asked.append((self.command, url.path))
                for part, (status, value) in fake.refuse.items():
                    if part in self.command + " " + url.path:
                        return self.answer(status, value)
                fake.call(self, url.path, dict(parse_qsl(url.query)), body)

            do_GET = do_POST = do_PUT = do_DELETE = handle_one

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def copies(self):
        return sorted(f["name"] for f in self.files.values() if f["parents"])

    def put(self, name, parents=(), data=b"", props=None):
        self.count += 1
        fid = "f%d" % self.count
        self.files[fid] = {"id": fid, "name": name, "parents": list(parents), "appProperties": props or {}, "data": data}
        return fid

    def call(self, h, path, query, body):
        if path in ("/device/code", "/token"):
            return self.sign_in(h, path, {k: v[0] for k, v in parse_qs(body.decode("ascii")).items()})
        if path == "/session":                       # the place an upload was given: no sign-in there
            f = self.files[query["id"]]
            f["data"] = body[:-1] if self.damage else body
            return h.answer(200, self.told(f))
        if h.headers.get("Authorization") != "Bearer day-" + str(self.token):
            return h.answer(401, {"error": {"code": 401, "status": "UNAUTHENTICATED", "errors": [{"reason": "authError"}]}})
        if path == "/upload/drive/v3/files":
            meta = json.loads(body)
            fid = self.put(meta["name"], meta["parents"])
            return h.answer(200, headers={"Location": self.url + "/session?id=" + fid})
        if path == "/drive/v3/files" and h.command == "POST":
            meta = json.loads(body)
            return h.answer(200, {"id": self.put(meta["name"], props=meta["appProperties"])})
        if path == "/drive/v3/files":
            q = query["q"]
            assert q.endswith(" and trashed = false"), q
            parent = re.match(r"'(\w+)' in parents", q)
            prop = re.match(r"appProperties has { key='(\w+)' and value='(\w+)' }", q)
            assert parent or prop, q
            found = [f for f in self.files.values()
                     if (parent.group(1) in f["parents"] if parent else f["appProperties"].get(prop.group(1)) == prop.group(2))]
            at = int(query.get("pageToken", 0))
            more = {"nextPageToken": str(at + self.page)} if len(found) > at + self.page else {}
            return h.answer(200, dict(more, files=[self.told(f) for f in found[at:at + self.page]]))
        fid = unquote(path.rsplit("/", 1)[1])
        if h.command == "DELETE" and fid in self.files:
            del self.files[fid]
            return h.answer(204)
        return h.answer(404, {"error": {"code": 404, "errors": [{"reason": "notFound"}]}})

    @staticmethod
    def told(f):
        return {"id": f["id"], "name": f["name"], "size": str(len(f["data"])),
                "md5Checksum": hashlib.md5(f["data"], usedforsecurity=False).hexdigest()}

    def sign_in(self, h, path, form):
        if form.get("client_id") != CLIENT:
            return h.answer(401, {"error": "invalid_client"})
        if path == "/device/code":
            assert form["scope"] == "https://www.googleapis.com/auth/drive.file"
            self.count += 1
            return h.answer(200, {"device_code": "device", "user_code": "ABCD-%04d" % self.count, "interval": 0,
                                  "verification_url": "https://www.google.com/device", "expires_in": 1800})
        if form.get("client_secret") != SECRET:
            return h.answer(401, {"error": "invalid_client"})
        if form["grant_type"] == "refresh_token":
            if form["refresh_token"] != self.token:
                return h.answer(400, {"error": "invalid_grant"})
            return h.answer(200, {"access_token": "day-" + self.token, "expires_in": 3599})
        said = self.answers.pop(0) if self.answers else "yes"
        if said != "yes":
            return h.answer(428 if said == "authorization_pending" else 403, {"error": said})
        self.count += 1
        self.token = "lasting-%d" % self.count
        return h.answer(200, {"access_token": "day-" + self.token, "refresh_token": self.token, "scope": self.scope})
