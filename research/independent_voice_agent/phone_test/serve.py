"""Offline handover test on a phone. Serves the page, the models and the test recordings to a phone on the same Wi-Fi.

    backend/.venv/bin/python research/independent_voice_agent/phone_test/serve.py

Reads the models and writes only to test_results/phone/. Stop it with Ctrl+C.
The microphone only works over https, so a certificate is made for this run and deleted at the end. The phone warns about it once.
"""
import base64
import errno
import json
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
SITE = HERE / "site"
MODELS = HERE.parent / "models"
RESULTS = HERE.parent / "test_results" / "phone"
TYPES = {".html": "text/html; charset=utf-8", ".mjs": "text/javascript", ".wasm": "application/wasm", ".js": "text/javascript", ".json": "application/json", ".wav": "audio/wav"}
CODE = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz") for _ in range(5))  # others on the Wi-Fi cannot guess the page


class Handler(BaseHTTPRequestHandler):
    def find(self):
        parts = unquote(self.path.split("?")[0]).strip("/").split("/")
        if parts[0] != CODE or any(p.startswith(".") for p in parts):
            return None
        rest = parts[1:] or ["index.html"]
        if rest[0] == "models" and len(rest) == 3:
            path, root = MODELS / ("parakeet-en" if rest[1] == "en" else f"indicconformer-{rest[1]}") / rest[2], MODELS
        else:
            path, root = SITE.joinpath(*rest), SITE
        path = path.resolve()
        return path if path.is_relative_to(root.resolve()) and path.is_file() else None

    def do_GET(self):
        if self.path == f"/{CODE}":  # the page needs the slash for its own files
            self.send_response(301)
            self.send_header("Location", f"/{CODE}/")
            self.end_headers()
            return
        path = self.find()
        if not path:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(path.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")  # these two let the model use several processor cores
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.end_headers()
        try:
            with path.open("rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        parts = self.path.strip("/").split("/")
        wav = len(parts) == 3 and parts[1] == "recording" and (RESULTS / f"{Path(parts[2]).name}.json").is_file() and not (RESULTS / f"{Path(parts[2]).name}.wav").exists()
        if parts[0] != CODE or not (parts[1:] == ["results"] and 0 < size < 1_000_000 or wav and 0 < size < 12_000_000):
            self.send_error(404)
            return
        body = self.rfile.read(size)
        RESULTS.mkdir(parents=True, exist_ok=True)
        if wav:
            (RESULTS / f"{Path(parts[2]).name}.wav").write_bytes(body)
            answer = b"{}"
            print("Recording received. Tell Claude: done")
        else:
            try:
                data = json.loads(body)
            except ValueError:
                self.send_error(400)
                return
            name = time.strftime("%Y-%m-%d_%H%M%S") + "_" + secrets.token_hex(2)
            (RESULTS / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            answer = json.dumps({"name": name}).encode()
            print("\nResults received from the phone.")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *_):
        pass


class AppResults(BaseHTTPRequestHandler):
    """The app sends its results here (plain http on the Wi-Fi: the app cannot trust this Mac's own certificate).
    Only one door: POST /<code>/app-results with {"result": {...}, "wav": base64}. Written next to the phone page's results."""

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.path.strip("/").split("/") != [CODE, "app-results"] or not 0 < size < 30_000_000:
            self.send_error(404)
            return
        try:
            data = json.loads(self.rfile.read(size))
            result, wav = data["result"], base64.b64decode(data["wav"]) if data.get("wav") else None
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        RESULTS.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y-%m-%d_%H%M%S") + "_" + secrets.token_hex(2)
        result["page"] = "app"
        (RESULTS / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        if wav:
            (RESULTS / f"{name}.wav").write_bytes(wav)
        print(f"\nResults{' and recording' if wav else ''} received from the app. Tell Claude: done")
        answer = json.dumps({"name": name}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, *_):
        pass


def address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # sends nothing; only asks which network is in use
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    hinted = False

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if not isinstance(error, OSError):
            super().handle_error(request, client_address)
        elif error.errno == errno.ENOTCONN and not self.hinted:  # cut off before the phone could ask for anything
            self.hinted = True
            print("\nA phone reached this Mac but was cut off. If it shows 'connection was lost', the Mac's firewall is probably"
                  "\nblocking Python: System Settings > Network > Firewall > Options > Python > Allow incoming connections.")


def certificate(folder: Path, ip: str) -> ssl.SSLContext:
    (folder / "openssl.cnf").write_text(f"[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=GoldenHour phone test\n[ext]\nsubjectAltName=IP:{ip}\nbasicConstraints=critical,CA:FALSE\n")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-sha256", "-config", str(folder / "openssl.cnf"),
                    "-keyout", str(folder / "key.pem"), "-out", str(folder / "cert.pem")], check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / "cert.pem", folder / "key.pem")
    return context


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8020
    ip = address()
    server = Server(("0.0.0.0", port), Handler)
    app_door = Server(("0.0.0.0", port + 1), AppResults)
    threading.Thread(target=app_door.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        # The handshake happens in each phone's own thread, so one slow phone does not hold up the rest
        server.socket = certificate(Path(tmp), ip).wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        print(f"\nOpen this on the phone (same Wi-Fi as this Mac):\n\n    https://{ip}:{port}/{CODE}\n\nChrome warns that the connection is not private, because this Mac made its own certificate."
              "\nPress Advanced, then Proceed. Do this only for this address."
              f"\n\nIn the GoldenHour app, type this as the Mac address:\n\n    {ip}:{port + 1}/{CODE}\n\nStop with Ctrl+C.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
