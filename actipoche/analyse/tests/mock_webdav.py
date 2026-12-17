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
