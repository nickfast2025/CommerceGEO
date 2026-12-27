"""CommerceGEO desktop workbench. Serve only its fixed assets on loopback."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import webbrowser

if __package__:
    from . import merchant
else:
    import merchant

ROOT = Path(__file__).resolve().parents[1]
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/mark.svg": ("mark.svg", "image/svg+xml")}
EXAMPLES = {"/sample/" + name: name for name in ("laptop", "earbuds", "variants", "offers")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No file names, queries, products or shopper data in request logs.

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def _send(self, data, kind, status=200, download=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="' + download + '"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, data, status=200):
        self._send(json.dumps(data, ensure_ascii=True, allow_nan=False).encode(),
                   "application/json", status)

    def _local(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get("Host") == host and
                self.headers.get("Origin") in (None, "http://" + host))

    def do_GET(self):
        if not self._local():
            return self._json({"error": "Local requests only"}, 403)
        path = self.path.partition("?")[0]
        if path in STATIC:
            file, kind = STATIC[path]
            return self._send((ROOT / "web" / file).read_bytes(), kind + "; charset=utf-8")
        if path in EXAMPLES:
            file = ROOT / "assets" / (EXAMPLES[path] + ".json")
            return self._json(merchant.import_data(file.read_bytes(), "json"))
        if path == "/template.xlsx":
            return self._send(merchant.workbook.template(),
                              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              download="CommerceGEO-template.xlsx")
        return self._json({"error": "Not found"}, 404)

    def do_POST(self):
        if not self._local() or self.headers.get("X-CommerceGEO") != "local":
            return self._json({"error": "Local requests only"}, 403)
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            # The editor sends two snapshots as escaped JSON for a retest.
            limit = merchant.MAX_BYTES * 4 if self.path in ("/review", "/rectification.xlsx") else merchant.MAX_BYTES
            if not 0 <= size <= limit:
                return self._json({"error": "资料较大，请分批检查。每个导入文件最多 5 MB。"}, 413)
            raw = self.rfile.read(size)
            if self.path == "/check":
                result = merchant.check(merchant.load_json(raw))
            elif self.path in ("/review", "/rectification.xlsx"):
                result = merchant.review(merchant.load_json(raw))
                if self.path.endswith(".xlsx"):
                    return self._send(
                        merchant.workbook.rectification(result, result.get("comparison")),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        download="CommerceGEO-actions.xlsx")
            elif self.path.startswith("/import/"):
                result = merchant.import_data(raw, self.path[len("/import/"):])
            else:
                return self._json({"error": "Not found"}, 404)
            self._json(result)
        except UnicodeError:
            self._json({"error": "请将文本另存为 UTF-8，或使用 Excel 模板。"}, 400)
        except (ValueError, OverflowError, RecursionError) as exc:
            self._json({"error": str(exc)[:500]}, 400)


def serve(port=0, auto_open=False):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print("CommerceGEO  " + url + "\nCtrl+C stops this local session.", flush=True)
        if auto_open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=0, help="Default: automatically choose a free port")
    cli.add_argument("--open", action="store_true", help="Open in the default browser")
    args = cli.parse_args()
    serve(args.port, args.open)
