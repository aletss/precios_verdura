"""Relay mínimo para usar con lambda_function.py cuando SNIIM bloquea IPs de AWS.

Ejecutar en una máquina con IP permitida (PC/casa/VPS no bloqueado):
  pip install flask
  FETCH_PROXY_TOKEN=secreto python fetch_proxy_relay.py

En la Lambda configurar:
  FETCH_PROXY_URL=https://tu-host/fetch
  FETCH_PROXY_TOKEN=secreto

Contrato: POST JSON {"url": "...", "form": {"k":"v"} | null} -> {"html": "..."}
Solo reenvía a economia-sniim.gob.mx.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
TOKEN = os.environ.get("FETCH_PROXY_TOKEN", "")
ALLOWED_HOST = "www.economia-sniim.gob.mx"
UA = os.environ.get(
    "SNIIM_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
)


@app.post("/fetch")
def fetch():
    if TOKEN and request.headers.get("Authorization") != f"Bearer {TOKEN}":
        return jsonify({"error": "unauthorized"}), 401
    body = request.get_json(force=True) or {}
    url = str(body.get("url") or "")
    if urlparse(url).hostname != ALLOWED_HOST:
        return jsonify({"error": "host not allowed"}), 400
    form = body.get("form")
    headers = {"User-Agent": UA, "Accept-Language": "es-MX,es;q=0.9"}
    resp = requests.post(url, data=form, headers=headers, timeout=30) if form else requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    resp.encoding = resp.encoding or "utf-8"
    return jsonify({"html": resp.text, "status": resp.status_code})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
