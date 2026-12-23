"""Petit serveur WebDAV factice (PROPFIND + GET + authentification) pour les tests."""
import base64
import email.utils
import hashlib
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def serve(folder: Path, user="greg", password="secret", prefix="/remote.php/dav/files/greg/depot"):
    folder = Path(folder)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _auth(self):
            exp = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
            if self.headers.get("Authorization") != exp:
                self.send_response(401); self.end_headers(); return False
            return True

        def do_PROPFIND(self):
            if not self._auth():
                return
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if urllib.parse.unquote(self.path).rstrip("/") != prefix:
                self.send_response(404); self.end_headers(); return
            qp = urllib.parse.quote(prefix)
            items = [f'<d:response><d:href>{qp}/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat></d:response>']
            for p in sorted(folder.iterdir()):
                st = p.stat()
                etag = hashlib.md5(f"{p.name}{st.st_size}{st.st_mtime}".encode()).hexdigest()
                items.append(
                    f'<d:response><d:href>{qp}/{urllib.parse.quote(p.name)}</d:href><d:propstat><d:prop>'
                    f'<d:getetag>"{etag}"</d:getetag><d:getcontentlength>{st.st_size}</d:getcontentlength>'
                    f'<d:getlastmodified>{email.utils.formatdate(st.st_mtime, usegmt=True)}</d:getlastmodified>'
                    f'<d:resourcetype/></d:prop></d:propstat></d:response>')
            body = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' + "".join(items) + "</d:multistatus>").encode()
            self.send_response(207)
            self.send_header("Content-Type", "application/xml"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            if not self._auth():
                return
            name = urllib.parse.unquote(self.path)[len(prefix) + 1:]
            p = folder / name
            if not p.is_file():
                self.send_response(404); self.end_headers(); return
            data = p.read_bytes()
            self.send_response(200); self.send_header("Content-Length", str(len(data)))
            self.end_headers(); self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}{prefix}"


def serve_cloud(root: Path, users: dict[str, str], lecture_seule: set[str] = frozenset()):
    """Nextcloud factice à plusieurs comptes, qui voient tous les mêmes dossiers partagés.
    PROPFIND, GET, PUT conditionnel (If-Match, If-None-Match) et MKCOL. Renvoie (serveur, adresse(compte))."""
    root = Path(root)
    lock = threading.Lock()
    tag = lambda p: '"' + hashlib.md5(p.read_bytes()).hexdigest() + '"'          # noqa: E731

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _answer(self, code, body=b"", headers=None):
            self.send_response(code)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _target(self):
            """Fichier visé, ou None si l'accès est refusé (réponse déjà envoyée)."""
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            auth = base64.b64decode((self.headers.get("Authorization") or "Basic Og==")[6:]).decode()
            user, _, pw = auth.partition(":")
            if users.get(user) != pw:
                return self._answer(401)
            head = f"/remote.php/dav/files/{user}/"
            path = urllib.parse.unquote(self.path)
            if not path.startswith(head) or ".." in path:
                return self._answer(404)
            self.user, self.body = user, data
            return root / path[len(head):].strip("/")

        def do_PROPFIND(self):
            d = self._target()
            if d is None:
                return
            if not d.is_dir():
                return self._answer(404)
            here = self.path.rstrip("/")
            items = [f"<d:response><d:href>{here}/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat></d:response>"]
            items += [f"<d:response><d:href>{here}/{urllib.parse.quote(p.name)}</d:href><d:propstat><d:prop><d:getetag>{tag(p)}</d:getetag>"
                      f"<d:getcontentlength>{p.stat().st_size}</d:getcontentlength><d:resourcetype/></d:prop></d:propstat></d:response>"
                      for p in sorted(d.iterdir()) if p.is_file()]
            self._answer(207, ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' + "".join(items) + "</d:multistatus>").encode())

        def do_GET(self):
            p = self._target()
            if p is None:
                return
            if not p.is_file():
                return self._answer(404)
            srv.lus.append(p.name)
            with lock:
                data, etag = p.read_bytes(), tag(p)
            self._answer(200, data, {"ETag": etag})

        def do_MKCOL(self):
            p = self._target()
            if p is None:
                return
            if p.exists():
                return self._answer(405)
            if self.user in lecture_seule:
                return self._answer(403)
            p.mkdir()
            self._answer(201)

        def do_PUT(self):
            p = self._target()
            if p is None:
                return
            if self.user in lecture_seule:
                return self._answer(403)
            if not p.parent.is_dir():
                return self._answer(409)
            with lock:
                want = self.headers.get("If-Match")
                if (self.headers.get("If-None-Match") == "*" and p.exists()) or (want and (not p.exists() or tag(p) != want)):
                    return self._answer(412)
                p.write_bytes(self.body)
            self._answer(201)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.lus = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, lambda user, folder: f"http://127.0.0.1:{srv.server_address[1]}/remote.php/dav/files/{user}/{urllib.parse.quote(folder)}"
