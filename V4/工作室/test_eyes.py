"""Offline coverage of visible evidence, source time and shot ownership."""
import unittest
from unittest.mock import patch
import json
import eyes,story

class VisualEdit(unittest.TestCase):
    def setUp(self):
        self.p=story.read(story.rr.BASE/'案例/看见素材/分镜.json')
    def test_clean_export_inputs(self):
        rows,voices,_=story.validate(self.p)
        self.assertEqual(rows[-1][1],612)
        self.assertEqual(len(voices),3)
        self.assertEqual(len(story.captions_for(self.p,rows)),15)
    def test_no_filename_in_vision_request(self):
        a=self.p['assets'][3].copy()
        a['name']='secret-name';a['note']='private-notes'
        with patch.object(eyes,'ask',return_value=dict(summary='相机',frames=[dict(at=7,x=51,y=46,seen='相机')],limit='未测画质')) as model,patch.object(eyes,'save'):
            r=eyes.inspect(a,True)
        self.assertEqual(model.call_args.args[1],dict(seconds=[0]))
        self.assertEqual(r['frames'][0]['at'],0)
        self.assertTrue(model.call_args.args[2][0].startswith(b'\xff\xd8'))
    def test_no_visual_fallback(self):
        with patch.object(eyes,'ask',return_value={'frames':[]}):
            with self.assertRaisesRegex(ValueError,'帧'):
                eyes.inspect(self.p['assets'][3],True)
    def test_changed_reference(self):
        self.p['assets'][0]['key']='0'*64
        with self.assertRaisesRegex(ValueError,'分析'):
            eyes.direct(dict(role='copy',board=self.p))
    def test_cast_cannot_rewrite_or_use_last_frame(self):
        self.p['shots']=self.p['shots'][:1]
        with patch.object(eyes,'ask',return_value=dict(shots=[dict(text='假台词',asset=8,start=2.48,sound=True,why='测试')])):
            a=eyes.direct(dict(role='cast',board=self.p))['shots'][0]
        self.assertNotIn('text',a);self.assertLessEqual(a['start'],2);self.assertFalse(a['sound'])
    def test_gap_uses_audible_clip(self):
        shot=self.p['shots'][7]
        shot.update(voice=3,voiceStart=0,sound=False)
        story.validate(self.p)
        shot.update(voice=5,voiceStart=0,seconds=.5)
        with self.assertRaisesRegex(ValueError,'字间隔'):
            story.validate(self.p)
    def test_sampling(self):
        f=story.read(story.rr.BASE/'案例/改哪了/分镜.json')['assets'][1]
        t,pics=eyes.sample(story.rr.file(f['key']),True)
        self.assertEqual(len(t),len(pics));self.assertLessEqual(len(t),6)
        self.assertTrue(any(1<=x<3 for x in t) and any(x>=3 for x in t))


class AudioWithoutASR(unittest.TestCase):
    def test_keep_speech(self):
        p=story.read(story.rr.BASE/'案例/看见素材/分镜.json')
        p['shots']=p['shots'][:1]
        p['assets'][0]['report'].update(words=[],audio='有音轨，未转写')
        with patch.object(eyes,'ask',return_value=dict(shots=[dict(asset=1,start=0,sound=True,why='人物')])):
            self.assertTrue(eyes.direct(dict(role='cast',board=p))['shots'][0]['sound'])
