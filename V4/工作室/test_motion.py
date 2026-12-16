import unittest
import motion_agent as m
from unittest.mock import patch

class Motion(unittest.TestCase):
    def setUp(self):
        self.b=m.read(m.rr.BASE/'案例'/'净单'/'分镜.json')
        self.b['assets']=[x for x in self.b['assets'] if not x.get('mg')]
        self.args=(self.b,self.b['motion']['plan'],self.b['motion']['graphics'])
        self.layer=self.args[2]['scenes'][0]['layers'][0]
    def test_order(self):
        job,shots=m.validate(*self.args)
        self.assertEqual([s['asset'] for s in shots],[4,2,5,3])
        self.assertEqual(sum(round(s['seconds']*24) for s in shots),366)
    def test_outside(self):
        self.layer[2]=-10
        self.assertRaises(ValueError,m.validate,*self.args)
    def test_animation(self):
        self.layer[-1]='script'
        self.assertRaises(ValueError,m.validate,*self.args)
    def test_bad_ref(self):
        self.args[1]['shots'][1]['asset']=8
        self.assertRaises(ValueError,m.validate,*self.args)
    def test_unlock(self):
        with patch.object(m,'draw',side_effect=ValueError('render')):
            self.assertRaisesRegex(ValueError,'render',m.compose,*self.args)
        self.assertFalse(m.LOCK.locked())


class SampleReports(unittest.TestCase):
    def test_styled_evidence(self):
        p=m.read(m.rr.BASE/'案例/净单新版/分镜.json')
        self.assertEqual(len(m.evidence(p)),3)
        for a in p['assets']:
            if not a.get('mg'): self.assertEqual(a['report']['source'],a['key'])
