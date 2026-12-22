import subprocess

from services import mock_exam_media as media
from tests.test_mock_exam_replacement import ReplacementTest


class Audio4(ReplacementTest):
    def test_variable(self):
        samples = ["aevalsrc=0:d=12:s=44100", "anoisesrc=d=24:c=pink:r=44100:seed=123"]
        for xing, order in [(1, 0), (0, 0), (0, 1)]:
            name = f"vbr{xing}{order}.mp3"
            f = self.recording.with_name(name)
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    samples[order],
                    "-f",
                    "lavfi",
                    "-i",
                    samples[1 - order],
                    "-filter_complex",
                    "[0:a][1:a]concat=n=2:v=0:a=1",
                    "-codec:a",
                    "libmp3lame",
                    "-q:a",
                    "3",
                    "-write_xing",
                    str(xing),
                    str(f),
                ],
                check=True,
            )
            self.read(f)

    def read(self, p):
        stat = p.stat()
        args = p, stat.st_size, stat.st_mtime_ns
        d = media.duration(*args)
        real = (
            len(
                subprocess.check_output(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-loglevel",
                        "error",
                        "-i",
                        str(p),
                        "-ar",
                        "44100",
                        "-ac",
                        "1",
                        "-f",
                        "s16le",
                        "-",
                    ]
                )
            )
            / 88200.0
        )
        try:
            media.playable(*args)
            ok = True
        except ValueError:
            ok = False
        print("AUDIO", p.name, round(d, 3), round(real, 3), ok)

    def test_partial(self):
        name = "plain.mp3"
        f = self.recording.with_name(name)
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=12",
                "-ar",
                "44100",
                "-b:a",
                "128k",
                "-write_xing",
                "0",
                str(f),
            ],
            check=True,
        )
        self.read(f)
        val = f.read_bytes()
        f.write_bytes(val[: len(val) // 2])
        self.read(f)
        self.add_paper("listening", audio=name)
        reply = self.teacher.post(self.base + "/replace", json=self.order())
        print("TRUNCATED HEADERLESS", reply.status_code, self.old()["status"])
