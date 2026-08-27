from __future__ import annotations

import io
import zipfile


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def make_zip(files: dict[str, str] | None = None) -> io.BytesIO:
    """Create an in-memory ZIP file. files: {filename: content}"""
    if files is None:
        files = {"app.py": "print('hello')"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    buf.seek(0)
    return buf


def make_malicious_zip() -> io.BytesIO:
    """Create a ZIP with path traversal."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../etc/passwd", "evil")
    buf.seek(0)
    return buf
