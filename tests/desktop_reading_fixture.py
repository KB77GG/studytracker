"""Invented text and two short-answer questions per unit. No production materials."""

TEST = "ielts10_test1_reading"


def paper():
    def passage(n):
        first = f"At station {n}, a small team measured rainfall in April."
        second = "They collected the rain in copper bowls."
        third = "The bowls were emptied at sunrise."
        return {
            "id": f"unit{n}",
            "passage": n,
            "title": f"Weather station {n}",
            "content": {
                "title": f"Weather station {n}",
                "paragraphs": [
                    {"label": "A", "text": first + " " + second + " " + third},
                ],
            },
            "groups": [
                {
                    "title": "Complete each sentence with ONE WORD.",
                    "type": 1,
                    "questions": [
                        {
                            "number": 2 * n - 1,
                            "id": f"q{2 * n - 1}",
                            "title": "Measurements began in which month?",
                            "answer": "April",
                            "analysis": "The opening sentence names the month.",
                        },
                        {
                            "number": 2 * n,
                            "id": f"q{2 * n}",
                            "title": "What metal were the bowls made of?",
                            "answer": "copper",
                            "analysis": "Copper describes the material of the bowls.",
                            "central_sentences": [
                                {"sentence": second, "translation": "他们用铜碗收集雨水。"},
                                {"sentence": third, "translation": "日出时，碗里的水被倒掉。"},
                            ],
                        },
                    ],
                }
            ],
        }

    return dict(
        id=TEST,
        source="idictation_reading",
        book=10,
        test=1,
        title="A rainfall experiment",
        passages=[passage(i) for i in (1, 2, 3)],
    )
