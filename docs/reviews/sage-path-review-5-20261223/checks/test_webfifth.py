import json, shutil, os
from pathlib import Path
from tests import test_mock_exam_arrivals as a, test_check_mock_exam_release as f
class Probe(a.ArrivalTest):
    def test_custom_late(self):
        for manual in (True,False):
            self.begun('reading')
            self.busy('reading','draft',a.IN_TIME)
            draft=self.s.app.test_client().get(f"{self.s.api_url}/draft/reading").get_json()['answers']
            if not manual:self.end()
            response=self.send('reading','submit',draft)
            print('DRAFT','manual' if manual else 'auto',draft,self.score('reading'))
            self.assertEqual(self.score('reading'),(0 if manual else 1,1))
    def test_custom_writing(self):
        self.begin('writing')
        self.s.expire('writing',-60)
        for action,essay in [('save-writing-draft','later'),('submit-writing','latest')]:
            res=self.s.client.post(self.s.api_url+'/'+action,json={'essay_task1':essay,'essay_task2':'two'})
            with self.s.app.app_context():
                row=self.row()
                print('ESSAY',action,res.status_code,row.writing_essay_task1,row.writing_auto_submitted)
class Change(f.ReleaseCheckTest):
    def test_custom_pre(self):
        self.hours_ago(3)
        ref='reading_jijing_92_test_58'
        self.sql(f"UPDATE mock_exam SET reading_test_id='{ref}'")
        to=self.server/'static/reading_jijing'/f'{ref}.json'
        to.parent.mkdir()
        for name,status in [('base',1),('new',0)]:
            shutil.copy(Path(__file__).parent/f'{name}.json',to)
            print('92-58',name,[line.strip() for line in self.look(status).splitlines() if '✗' in line or '可以开考' in line])
