"""Build and bind the exact HTTP entity. Never persist outbound values."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
from typing import Annotated, Literal
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field

from ..privacy.analyzer import inspect
from ..privacy.policy import policy
from .destinations import Blocked

Name = Annotated[str, Field(pattern="^[a-z][a-z0-9_]{0,31}$")]
Value = Annotated[str, Field(min_length=1, max_length=1000)]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["none", "form", "json", "text"] = "none"
    fields: dict[Name, Value] = Field(default_factory=dict, max_length=10)
    filename: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,50}\.txt$")
    content: str | None = Field(default=None, min_length=1, max_length=12000)


@dataclass(frozen=True)
class Prepared:
    method: str
    mime: str
    body: bytes
    descriptor: dict


def screen(value, prefs):
    if not value.strip() or any(ord(c) < 32 and c not in "\r\n\t" for c in value):
        raise Blocked("unsupported_text")
    report = inspect(value, **prefs.model_dump())
    if report["signals"]:
        raise Blocked("instruction")
    if report["findings"]:
        raise Blocked("sensitive_data")


def prepare(db, owner, action, payload, key):
    version, prefs = policy(db, owner)
    fields = dict(sorted(payload.fields.items()))
    fmt = payload.format
    if action == "visit" and fmt == "none" and not (fields or payload.filename or payload.content):
        method, mime, body = "GET", "", b""
    elif action == "submit" and fmt in {"form", "json"} and fields and not (
            payload.filename or payload.content):
        for name, value in fields.items():
            if re.search("password|passwd|secret|token|api_?key|authorization|cookie|credential|pwd", name):
                raise Blocked("credential_field")
            screen(name, prefs)
            screen(value, prefs)
        screen("\n".join(fields.values()), prefs)
        method = "POST"
        if fmt == "form":
            mime, body = "application/x-www-form-urlencoded", urlencode(fields).encode()
        else:
            mime = "application/json"
            body = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
    elif action == "upload" and fmt == "text" and payload.filename and payload.content and not fields:
        screen(payload.filename, prefs)
        screen(payload.content, prefs)
        data = payload.content.encode()
        boundary = "cg" + hmac.digest(key.encode(), b"boundary:"+data, "sha256").hex()[:32]
        method = "POST"
        mime = "multipart/form-data; boundary=" + boundary
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="{payload.filename}"\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n'
                ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    else:
        raise Blocked("invalid_payload")
    if len(body) > 48000:
        raise Blocked("size_limit")
    signature = hmac.new(key.encode(), b"web-v1\0"+mime.encode()+b"\0"+body, hashlib.sha256)
    return Prepared(method, mime, body, dict(method=method, format=fmt, fields=list(fields),
        filename=payload.filename, bytes=len(body), fingerprint=signature.hexdigest(),
        privacy_version=version))

