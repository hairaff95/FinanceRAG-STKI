"""Vercel entry point for the redesigned FIN RAG application."""

import io
import json
import os
import re
import ssl
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import certifi
from flask import Flask, Response, jsonify, request, send_from_directory

from redesain.app_web_redesain import CORPUS_DIR, FINCRAGRequestHandler


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 12_000
PUBLIC_DIR = Path(__file__).resolve().parent / "redesain"


class FlaskRequestAdapter:
    """Bridge the local server's route handlers to a Flask response."""

    def __init__(self):
        self.path = request.full_path
        self.status = 200
        self.headers = Message()
        if request.content_type:
            self.headers["Content-Type"] = request.content_type
        body = request.get_data() if request.method == "POST" else b""
        self.headers["Content-Length"] = str(len(body))
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.response_headers = {}

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def send_error(self, status):
        self.status = status

    def response(self):
        return Response(self.wfile.getvalue(), self.status, self.response_headers)


def supabase_config():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url) or not key.startswith("sb_publishable_"):
        return "", ""
    return url, key


@app.get("/api/cloud-config")
def cloud_config():
    url, key = supabase_config()
    if not url or not key:
        return jsonify(message="Supabase belum dikonfigurasi."), 503
    return jsonify(url=url, publishableKey=key)


@app.get("/cloud-history.js")
def cloud_script():
    return send_from_directory(PUBLIC_DIR, "cloud_history.js")


@app.get("/fin-rag/pdf/<doc_id>")
def serve_pdf(doc_id):
    if not re.fullmatch(r"DOC_[0-9]{2}", doc_id):
        return "", 404
    return send_from_directory(CORPUS_DIR, f"{doc_id}.pdf", mimetype="application/pdf")


@app.post("/api/fin-rag")
def answer():
    handler = FlaskRequestAdapter()
    FINCRAGRequestHandler.do_POST(handler)
    return handler.response()


@app.get("/")
@app.get("/<path:route>")
def page(route=""):
    handler = FlaskRequestAdapter()
    FINCRAGRequestHandler.do_GET(handler)
    if route.rstrip("/") == "chat":
        response = handler.response()
        html = response.get_data(as_text=True)
        html = html.replace("<body>", '<body data-cloud-history="true">', 1)
        html = html.replace("</body>", '<script type="module" src="/cloud-history.js"></script></body>', 1)
        response.set_data(html)
        return response
    return handler.response()
