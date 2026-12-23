#!/usr/bin/env python3
"""Stands in for llama-server: the model file says how fast it claims to be, or "broken" to die at once."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

args = sys.argv[1:]
model = args[args.index("-m") + 1]
with open(model, "rb") as f:
    claim = f.readline().decode().strip()
if claim == "broken":
    sys.exit(1)


def said(what):
    """A test makes a file of this name in up's folder to put every model in that state."""
    return os.path.exists(os.path.join(os.path.dirname(model), "../..", what))


class Handler(BaseHTTPRequestHandler):
    def answer(self, body):
        text = json.dumps(body, separators=(",", ":")).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def do_GET(self):
        self.answer({"status": "ok", "modalities": {"vision": "--mmproj" in args}, "pid": os.getpid(),
                     "is_sleeping": said("asleep"), "is_processing": said("answering")})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.answer({"timings": {"predicted_per_second": float(claim)}})

    def log_message(self, *_):
        pass


HTTPServer(("127.0.0.1", int(args[args.index("--port") + 1])), Handler).serve_forever()
