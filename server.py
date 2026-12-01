import http.server
import socketserver
import json
import os
import threading
import time
import logging
from typing import Any, Callable, Optional

logger = logging.getLogger("CS2Radar.Server")

WEB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "web"))

class CS2RadarHTTPHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    data_provider = None
    toggle_demo_callback = None
    debug_provider = None
    server_ref = None

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def handle(self) -> None:
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def do_GET(self) -> None:
        try:
            path = self.path.split('?')[0]
            if path == "/" or path == "":
                path = "/index.html"

            if path == "/api/radar":
                data = self.data_provider() if self.data_provider else {}
                self.send_json_response(data)
            elif path == "/api/stream":
                self.handle_sse_stream()
            elif path == "/api/status":
                data = self.data_provider() if self.data_provider else {}
                self.send_json_response({
                    "status": "online",
                    "is_demo": data.get("m_is_demo", False),
                    "map": data.get("m_map", "de_dust2"),
                    "player_count": len(data.get("m_players", []))
                })
            elif path == "/api/debug":
                try:
                    dbg = self.debug_provider() if self.debug_provider else {}
                except Exception as e:
                    dbg = {"error": f"debug_provider failed: {e}"[:200]}
                self.send_json_response(dbg if isinstance(dbg, dict) else {"error": "bad debug payload"})
            else:
                self.serve_static_file(path)
        except Exception as e:
            logger.debug(f"HTTP GET error for {self.path}: {e}")

    def do_POST(self) -> None:
        try:
            if self.path == "/api/toggle_demo":
                if self.toggle_demo_callback:
                    new_state = self.toggle_demo_callback()
                    self.send_json_response({"success": True, "demo_mode": new_state})
                else:
                    self.send_json_response({"success": False, "error": "Callback missing"})
            elif self.path == "/api/shutdown":
                self.send_json_response({"success": True, "status": "shutting down"})
                if self.server_ref:
                    threading.Thread(target=self.server_ref.shutdown, daemon=True).start()
            else:
                self.send_error(404, "Not Found")
        except Exception as e:
            logger.debug(f"HTTP POST error: {e}")

    def serve_static_file(self, rel_path: str) -> None:
        rel_path = rel_path.lstrip('/')
        file_path = os.path.normpath(os.path.join(WEB_DIR, rel_path))

        # Security check: prevent directory traversal
        if not file_path.startswith(WEB_DIR):
            self.send_error(403, "Forbidden")
            return

        if not os.path.exists(file_path) or os.path.isdir(file_path):
            self.send_error(404, "File Not Found")
            return

        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".json": "application/json",
            ".svg": "image/svg+xml"
        }
        ext = os.path.splitext(file_path)[1].lower()
        content_type = content_types.get(ext, "application/octet-stream")

        try:
            with open(file_path, "rb") as f:
                content = f.read()

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("ngrok-skip-browser-warning", "1")
            self.end_headers()
            self.wfile.write(content)
            self.wfile.flush()
        except Exception as e:
            logger.debug(f"Error serving static file {file_path}: {e}")

    def send_json_response(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ngrok-skip-browser-warning", "1")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()

    def handle_sse_stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("ngrok-skip-browser-warning", "1")
        self.end_headers()

        logger.info(f"New web radar client connected from {self.client_address[0]}")

        try:
            while True:
                try:
                    data = self.data_provider() if self.data_provider else {}
                except Exception as e:
                    logger.debug(f"SSE data_provider error: {e}")
                    data = {}
                payload = f"data: {json.dumps(data)}\n\n".encode('utf-8')
                self.wfile.write(payload)
                self.wfile.flush()
                time.sleep(0.016) # ~60 Hz stream rate
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            logger.info(f"Client disconnected {self.client_address[0]}")
        except Exception as e:
            logger.debug(f"SSE stream ended: {e}")

class ThreadedHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True

def start_web_server(
    host: str = "0.0.0.0",
    port: int = 22000,
    data_provider: Optional[Callable[[], dict]] = None,
    toggle_demo_callback: Optional[Callable[[], bool]] = None,
    debug_provider: Optional[Callable[[], dict]] = None
) -> None:
    class CustomHandler(CS2RadarHTTPHandler):
        pass

    CustomHandler.data_provider = staticmethod(data_provider) if data_provider else None
    CustomHandler.toggle_demo_callback = staticmethod(toggle_demo_callback) if toggle_demo_callback else None
    CustomHandler.debug_provider = staticmethod(debug_provider) if debug_provider else None

    while True:
        try:
            server = ThreadedHTTPServer((host, port), CustomHandler)
        except (OSError, ValueError, ConnectionError) as e:
            logger.error(f"Web server socket error ({e}); retrying in 1s")
            time.sleep(1)
            continue
        CustomHandler.server_ref = server
        logger.info(f"CS2 Web Radar server running on http://localhost:{port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logger.info("Shutting down web server")
        finally:
            server.server_close()
        break
