import base64,json,re,sqlite3
from tests import test_check_mock_exam_release as f
class Probe(f.ReleaseCheckTest):
    def _img(self,s):
        self.hours_ago(3)
        # Put same file and field into both synthetic environments.
        path=self.server/'static/writing_tests/images/chart.png'
        path.parent.mkdir(parents=True)
        path.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='))
        self.s.app.static_folder=str(self.server/'static')
        self.paper("writing",lambda t:t.update(image=s))
        self.s.paper("writing").write_bytes((self.server/'static/writing_tests/synthetic-writing.json').read_bytes())
        self.look(0)
        self.begin("writing")
        html=self.page("writing")
        url=re.search('writing-task__img" src="([^"]+)',html)[1]
        with self.s.app.app_context():self.assertIsNotNone(self.row().writing_started_at)
        st=self.s.client.get(url).status_code
        print('RENDER',s,url,st)
        self.assertEqual(st,200 if s.startswith('images/') else 404)
    def test_s5_abs(self):self._img('/static/writing_tests/images/chart.png')
    def test_s5_rel(self):self._img('images/chart.png')
    def test_s5_audio(self):
        self.hours_ago(3)
        for a in ('/static/listening/absent.aac','/static/listening/absent.MP3','/static/listening/absent.m4a','missing.flac','/assets/absent.mp3'):
            self.paper("listening",lambda part:part.update(audio=a))
            status=1 if a.endswith(('MP3','m4a')) else 0
            self.look(status)
            print('CASE',a,'status',status)
    def test_s5_nohistory(self):
        self.begin("writing")
        self.post("submit-writing", essay_task1="one two", essay_task2="three four")
        self.sql("DROP TABLE mock_exam_binding","DROP TABLE mock_exam_paper_copy")
        print("HISTORY", [s for s in self.look(1).splitlines() if "✗" in s])
    def test_s5_wal(self):
        self.hours_ago(3)
        self.sql('PRAGMA journal_mode=wal')
        prev=set(self.database.parent.glob('synthetic.db*'))
        git=[i.strip() for i in self.look(0).splitlines() if '代码' in i]
        print('WAL',git,sorted(p.name for p in set(self.database.parent.glob('synthetic.db*'))-prev))
