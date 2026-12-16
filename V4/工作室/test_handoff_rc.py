"""Regression tests for handoff and task state. No H3 or model requests."""
import unittest
from unittest.mock import patch
import agent_api as api
import render

class HandoffTests(unittest.TestCase):
    def test_untracked_is_not_failure(self):
        job=dict(id='a'*12,state='制作中')
        with patch.object(api,'active',set()),patch.object(api,'read',return_value=job):
            self.assertEqual(api.action('job',job)['state'],'待核实')
            self.assertEqual(job['state'],'制作中')
            api.active.add(job['id'])
            self.assertEqual(api.job_view(job)['state'],'制作中')
        for state in ['完成','失败']:
            self.assertEqual(api.job_view(dict(job,state=state))['state'],state)

    def test_half_frame_cut(self):
        rows=render.plan({'subs':'0 0.68 A\n0.6875 1.1667 B\n1.1667 6.4 C'},158)[0]
        self.assertEqual(rows[1],[16,28,'B'])
        self.assertEqual(render.pair([.6875,.8125],158),(16,20))

