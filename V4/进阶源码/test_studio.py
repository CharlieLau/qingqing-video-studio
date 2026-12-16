import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import studio, topics

def read(path):
    return json.loads((studio.ROOT/path).read_text(encoding="utf-8-sig"))

class LessonTests(unittest.TestCase):
    def setUp(self):
        self.tech=read('episodes/mcp.json')
        self.demo=read('episodes/demo.json')
        self.samples=read('sample.json')
        self.sources=read('sources.json')

    def test_identity(self):
        import providers
        mock=providers.MockProvider()
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'test'
            file.write_bytes(b'one')
            def key(line):return providers.job_id(mock,dict(name='demo',line=line,image=str(file)))
            first=key('a')
            self.assertEqual(key('a'),first)
            self.assertNotEqual(key('b'),first)
            file.write_bytes(b'two')
            self.assertNotEqual(key('a'),first)
        with self.assertRaisesRegex(ValueError,'speaker'):
            studio.speak('other',self.tech,'mock')

    def test_pick(self):
        self.assertEqual(topics.selected(self.samples,self.sources,'C')['id'],'C')
        with self.assertRaises(ValueError):topics.selected(self.samples,self.sources,'B')

    def test_ok(self):
        for name in ('harness','mcp','demo'):
            studio.validate(read('episodes/'+name+'.json'))
        topics.checked(self.samples,self.sources)

    def test_missing_code(self):
        with self.assertRaisesRegex(ValueError,'code'): studio.validate(dict(self.tech,code=''))
        studio.validate(dict(self.tech,code='',figure='architecture.png'))

    def test_wrong_template(self):
        with self.assertRaisesRegex(ValueError,'screen'): studio.validate(dict(self.tech,template='product'))

    def test_no_path_escape(self):
        with self.assertRaises(ValueError): studio.validate(dict(self.tech,speaker='../raw.mp4'))

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'重复'):
            topics.checked(self.samples[:1]*2,self.sources)

    def test_repost(self):
        with self.assertRaisesRegex(ValueError,'非原文'):
            topics.checked([dict(self.samples[0],id='B')],self.sources)

    def test_wrong_quote(self):
        with self.assertRaisesRegex(ValueError,'引文'):
            topics.checked([dict(self.samples[0],quote='自动拦截')],self.sources)

    def test_wrong_title_is_for_human(self):
        topics.checked([dict(self.samples[2],title='消息被拦截')],self.sources)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as d, patch.object(studio,'ROOT',Path(d)):
            with self.assertRaises(FileNotFoundError): studio.render(self.demo,'check')

    def test_stale_line(self):
        with tempfile.TemporaryDirectory() as d, patch.object(studio,'ROOT',Path(d)):
            f=Path(d)/'private'
            f.mkdir()
            (f/'mcp.mp4').touch()
            (f/'mcp.shot.json').write_text('{"line":"older"}')
            with self.assertRaisesRegex(ValueError,'台词'): studio.render(self.tech,'check')

    def test_short_screen(self):
        with tempfile.TemporaryDirectory() as d, patch.object(studio,'ROOT',Path(d)), patch.object(studio,'duration',side_effect=[7,5]):
            f=Path(d)/'private'
            f.mkdir()
            for key in ['screen','speaker']:(f/self.demo[key]).touch()
            with self.assertRaisesRegex(ValueError,'短于'): studio.render(self.demo,'check')

    def test_invalid_focus_fails_fast(self):
        with tempfile.TemporaryDirectory() as d, patch.object(studio,'duration',return_value=7):
            f=Path(d)
            (f/self.demo['screen']).touch()
            bad=dict(self.demo,focus={'from':66,'to':48,'scale':1.45,'rate':0.65})
            with self.assertRaisesRegex(ValueError,'focus'): studio.check_screen(bad,f,120)
            fast=dict(self.demo,focus={'from':0,'to':10,'scale':1,'rate':2.0})
            with self.assertRaisesRegex(ValueError,'短于'): studio.check_screen(fast,f,120)

if __name__=='__main__': unittest.main()
