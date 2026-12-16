import unittest,tempfile,shutil,json
from pathlib import Path
from unittest.mock import patch
import render as r
from perform import direct,LINE,TAKES
from 协作 import pipeline
from join import join

class Studio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.w=Path(tmp.name)
        context=patch.object(r,'OUT',self.w/'out')
        context.start();self.addCleanup(context.stop)
        self.p=dict(key='C',sourceHash=r.sha(r.file('C')),style='mint',music='none',**json.loads((r.MEDIA/'takes.json').read_text(encoding='utf8'))['C'])
    def test_missing_title(self):
        with self.assertRaisesRegex(ValueError,'填写.*标题'):r.render(dict(self.p,title=''))
    def test_screen_reference(self):
        media=self.w/'media'
        media.mkdir()
        for key in ['A','C']:shutil.copy(r.file(key),media/(key+'.mp4'))
        with patch.object(r,'MEDIA',media):
            plain=r.render(self.p)
            covered=r.render(dict(self.p,over=[1,4],screen='A'))
            self.assertNotIn('screen',plain['hashes'])
            self.assertEqual(covered['hashes']['screen'],r.sha(r.file('A')))
            shutil.copy(r.file('C'),r.file('A'))
            r.reopen(plain['version'])
            with self.assertRaisesRegex(ValueError,'替换'):r.reopen(covered['version'])
    def test_trial_rejects_defaults(self):
        import 试做
        d=试做.prepare(self.w)
        start=(d/'起始编号.txt').read_text()
        with patch.object(r,'MEDIA',d/'media'),patch.object(r,'OUT',d/'作品'):
            with self.assertRaisesRegex(ValueError,'新导出'):试做.verify(d,start)
            other=r.render(self.p)['version']
            with self.assertRaisesRegex(ValueError,'错版设置'):试做.verify(d,other)
            p=r.reopen(start)
            good=r.render(dict(p,subs=p['subs'].replace('两年','两天')))['version']
            试做.verify(d,good)
            shutil.copyfile(r.OUT/start/'字幕.srt',r.OUT/good/'字幕.srt')
            with self.assertRaisesRegex(ValueError,'不符'):试做.verify(d,good)
    def test_keep(self):
        with self.assertRaisesRegex(ValueError,'保护'):r.plan(dict(self.p,cut=[4.625,5],keep=[4.5,5.125]),158)
    def test_cut(self):
        rows,_,_,n=r.plan(dict(self.p,cut=[4.625,5]),158)
        self.assertEqual((n,rows[-1][0]),(149,114))
    def test_bad_cut(self):
        for cut in ([0,2],[1,8],[5,5],[-1,0],[1,1.001]):
            with self.assertRaises(ValueError):r.plan(dict(self.p,cut=cut),158)
    def test_overlap(self):
        with self.assertRaises(ValueError):r.plan(dict(self.p,subs='0 2 字\n1 3 词'),158)
    def test_exclusive(self):
        with self.assertRaises(ValueError):r.plan(dict(self.p,cut=[4.625,5],over=[1,3]),158)
    def test_anchor(self):
        self.assertEqual(direct(LINE,*TAKES['take3'])['pauseMs'],700)
        for s in ['我','不存在','']:
            with self.assertRaises(ValueError):direct(LINE,'练习','one','two',s,480)
    def test_agents(self):
        self.assertEqual(len(pipeline()['记录']),4)
        self.assertIn('补拍',pipeline()['记录']['素材']['输出']['建议'])
        self.assertIn('禁止',pipeline(True)['处置'])
        self.assertNotIn('S2',pipeline(True)['记录']['编剧']['输入']['证据'])
    def test_live_contract_without_network(self):
        calls=[]
        def mock(system,data,check):
            calls.append(data)
            with self.assertRaises(ValueError):check({'建议':'错例','依据':['S999']})
            return check({'建议':'需复核','依据':list(data['证据'])})
        pipeline(chat=mock);self.assertEqual(len(calls),4)
    def test_join(self):
        dst=self.w/'pair.mp4';join(dst,[r.file('A'),r.file('C')])
        self.assertEqual(r.probe(dst),316)
    def test_render_and_reopen(self):
        for opts in [{},{'cut':[4.625,5]},{'music':'duck'},{'music':'flat'},{'over':[1,3],'screen':'B'}]:
            p=dict(self.p,**opts)
            rec=r.render(p);v=rec['version']
            self.assertEqual(r.reopen(v),p)
            mp4=r.OUT/v/'成片.mp4'
            self.assertEqual(rec['video_sha256'],r.sha(mp4))
            data=json.loads(r.run(['ffprobe','-v','error','-show_streams','-of','json',str(mp4)]))['streams']
            self.assertEqual(int(data[0]['nb_frames']),149 if 'cut' in opts else 158)
            self.assertEqual(data[0]['avg_frame_rate'],'24/1')
            self.assertLess(abs(float(data[0]['duration'])-float(data[1]['duration'])),.025)
        self.assertEqual(len(list(r.OUT.iterdir())),5)
        with patch.object(r,'MEDIA',self.w):
            (self.w/'C.mp4').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'替换'):r.reopen(v)
if __name__=='__main__':unittest.main()
