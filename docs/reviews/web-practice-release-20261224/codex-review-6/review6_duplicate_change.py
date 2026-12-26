"""A teacher's comparison predates two student edits to the sitting to be voided."""

from tests import test_mock_exam_duplicates as cases


class ChangeAndReturn(cases.ArrivalTest):
    def check_change(self, busy):
        url = self.s.api_url + "/draft/listening"
        for sequence, answers in enumerate((cases.NEW, cases.SAME), 1):
            body = dict(answers=answers, browser="synthetic", save=sequence)
            if busy:
                self.while_busy(lambda body=body: self.page_of_the_student.put(url, json=body))
            else:
                self.assertEqual(self.page_of_the_student.put(url, json=body).status_code, 200)
        response = self.void()
        self.assertEqual((response.status_code, self.stored()[0]), (409, "in_progress"))
        self.assertEqual(response.json["code"], "changed")

    def test_two_writes(self):
        self.check_change(False)

    def test_two_arrivals_waiting_to_be_written(self):
        self.check_change(True)
