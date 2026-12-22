"""Loopback previews of approved project snapshots in offline, expiring containers."""

import atexit
import http.client
import json
import re
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from vassilflow.sandbox.project_runner import _command, _docker, _docker_env, _stop

LIFETIME = 3600
_MAX_BODY = 2 * 1024 * 1024
_LOCK = threading.Lock()
_SERVICES = {}
_SLOTS = threading.BoundedSemaphore(4)

# The only incoming bytes are a server-built archive. Never mount a host path
# or forward a credential. Even the public-facing HTTP server is outside Docker.
_BOOT = """
import os, sys, time
while not os.path.isfile('/tmp/ready'):
    time.sleep(.1)
os.chdir('/tmp/project')
if sys.argv[1] == 'static':
    import http.server
    http.server.ThreadingHTTPServer(('127.0.0.1',8000),http.server.SimpleHTTPRequestHandler).serve_forever()
else:
    import uvicorn
    os.environ.update(DATABASE_URL='sqlite://',APP_ENV='test')
    sys.path.insert(0,os.getcwd())
    uvicorn.run(sys.argv[1],host='127.0.0.1',port=8000,proxy_headers=False)
"""
_UPLOAD = """
import io,sys,zipfile
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:
    z.extractall('/tmp/project')
open('/tmp/ready','xb').close()
"""
# This relay runs with isolated Python outside the project import path.
# No arbitrary headers, redirects, browser cookies or Docker network.
_RELAY = """
import http.client,sys,json
method,path,kind = json.loads(sys.stdin.buffer.readline())
c=http.client.HTTPConnection('127.0.0.1',8000,timeout=10)
c.request(method,path,sys.stdin.buffer.read(),{'Content-Type':kind})
r=c.getresponse()
data=r.read(2097153)
print(json.dumps([r.status,r.getheader('Content-Type','application/octet-stream')[:200]]),flush=True)
sys.stdout.buffer.write(data)
"""


def validate_entry(entry: str) -> None:
    if len(entry) > 180 or entry != "static" and not re.fullmatch(r"[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*:[a-zA-Z_]\w*", entry, re.ASCII):
        raise ValueError("Expected module:app")


def service_command(image: str, cidfile: Path, entry: str) -> list[str]:
    validate_entry(entry)
    return [*_command(image, cidfile, service=True), str(LIFETIME), "/usr/local/bin/python", "-I", "-B", "-c", _BOOT, entry]


def _run(command, env, data=b"", timeout=15):
    return subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, check=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def _allowed_request(host, method, headers):
    # Links from the chat use a different port. Permit top-level browser
    # navigation without granting other origins subresource or write access.
    if headers.get("Host") != host or headers.get("Origin", f"http://{host}") != f"http://{host}":
        return False
    if headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"):
        return True
    return method in ("GET", "HEAD") and headers.get("Sec-Fetch-Mode") == "navigate" and headers.get("Sec-Fetch-Dest") == "document"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def _request(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if not _allowed_request(host, self.command, self.headers):
            self.send_error(403)
            return
        if not self.path.startswith("/") or self.headers.get("Transfer-Encoding") or len(self.path) > 8192:
            self.send_error(400)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= _MAX_BODY:
                self.send_error(413)
                return
            status, kind, body = self.server.relay(self.command, self.path, self.headers.get_content_type(), self.rfile.read(size))
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data:; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (ValueError, OSError, subprocess.SubprocessError):
            self.send_error(502)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _request


class _Preview(HTTPServer):
    allow_reuse_address = False

    def __init__(self, cid, env):
        self.cid = cid
        self.env = env
        super().__init__(("127.0.0.1", 0), _Handler)

    def relay(self, method, path, kind, data):
        header = json.dumps([method, path, kind]).encode() + b"\n"
        result = _run([*_docker(), "exec", "-i", self.cid, "/usr/local/bin/python", "-I", "-c", _RELAY], self.env, header + data)
        metadata, body = result.split(b"\n", 1)
        status, content_type = json.loads(metadata)
        if type(status) is not int or not 200 <= status <= 599 or not re.fullmatch("[ -~]{1,200}", content_type) or len(body) > _MAX_BODY:
            raise ValueError
        return status, content_type, body


def _remove(cidfile, env):
    _stop(cidfile, env)
    if cidfile.is_file():
        cid = cidfile.read_text("ascii").strip()
        if not re.fullmatch("[0-9a-f]{64}", cid) or _run([*_docker(), "ps", "-aq", "--no-trunc", "--filter", f"id={cid}"], env).strip():
            raise RuntimeError("Container removal not confirmed")


def stop_service(scope, token):
    with _LOCK:
        record = _SERVICES.get((scope, token))
        if record is None:
            raise PermissionError
        server, directory, expiry = record
        expiry.cancel()
        server.shutdown()
        server.server_close()
        _remove(Path(directory.name) / "container.id", server.env)
        del _SERVICES[scope, token]
        directory.cleanup()
        _SLOTS.release()
    return f"Stopped {token}. Listener closed and container removal verified."


def _expire(scope, token):
    try:
        stop_service(scope, token)
    except PermissionError:
        pass


@atexit.register
def _shutdown():
    for scope, token in list(_SERVICES):
        _expire(scope, token)


def start_service(image, snapshot, entry, scope, token, cancelled):
    if not _SLOTS.acquire(blocking=False):
        raise TimeoutError
    directory = None
    server = None
    serving = False
    try:
        env = _docker_env()
        directory = tempfile.TemporaryDirectory(prefix="vf-service-")
        cidfile = Path(directory.name) / "container.id"
        if cancelled.is_set():
            raise InterruptedError
        _run(service_command(image, cidfile, entry), env, timeout=30)
        cid = cidfile.read_text("ascii").strip()
        if not re.fullmatch("[0-9a-f]{64}", cid):
            raise RuntimeError
        _run([*_docker(), "exec", "-i", cid, "/usr/local/bin/python", "-I", "-c", _UPLOAD], env, snapshot)
        server = _Preview(cid, env)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        serving = True
        deadline = time.monotonic() + 30
        while not cancelled.wait(0.25):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=16)
            try:
                conn.request("GET", "/", headers={"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"})
                status = conn.getresponse().status
                if 200 <= status < 400 or status == 404:
                    break
            finally:
                conn.close()
            if time.monotonic() > deadline:
                raise TimeoutError
        else:
            raise InterruptedError
        timer = threading.Timer(LIFETIME, _expire, args=(scope, token))
        timer.daemon = True
        with _LOCK:
            if cancelled.is_set() or (scope, token) in _SERVICES:
                raise InterruptedError
            _SERVICES[scope, token] = server, directory, timer
            timer.start()
        return f"HTTP GET / returned {status} at http://127.0.0.1:{server.server_port}/ . Service ID {token}. Temporary offline container for up to {LIFETIME} seconds. Use stop_project_service to stop early."
    except BaseException:
        try:
            if server:
                if serving:
                    server.shutdown()
                server.server_close()
            if directory:
                _remove(cidfile, env)
                directory.cleanup()
        finally:
            _SLOTS.release()
        raise
