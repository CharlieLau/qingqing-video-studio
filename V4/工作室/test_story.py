"""Offline checks for the two projects used in lessons 8 and 15."""
import unittest
from unittest.mock import patch, Mock
import json
from copy import deepcopy
import story

class StoryTests(unittest.TestCase):
    def setUp(self):
        self.p=story.read(story.rr.BASE/'案例'/'改哪了'/'分镜.json')
    def test_frames(self):
        rows,voices,_=story.validate(self.p)
        self.assertEqual([r[1] for r in rows],[48,108,216,288,336])
        self.assertFalse(voices)
    def test_missing_result(self):
        self.p['shots'][3]['asset']=0
        with self.assertRaisesRegex(ValueError,'第4镜缺画面'):
            story.validate(self.p)
    def test_clip_tail(self):
        self.p['shots'][2]['start']=1/24
        with self.assertRaisesRegex(ValueError,'第3镜视频余量不足'):
            story.validate(self.p)
    def test_silent_source(self):
        self.p['shots'][2]['sound']=True
        with self.assertRaisesRegex(ValueError,'没有音轨'):
            story.validate(self.p)
    def test_separate_voice(self):
        self.p['assets'].append(dict(type='video',key='A'))
        a=self.p['shots'][1]
        a.update(voice=5,voiceStart=0,seconds=1)
        b=dict(a,asset=4,voiceStart=1)
        self.p['shots']=[a,b]
        _,voices,_=story.validate(self.p)
        self.assertEqual([v[1:] for v in voices],[(0,48,0)])
        b['voiceStart']=12
        with self.assertRaisesRegex(ValueError,'口播余量不足'):
            story.validate(self.p)
    def test_camera_cannot_overwrite_text(self):
        before=deepcopy(self.p)
        rows=[dict(s,why='看全局',text='覆盖') for s in self.p['shots']]
        fake=Mock(ok=True)
        fake.json.return_value={'choices':[{'message':{'content':json.dumps({'shots':rows})}}]}
        session=Mock()
        session.Session.return_value.post.return_value=fake
        with patch.dict('sys.modules',{'requests':session}):
            reply=story.proposal('camera',self.p)
        self.assertEqual(before,self.p)
        self.assertTrue(all(set(s)=={'motion','x','y','cut','scale','why'} for s in reply['shots']))

if __name__=='__main__':
    unittest.main()

class MissingAudio(unittest.TestCase):
    def test_no_sound_on_text_or_picture(self):
        p=story.read(story.rr.BASE/'案例/改哪了/分镜.json')
        for k in (0,1):
            p['shots'][0].update(asset=k,voice=0,sound=True,proof='')
            with self.assertRaisesRegex(ValueError,'保留原声需要视频'):story.validate(p)
