"""HTTP transport for Streamlit. Saved keys and storage clients stay in FastAPI."""

import json
import os
from urllib.parse import urlparse

import httpx
import streamlit as st


class ApiError(RuntimeError):
    pass


@st.cache_resource
def client():
    url = os.getenv("ORBIT_API_URL", "http://127.0.0.1:8000").rstrip("/")
    token = os.getenv("ORBIT_API_TOKEN")
    headers = {}
    if url != "http://127.0.0.1:8000":
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname or not token:
            raise ApiError("Configure the HTTPS API address and service token in Streamlit secrets.")
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(base_url=url, headers=headers, timeout=300, trust_env=False)


def check(response):
    if response.is_error:
        response.read()
        try:
            message = response.json()["detail"]
        except (ValueError, KeyError):
            message = "The tutor service could not complete the request."
        raise ApiError(message)


def request(path, method="GET", **kwargs):
    response = client().request(method, path, **kwargs)
    check(response)
    return response.json()


def upload(file):
    with st.spinner("Indexing your notes…"):
        return request("/documents", "POST", files={"file": (file.name, file.getvalue())})


def answer(payload, receipt):
    with client().stream("POST", "/chat", json=payload) as response:
        check(response)
        for line in response.iter_lines():
            if not line:
                continue
            item = json.loads(line)
            if "error" in item:
                raise ApiError(item["error"])
            if "text" in item:
                yield item["text"]
            else:
                receipt.update(item)
    if not receipt.get("session_id"):
        raise ApiError("Connection interrupted. Reopen the chat to check the last reply.")
