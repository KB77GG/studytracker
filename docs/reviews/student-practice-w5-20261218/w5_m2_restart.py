"""Installed Chrome cold starts using only the existing Mac M2 synthetic fixture."""

import subprocess
from pathlib import Path

import w5_m2_mac as base

prepare_archive = base.prepare

# Independent transport interruption on the loopback test server. A new PWA
# window may start its initial request before the browser interception attaches.
TRANSPORT = """
        transport = {"down": False, "dropped": 0}

        class SwitchableQuiet(fixture["Quiet"]):
            def handle_one_request(self):
                if transport["down"]:
                    self.close_connection = True
                    transport["dropped"] += 1
                    try:
                        self.connection.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return
                return super().handle_one_request()
"""


def prepare(root, direct):
    if direct:
        raise ValueError("Run w5_m2_mac.py --direct for direct launch")
    prepare_archive(root, False)
    # Stand-in audio is new, short and synthetic. It is placed only in a disposable
    # archive. The actual Flask route and HTML5 audio element serve and play it.
    audio = root / "static/listening_jijing/audio/jijing_10_test_22_part_1_1663.mp3"
    audio.parent.mkdir(parents=True, exist_ok=True)
    assert not audio.exists() and audio.resolve().is_relative_to(root.resolve())
    subprocess.run(
        [
            "ffmpeg",
            "-n",
            "-loglevel",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:duration=12",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "64k",
            str(audio),
        ],
        check=True,
        timeout=12,
    )
    driver = root / base.J / "m2.cjs"
    js = driver.read_text()
    assert js.count("await m2(home);") == 1
    driver.write_text(
        js.replace("await m2(home);", "await coldInstalled(home);")
        + "\n"
        + Path(__file__).with_suffix(".cjs").read_text()
    )
    runner = root / base.J / "m2.py"
    src = runner.read_text()
    marker = "        server = stack.enter_context("
    assert src.count(marker) == 1
    src = src.replace(marker, TRANSPORT + "\n" + marker)
    src = src.replace('request_handler=fixture["Quiet"]', "request_handler=SwitchableQuiet")
    src = src.replace(
        '            if cmd == "state":',
        """            if cmd == "transport":
                transport["down"] = bool(message["down"])
                response = {"dropped": transport["dropped"]}
            elif cmd == "state":""",
    )
    assert "request_handler=SwitchableQuiet" in src and 'if cmd == "transport"' in src
    runner.write_text(src)


if __name__ == "__main__":
    base.prepare = prepare
    base.main()
