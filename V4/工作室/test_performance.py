import unittest
from unittest.mock import patch
import performance as d,take_review as t
class Performance(unittest.TestCase):
 def test_transfer(self):
    line='我决定留下。'
    r=dict(beat='点头，目光始终朝向桌面',acting='Keep looking down and nod once.',voice='Soft.',checks=['目光朝下','点一次头'])
    with patch('eyes.ask',return_value=dict(shots=[r])) as ask:
        s=d.design(dict(text=line,shots=[dict(goal='全程低头')]))['shots'][0]
        self.assertEqual(ask.call_args.args[1]['shots'][0]['goal'],'全程低头')
        self.assertEqual(s['acting'],r['acting'])
        self.assertEqual(s['line'],line)
 def test_no_evidence(self):
    with patch('eyes.ask',return_value=dict(shots=[])),self.assertRaises(Exception):
        d.design(dict(text='留。'))
 def test_anchor(self):
    s=dict(line='等，再来。',pauseAfter='等，',pauseMs=510)
    w=[dict(text='等',start=0,end=1),dict(text='再来',start=1.5,end=2)]
    self.assertEqual(t.measure(s,w,[(1,1.5)])['ms'],500)
    for gaps in ([],[(1,1.45),(1.1,1.5)],[(0,.4)]):
        with self.assertRaises(Exception):t.measure(s,w,gaps)
    with self.assertRaises(Exception):t.boundary(s,w[:1])
    with self.assertRaises(Exception):t.boundary(dict(s,line='等等，再来。'),w)
 def test_wrong_take(self):
    with patch.object(t,'read',return_value=dict(mode='trial',state='完成',key='B')),self.assertRaisesRegex(Exception,'原试片'):
        t.review_job(dict(job='1'*32,key='A'))
