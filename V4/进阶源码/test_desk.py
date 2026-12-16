import datetime, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import desk

class Desk(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=desk.DATA
        self.addCleanup(setattr,desk,'DATA',old)
        desk.DATA=Path(tmp.name)
        desk.setup()
        self.c=TestClient(desk.app,headers={'X-Studio':'1'})
        self.row={'title':'a','url':'https://example.org/post?utm_source=x','event':'one'}
    def set_row(self):
        desk.ingest([self.row])
    def test_feed(self):
        self.assertEqual(desk.feed(),[dict(title='Harness',url='https://example.org/post?id=7&utm_source=rss')])
        with self.assertRaises(ValueError):desk.parse(b'<rss/>')
    def test_skip(self):
        self.set_row()
        from contextlib import closing
        with closing(desk.db()) as c:
            c.execute("UPDATE events SET status='放弃',draft='原因' WHERE id='one'")
        self.assertEqual(desk.ingest([dict(self.row,url='https://example.org/post')]),0)
        desk.ingest([dict(self.row,url='https://example.org/other')])
        item=desk.inbox()[0]
        self.assertEqual((len(item['links']),item['status'],item['draft']),(2,'放弃','原因'))
    def test_time(self):
        log=[]
        for h in (6,8,9):
            desk.due(datetime.datetime(2026,1,1,h),fetch=lambda:log.append(1))
        self.assertEqual(log,[1])
    def test_retry(self):
        now=datetime.datetime(2026,1,1,8)
        with self.assertRaises(ValueError):desk.due(now,fetch=lambda:int('err'))
        self.assertTrue(desk.due(now,fetch=lambda:None))
    def test_submit(self):
        self.set_row()
        spec=desk.presets()['mcp']
        job=dict(spec,episode='mcp')
        self.assertEqual(self.c.post('/make/one',json=job).status_code,409)
        self.c.post('/choose/one',json=dict(status='已选',draft=spec['line']))
        with patch.object(desk.pool,'submit') as submit:
            for _ in range(2): self.assertEqual(self.c.post('/make/one',json=job).status_code,200)
            self.assertEqual(submit.call_count,1)
    def test_requeue(self):
        self.set_row()
        from contextlib import closing
        spec=desk.presets()['mcp']
        desk.choose('one',desk.Decision(status='已选',draft=spec['line']))
        task=desk.Task(**dict(spec,episode='mcp'))
        with patch.object(desk.pool,'submit') as submit:
            prev=desk.make('one',task)
            with closing(desk.db()) as c:
                c.execute("UPDATE jobs SET state='失败' WHERE id=?",(prev['id'],))
            self.assertEqual(prev,desk.make('one',task))
            self.assertFalse(desk.make('one',task)['new'])
            self.assertEqual(submit.call_count,2)
    def test_same_name(self):
        self.set_row()
        spec = desk.presets()['mcp']
        desk.choose('one', desk.Decision(status='已选',draft=spec['line']))
        with patch.object(desk,'ROOT',desk.DATA), patch.object(desk.pool,'submit'):
            path = desk.DATA/'private'/spec['speaker']
            path.parent.mkdir()
            path.write_bytes(b'first')
            prev = desk.enqueue('one', spec)
            path.write_bytes(b'second')
            with patch.object(desk.studio,'render') as render:
                desk.execute(prev['id'])
                render.assert_not_called()
            self.assertIn('素材已变化',desk.jobs()[0]['error'])
            self.assertNotEqual(prev['id'], desk.enqueue('one',spec)['id'])

    def test_wrong_origin(self):
        self.set_row()
        self.assertEqual(self.c.post('/make/one',headers={'origin':'https://example.org'},json={}).status_code,403)

