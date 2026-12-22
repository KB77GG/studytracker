"""Original short exercise. Audio is a synthesized test tone, never a recording."""

import io
import math
import wave

TEST = "ielts18_test3"
AUDIO = "desktop-synthetic.wav"


def tone(hz=330):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 1, 8000, 0, "NONE", ""))
        second = bytes(128 + round(32 * math.sin(2 * math.pi * hz * i / 8000)) for i in range(8000))
        assert max(second) > 150 and min(second) < 100
        wav.writeframes(second * 18)
    return buf.getvalue()


def paper():
    sections = []
    for n in range(1, 5):
        sections.append(
            dict(
                section=n,
                title=f"Section {n}",
                question_name="Field trip",
                audio=f"other-{n}.wav",
                groups=[
                    dict(
                        type=1,
                        title="Other section",
                        questions=[
                            dict(
                                id=f"outside{n}",
                                number=n * 10,
                                title="Hidden topic",
                                answer="private",
                            )
                        ],
                    )
                ],
            )
        )
    sections[0]["groups"][0]["img_local"] = "other.png"
    sections[1].update(
        audio=AUDIO,
        transcript=[
            dict(en="Our group will meet on Monday morning.", cn="周一早上集合。"),
            dict(en="Board the free shuttle at the harbour.", cn="在港口乘坐免费接驳车。"),
            dict(en="The fare covers lunch and a guide.", cn="费用包括午餐和导游服务。"),
        ],
        groups=[
            dict(
                type=1,
                title="Write ONE WORD for each answer.",
                img_local="",
                img_url="https://synthetic-bucket.oss-cn-example.aliyuncs.com/",
                questions=[
                    dict(id="q11", number=11, title="Day of the trip", answer="Monday"),
                    dict(
                        id="q12",
                        number=12,
                        title="Where can you catch the free shuttle?",
                        answer="harbour",
                        analysis="Catch and board both mean to get on the shuttle. The location is the harbour.",
                    ),
                ],
            ),
            dict(
                type=2,
                title="Choose TWO services included in the fare.",
                collect_option=dict(
                    list=[
                        dict(title=k, content=t)
                        for k, t in zip("ABC", ["Lunch", "A map", "A guide"], strict=True)
                    ]
                ),
                questions=[
                    dict(id=f"q{i}", number=i, title="Included services", answer="A,C")
                    for i in (13, 14)
                ],
            ),
        ],
    )
    return dict(id=TEST, title="Field trip", source="idictation_xyy", sections=sections)
