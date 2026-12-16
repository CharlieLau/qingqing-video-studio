import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import actor as a,render as r,agent_api as api,writer
class TestAgent(unittest.TestCase):
    def test_ground(self):
        p={'text':'0 1 开场\n9.125 10.0833 写好台词','clips':[['台词框',4]]}
        result=writer.anchor(dict(index=0,quote='写好台词',start=0,end=4),p)
        self.assertEqual(result['start'],9.125)
        self.assertEqual(writer.anchor(dict(index=-1),p)['index'],-1)
        with self.assertRaises(ValueError):
            writer.anchor(dict(index=0,quote='写好台词'),dict(p,clips=[['台词框',.5]]))
        for s in ['无关','开场']:
            with self.assertRaises(ValueError):writer.anchor(dict(index=0,quote=s),dict(p,text=p['text']+'\n12 13 开场'))
    def test_needs_approval(self):
        with self.assertRaises(ValueError):api.start({},'trial')
    def test_stale(self):
        with self.assertRaisesRegex(ValueError,'文案已变'):
            api.start(dict(text='改过正文',shots=[dict(line='旧稿')],confirmed=True,sample=0),'full')
    def test_captions(self):
        with patch.object(api,'words',return_value=[dict(start=1,end=2,text='休')]):
            rows,raw,warnings=api.caption(r.file('C'),'修')
            self.assertEqual(rows,[[24,48,'修']]);self.assertTrue(warnings)
        with patch.object(api,'words',side_effect=ValueError('离线')):
            rows,raw,issues=api.caption(r.file('C'),'一段新稿。下一句。')
            self.assertTrue(issues);self.assertEqual(len(rows),2)
    def test_layer_collision(self):
        with self.assertRaisesRegex(ValueError,'重叠'):
            r.render(dict(key='C',title='测试',subs='0 1 字',music='none',layers=[dict(key='A',range=[0,1.2]),dict(key='B',range=[1,3])]))
    def test_style(self):
        with tempfile.TemporaryDirectory() as root,patch.object(r,'OUT',Path(root)/'out'):
            p=dict(key='C',sourceHash=r.sha(r.file('C')),style='mint',music='none',title='检查',subs='1 2 声音')
            x=r.render(p);y=r.render(dict(p,caption='gold'))
            self.assertNotEqual(x['video_sha256'],y['video_sha256']);self.assertEqual(x['srt_sha256'],y['srt_sha256'])


class MissingWord(unittest.TestCase):
    def test_next_phrase_stays_anchored(self):
        words=[dict(text=c,start=i,end=i+.5) for i,c in enumerate('甲乙丙丁')]
        with patch.object(api,'words',return_value=words),patch.object(api,'probe',return_value=158):
            rows,raw,issues=api.caption(None,'甲漏字，乙丙丁')
        self.assertTrue(issues)
        self.assertEqual(rows[1][0],24)
        self.assertEqual(rows[1][2],'乙丙丁')
