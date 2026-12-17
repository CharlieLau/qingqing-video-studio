import unittest
from unittest.mock import patch
import hearing as h

class HearingTests(unittest.TestCase):
    def judge(self,answers,line='手还在动'):
        calls=[]
        def ask(clips):
            calls.append(clips)
            return dict(body=dict(a=line,b=line,why='换气是否连贯',answer=answers[len(calls)-1]),turn='test')
        with patch.object(h,'native',ask),patch.object(h.secrets,'randbelow',return_value=1):
            x=h.judge([b'orig',b'edit'],'手还在动')
        self.assertEqual(calls,[[b'edit',b'orig'],[b'orig',b'edit'],[b'edit',b'edit']])
        return x['winner']
    def test_order(self):
        self.assertEqual(self.judge(['A','B','相同']),1)
        self.assertEqual(self.judge(['B','A','相同']),0)
    def test_bias(self):
        self.assertIsNone(self.judge(['A','A','相同']))
    def test_control(self):
        self.assertIsNone(self.judge(['A','B','A']))
    def test_abstain(self):
        self.assertIsNone(self.judge(['不确定','不确定','相同']))
    def test_unheard(self):
        self.assertIsNone(self.judge(['A','B','相同'],'未收到音频'))
    def test_consent(self):
        with self.assertRaises(ValueError):h.listen({})
    def test_cross_version(self):
        import final_review
        with patch.object(final_review,'bound',return_value=(None,dict(video_sha256='b',frames=24))),patch.object(h.actor,'read',return_value=dict(version='v',hashes=['a'])):
            with self.assertRaisesRegex(ValueError,'听音记录'):final_review.attach(dict(version='v',at=0,decision='待核实',comment='气口',listening='a'*32))
    def test_single(self):
        with patch.object(h,'native',return_value=dict(body=dict(heard='你好',why='清楚'),turn='test')):
            x=h.judge([b'wav'],'你好')
            self.assertTrue(x['matched'])
            self.assertIsNone(x['winner'])
    def test_original_selection_is_usable_but_not_visually_approved(self):
        import casting
        pin=dict(job='a'*32,report='b'*32,listening='c'*32,key='d'*64,frames=158)
        job=dict(refs=[],project=dict(sample=0,shots=[{}]))
        orig=dict(original=pin['key'],key='e'*64,plan={},visual=dict(items=[dict(state='通过')]))
        with patch.object(casting,'read',side_effect=[job,orig]),patch.object(h,'pick',return_value=pin),patch.object(h,'trial',return_value=orig),patch.object(casting.rr,'file',return_value='original.mp4'),patch.object(casting,'probe',return_value=158):
            path,r=casting.resolve(pin,{},[],0)
            self.assertEqual(path,'original.mp4')
            self.assertFalse(casting.passed(r))
            self.assertEqual(r['frames'],158)
    def test_trim_and_extend_real_media(self):
        import take_review as tr, tempfile, shutil
        from pathlib import Path
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):self.skipTest('FFmpeg required')
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'source.mp4'
            h.rr.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gray:s=144x256:r=24:d=3','-f','lavfi','-i','anoisesrc=r=48000:d=3:a=0.008:seed=7','-c:v','libx264','-c:a','aac',str(src)])
            for target,delta in [(1000,0),(650,-8),(1200,5)]:
                out=Path(td)/'new.mp4'
                self.assertEqual(tr.retime(src,dict(start=1,end=2,target=target),out),delta)
                if not delta:continue
                self.assertEqual(h.rr.probe(out),72+delta)
                raw=h.wav(out)
                self.assertLess(abs(len(raw)/32000-(72+delta)/24),.06)
                self.assertNotIn(bytes(3200),raw[32000:60000])
