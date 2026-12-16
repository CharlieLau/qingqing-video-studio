import unittest, tempfile, json
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import desk, produce, studio

class Pipeline(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.plan=produce.load()
        self.shot=self.plan.shots[0]
        self.job=produce.episode(self.shot.id)
        for obj,name,path in [(produce,'ROOT',self.root),(produce,'OUT',self.root/'out'),(desk,'DATA',self.root)]:
            px=patch.object(obj,name,path)
            px.start()
            self.addCleanup(px.stop)
        (self.root/'private').mkdir()
        (self.root/'out').mkdir()
        self.video=self.root/'private'/self.job['speaker']

    def test_denied(self):
        with patch('subprocess.run') as call:
            with self.assertRaises(FileNotFoundError):
                produce.speaker(self.shot,self.job)
            call.assert_not_called()

    def test_receipt(self):
        self.video.write_bytes(b'corrupt')
        self.video.with_suffix('.shot.json').write_text(json.dumps(dict(line=self.shot.line,sha256='old')))
        with self.assertRaisesRegex(ValueError,'镜头已变更'):
            produce.speaker(self.shot,self.job)

    def test_reuse(self):
        self.video.write_bytes(b'a')
        (self.root/'index.jsx').write_bytes(b'template')
        def render(job,key):
            (produce.OUT/(key+'.mp4')).write_bytes(b'full')
        with patch.object(produce,'episode',return_value=self.job), patch.object(studio,'render',side_effect=render) as call:
            a=produce.render_shot(self.shot)
            self.assertEqual(produce.render_shot(self.shot),a)
            self.assertEqual(call.call_count,1)
            a.write_bytes(b'broken')
            produce.render_shot(self.shot)
            self.assertEqual(call.call_count,2)
            self.video.write_bytes(b'b')
            self.assertNotEqual(produce.render_shot(self.shot),a)
            self.assertEqual(call.call_count,3)

    def test_series(self):
        import shutil
        shutil.copytree(studio.ROOT/'episodes',self.root/'episodes')
        desk.setup()
        with patch.object(desk,'selected_plan',return_value=self.plan),patch.object(desk.pool,'submit') as submit:
            first=desk.series()
            self.assertEqual(desk.series(),dict(id=first['id'],new=False))
            with self.assertRaises(HTTPException) as err:desk.series(True)
            self.assertEqual(err.exception.status_code,409)
            self.assertEqual(submit.call_count,1)
            (self.root/'index.jsx').write_text('v2')
            desk.execute(first['id'])
            job=desk.jobs()[0]
            self.assertEqual(job['state'],'失败')
            self.assertIn('制作单已变更',job['error'])
