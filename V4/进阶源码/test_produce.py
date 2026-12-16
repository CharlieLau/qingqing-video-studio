import unittest,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
import produce

class Production(unittest.TestCase):
    def test_order(self):
        with self.assertRaises(ValueError):produce.check(produce.load(),['loop','harness'])
    def test_wrong_line(self):
        p=produce.load()
        p.shots[1].line='另一句'
        with self.assertRaises(ValueError):produce.check(p,['harness','loop'])
    def test_wrong_type(self):
        p=produce.load()
        p.shots[0].kind='screen'
        with self.assertRaises(ValueError):produce.check(p,['harness','loop'])
    def test_missing_art(self):
        p=produce.load()
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(produce.ROOT/'episodes',Path(tmp)/'episodes')
            with patch.object(produce,'ROOT',Path(tmp)):
                with self.assertRaisesRegex(FileNotFoundError,'loop 缺配图'):produce.visuals(p)

    def test_direct_repair_loop(self):
        import json, llm
        good = produce.load().model_dump()
        bad = dict(good, shots=list(reversed(good['shots'])))
        replies = iter([
            {'choices': [{'message': {'role': 'assistant', 'content': json.dumps(bad, ensure_ascii=False)}}]},
            {'choices': [{'message': {'role': 'assistant', 'content': json.dumps(good, ensure_ascii=False)}}]},
        ])
        seen = []
        def fake_post(payload):
            seen.append(json.loads(json.dumps(payload['messages'])))
            return next(replies)
        with tempfile.TemporaryDirectory() as tmp, patch.object(produce, 'OUT', Path(tmp)), patch.object(llm, 'post', fake_post):
            plan = produce.direct(['harness', 'loop'])
            self.assertEqual([s.id for s in plan.shots], ['harness', 'loop'])
            self.assertIn('镜头数量或顺序不符', seen[1][-1]['content'])
            self.assertTrue((Path(tmp) / 'proposed.json').is_file())

