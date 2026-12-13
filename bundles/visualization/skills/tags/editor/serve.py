"""Serve the layer editor for one run folder on this machine only.
usage: python serve.py <run folder> [port]
The run folder holds layers.json, the layer PNGs and the render. The page is at
http://127.0.0.1:<port>/editor.html. Saving writes edits.json and preview.png
into the run folder; nothing else can be written."""
import http.server, json, os, socketserver, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.abspath(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 0
WRITABLE = {"edits.json", "preview.png", "tags_edited.svg"}


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=RUN, **k)

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/editor.html"):
            body = open(os.path.join(HERE, "editor.html"), "rb").read()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        return super().do_GET()

    def do_POST(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        name = (q.get("name") or [""])[0]
        if name not in WRITABLE:
            self.send_error(403); return
        n = int(self.headers.get("Content-Length", 0))
        open(os.path.join(RUN, name), "wb").write(self.rfile.read(n))
        self.send_response(200); self.end_headers(); self.wfile.write(b"saved")

    def log_message(self, *a):
        pass


socketserver.ThreadingTCPServer.daemon_threads = True
with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), H) as s:
    print(f"editor: http://127.0.0.1:{s.server_address[1]}/editor.html", flush=True)
    s.serve_forever()
