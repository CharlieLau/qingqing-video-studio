import unittest
from pathlib import Path
from unittest.mock import patch
import final_review as fr, take_review, casting

class ReviewTests(unittest.TestCase):
    def test_mismatch_and_time(self):
        r=fr.lines([[0,24,'选好音乐']],[dict(text='选好',start=.1,end=.3),dict(text='声音',start=.4,end=.8)])
        self.assertEqual(r['diffs'][0],dict(at=.4,caption='音乐',heard='声音'))
        self.assertEqual(r['cues'][0]['state'],'文字待听')
    def test_extra_after(self):
        r=fr.lines([[0,24,'台词']],[dict(text='台词',start=0,end=.4),dict(text='再说',start=.6,end=.9)])
        self.assertEqual(r['diffs'][0]['at'],.6)
        self.assertEqual(r['diffs'][0]['caption'],'')
    def test_cue_position(self):
        r=fr.lines([[0,24,'等'],[24,72,'看']],[dict(start=.55,end=.8,text='等'),dict(start=1,end=1.4,text='看')])
        self.assertEqual([x['state'] for x in r['cues']],['检查入点','检查出点'])
    def test_missing_asr(self):
        with self.assertRaisesRegex(ValueError,'未识别'):fr.lines([[0,24,'甲']],[])
    def test_bad_clock(self):
        self.assertEqual(fr.clock(10.9,dict(frames=316)),261)
        for t in [True,-1,13.2,float('nan')]:
            with self.assertRaises(ValueError):fr.clock(t,dict(frames=316))
    def test_evidence(self):
        rec=dict(frames=316,video_sha256='h')
        with patch.object(fr,'bound',return_value=(None,rec)),patch.object(fr.actor,'read',return_value=dict(hash='h',version='v1',at=2)):
            for v,t in [('v2',2),('v1',1)]:
                with self.assertRaises(ValueError):fr.attach(dict(version=v,at=t,decision='返工',comment='没读完',observation='a'*32))
    def test_unverified_take(self):
        with patch('render.file',return_value=Path('demo')),patch('render.probe',return_value=48),patch('actor.shot_spec'),patch('agent_api.caption',return_value=([],'多说',['对白有差异'])),patch('take_review.save'),patch('take_review.visual',return_value=dict(items=[dict(state='通过')])):
            r=take_review.review_take('A',dict(line='原句'))
            self.assertEqual(r['heard'],'多说')
            self.assertFalse(casting.passed(r))
    def test_invalid_visual_frame(self):
        rec=dict(frames=316,video_sha256='h')
        with patch.object(fr,'bound',return_value=(None,rec)),patch('render.run',return_value=b'image'),patch('eyes.ask',return_value=dict(seen=['x']*5,frames=[500],state='有画面支持',reason='x')):
            with self.assertRaises(ValueError):fr.look(dict(version='v',at=10.9,goal='是否看得清'))
