import json,sys,base64
from datetime import datetime
from tests.exam_integrity_e2e_support import IntegritySandbox
import unittest
from models import db,MockExamSession

class WebPaperTest(unittest.TestCase):
    def setUp(self):
        self.s=IntegritySandbox(library=True)
        self.addCleanup(self.s.close)
        self.s.login()

    def row(self):return db.session.get(MockExamSession,self.s.session_id)
    def begin(self,section):
        with self.s.app.app_context():
            session=self.row()
            session.listening_submitted_at=datetime.utcnow()
            session.current_section='reading'
            db.session.commit()
        assert self.s.client.get(self.s.process_url+'/reading').status_code==200
    def clock(self,section):
        with self.s.app.app_context():return [0,self.row().reading_deadline_at]

def reply(**data):
    print('BRIDGE '+json.dumps(data,ensure_ascii=True),flush=True)
class Bridge(WebPaperTest):
    def test_chromium(self):
        path=self.s.paper('reading')
        data=json.loads(path.read_text())
        data['passages'][0]['groups'].append({
            'group_id':'g2','type':3,'desc':'Write two words.',
            'questions':[{'id':'2','number':2,'title':'This means ______.','answer':'learning matters'}]
        })
        path.write_text(json.dumps(data))
        self.begin('reading')
        self.s.expire('reading',8)
        deadline=self.clock('reading')[1]
        reply(path=self.s.process_url+'/reading')
        for line in sys.stdin:
            r=json.loads(line)
            if r.get('stop'): break
            if r.get('result'):
                with self.s.app.app_context():
                    row=self.row()
                    reply(score=[row.reading_correct,row.reading_total],answers=json.loads(row.reading_answers_json or '{}'),submitted=bool(row.reading_submitted_at),auto=row.reading_auto_submitted)
                continue
            when=(deadline-datetime.utcnow()).total_seconds()
            resp=self.s.client.open(r['url'],method=r['method'],data=r.get('body'),content_type=r.get('type'))
            reply(body=base64.b64encode(resp.get_data()).decode(),status=resp.status_code,type=resp.content_type,remaining=round(when,3),location=resp.headers.get('Location'))
