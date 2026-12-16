import unittest,tempfile
from unittest.mock import patch
from pathlib import Path
import casting as c,agent_api as a
class CastTests(unittest.TestCase):
 def test_tie_and_reject(self):
    first=dict(rank=[1,1,-1])
    self.assertIs(c.choose([first,dict(first)]),first)
    self.assertIs(c.choose([first,dict(rank=[0,4,0])]),first)
    better=dict(rank=[1,2,0])
    self.assertIs(c.choose([first,better]),better)
    with self.assertRaises(Exception):c.choose([dict(rank=[0,4,0])])
 def test_no_retake_on_pass(self):
    s=dict(line='原句')
    r=dict(plan=s,visual=dict(items=[dict(state='通过')]))
    with patch.object(c,'candidate',return_value=dict(rank=[1,1,0])),patch.object(c,'shoot') as shoot:
        c.compete(s,r,None,None,False,lambda **kw:None)
        shoot.assert_not_called()
 def test_fixed_rubric(self):
    s=dict(line='留。',acting='Nod.',checks=['点头','收手'])
    r=dict(visual=dict(items=[dict(criterion='点头',why='没看见',state='未达成')]))
    with patch('performance.design',return_value=dict(shots=[dict(line='改',beat='低头',acting='Nod once.',voice='Soft.',checks=['换条件'])])) as design:
        t=c.redirect(s,r)
        self.assertIn('没看见',design.call_args.args[0]['brief'])
        self.assertEqual(t['checks'],s['checks'])
        self.assertEqual(t['line'],s['line'])
 def test_reject_stale(self):
    s={'line':'甲'}
    j=dict(id='a'*32,mode='trial',state='完成',project=dict(shots=[s],sample=0),key='A',refs=['i','v'])
    r=dict(plan=s,original='A',key='B',frames=150,id='b'*32)
    pin=c.receipt(j,r)
    for shot,refs in [({'line':'乙'},j['refs']),(s,['i','changed'])]:
        with patch.object(c,'read',side_effect=[j,r]),self.assertRaisesRegex(Exception,'重新试拍'):c.resolve(pin,shot,refs,0)
 def test_variable_frames(self):
    from contextlib import ExitStack
    with tempfile.TemporaryDirectory() as d,ExitStack() as ctx:
        for k,v in dict(DATA=Path(d),asset=lambda *x:'a',sha=lambda x:x,probe=lambda f:{'a':150,'b':158,'ab':308}[f],store_media=lambda f:f,master=lambda paths:''.join(paths),caption=lambda f,s:([[0,20,s]],s,[])).items():ctx.enter_context(patch.object(a,k,v))
        ctx.enter_context(patch.object(a.rr,'file',side_effect=lambda x:x))
        ctx.enter_context(patch.object(c,'resolve',return_value=('a',{})))
        shoot=ctx.enter_context(patch.object(a,'shoot',return_value=('b',False)))
        p=dict(shots=[dict(line='甲'),dict(line='乙')],image='host',voice='host',picks={'0':{}})
        j=dict(id='c'*32,project=p,mode='full',refs=['a','a'])
        a.execute(j)
        self.assertEqual(j['state'],'完成',j['note'])
        self.assertEqual(j['frames'],308)
        self.assertEqual(j['results'][1]['start'],150)
        self.assertIn('6.2500',j['subs'])
        shoot.assert_called_once()
