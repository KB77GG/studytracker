"""Only an assigned section's verified local diagram can enter its private HTML."""

import base64
import hashlib
import os
import re
import stat
from dataclasses import dataclass

from services.desktop_exam_paper import _file
from services.desktop_listening_audio import _open
from services.desktop_listening_image_pins import APPROVED

LIMIT = 512 * 1024
ROOT = r"https?://[A-Za-z0-9.-]+\.aliyuncs\.com"


@dataclass(frozen=True)
class Figure:
    index: int
    mime: str
    data: bytes

    def embed(self, paper):
        (section,) = paper["sections"]
        encoded = base64.b64encode(self.data).decode("ascii")
        section["groups"][self.index]["img_local"] = f"data:image/{self.mime};base64,{encoded}"


def _read(local):
    with _open(_file(local)) as src:
        info = os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= LIMIT:
            raise ValueError("invalid diagram file")
        return src.read(LIMIT + 1)


def assigned(payload, number):
    """Check before offering, submitting or replaying a section. Never fetch a URL."""
    section = payload["sections"][number - 1]
    key = f"{payload['id']}_s{number}"
    pin = APPROVED.get(key)
    figure = None
    for index, group in enumerate(section["groups"]):
        local, url = group.get("img_local"), group.get("img_url")
        if group.get("image_url") or group.get("image_src"):
            raise ValueError("unsupported diagram")
        if not local:
            # The importer keeps an empty object-store root for text-only groups.
            if group.get("type") in (6, 7) or (url and not re.fullmatch(ROOT + "/?", url)):
                raise ValueError("missing local diagram")
            continue
        if (
            not pin
            or figure
            or section.get("id") != key
            or type(group.get("group_id")) is not int
            or group["group_id"] != pin[0]
            or type(group.get("type")) is not int
            or group.get("type") not in (1, 6, 7)
            or not re.fullmatch(
                rf"listening_tests/images/{key}_[A-Za-z0-9_-]+\.(?:png|jpe?g)", local
            )
            or (url and not re.fullmatch(ROOT + r"(?:/[^\s?#]*)?", url))
        ):
            raise ValueError("unapproved diagram")
        data = _read(local)
        mime = "png" if local.endswith(".png") else "jpeg"
        magic = b"\x89PNG\r\n\x1a\n" if mime == "png" else b"\xff\xd8\xff"
        if not data.startswith(magic) or hashlib.sha256(data).hexdigest() != pin[1]:
            raise ValueError("changed diagram")
        figure = Figure(index, mime, data)
    if pin and not figure:
        raise ValueError("missing diagram")
    return figure
