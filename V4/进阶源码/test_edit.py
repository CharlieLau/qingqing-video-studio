import unittest
import edit

class Cuts(unittest.TestCase):
    def test_no_substitution(self):
        self.assertEqual(edit.find('reminder',[{'action':'reply'}])['error'],'缺素材')
    def test_no_rule(self):
        self.assertEqual(edit.find('rule',[])['error'],'缺素材')
    def test_replace(self):
        from unittest.mock import patch
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d, patch.object(edit,'P',Path(d)):
            (Path(d)/'demo.mp4').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'重新执行'):
                edit.find('reminder',[dict(file='demo.mp4',action='reminder',sha256='old')])
    def test_window_units(self):
        import edit
        plan=dict(base='voice.mp4',insert='window.mp4',src=9,start=71,frames=48,total=192)
        self.assertEqual(edit.tracks(plan)[1][2:],(9000000,2958333,2000000,0))

    def test_stale_draft(self):
        import edit,tempfile
        from unittest.mock import patch
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d,patch.object(edit,'P',Path(d)):
            j=dict(base='voice.mp4',insert='insert.mp4')
            for name in j.values():(edit.P/name).write_bytes(b'old')
            j['inputs']=edit.fingerprints(j)
            (edit.P/'insert.mp4').write_bytes(b'new')
            with self.assertRaisesRegex(ValueError,'重做预览'):edit.draft(j,'window')

    def test_frame(self):
        self.assertEqual(round(list(edit.cues())[1][0]*edit.FPS),71)
    def test_boundary(self):
        hit = dict(file='clip.mp4', start=7, end=9)
        self.assertEqual(edit.interval(hit,48),('clip.mp4',7))
        with self.assertRaises(ValueError):edit.interval(hit,49)

    def test_short_range(self):
        from unittest.mock import patch
        import edit
        with patch.object(edit,'find',return_value={'file':'a','start':7,'end':8}):
            with self.assertRaisesRegex(ValueError,'不足'):edit.make_list('discount')

    def test_agent_find_tool_calling(self):
        import hashlib, json, tempfile
        from pathlib import Path
        from unittest.mock import patch
        import edit, llm

        with tempfile.TemporaryDirectory() as d, patch.object(edit, 'P', Path(d)), patch.object(edit, 'OUT', Path(d)):
            clip = Path(d) / 'bargain.mp4'
            clip.write_bytes(b'video-bytes')
            rows = [
                dict(
                    sha256=hashlib.sha256(b'video-bytes').hexdigest(),
                    action='reminder',
                    file='bargain.mp4',
                    start=7,
                    end=10,
                    reason='红色一线折扣权限提示',
                )
            ]
            replies = iter([
                {
                    'choices': [{
                        'finish_reason': 'tool_calls',
                        'message': {
                            'role': 'assistant',
                            'tool_calls': [{
                                'id': 'call_1',
                                'type': 'function',
                                'function': {'name': 'list_shots', 'arguments': '{}'},
                            }],
                        },
                    }]
                },
                {
                    'choices': [{
                        'finish_reason': 'tool_calls',
                        'message': {
                            'role': 'assistant',
                            'tool_calls': [{
                                'id': 'call_2',
                                'type': 'function',
                                'function': {
                                    'name': 'pick_interval',
                                    'arguments': json.dumps({'action': 'reminder', 'frames': 48}),
                                },
                            }],
                        },
                    }]
                },
                {
                    'choices': [{
                        'finish_reason': 'stop',
                        'message': {
                            'role': 'assistant',
                            'content': '{"action":"reminder","reason":"7到10秒出现红字提醒"}',
                        },
                    }]
                },
            ])
            with patch.dict('os.environ', {'LLM_API_KEY': 'test-key'}), patch.object(
                llm, 'post', side_effect=lambda *a, **kw: next(replies)
            ):
                res = edit.agent_find('找到红字折扣提醒', rows=rows, live=True)
            self.assertEqual(res['action'], 'reminder')
            self.assertEqual(res['start'], 7)
            self.assertEqual(res['trace'], ['list_shots', 'pick_interval'])

    def test_offline_agent_find_rejects_unrelated_goal(self):
        import hashlib, tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d, patch.object(edit, 'P', Path(d)), patch.object(edit, 'OUT', Path(d)):
            clip = Path(d) / 'bargain.mp4'
            clip.write_bytes(b'video-bytes')
            rows = [dict(
                sha256=hashlib.sha256(b'video-bytes').hexdigest(),
                action='reminder', file='bargain.mp4', start=7, end=10, reason='红色一线折扣权限提示',
            )]
            ok = edit.agent_find('找到红字折扣提醒', rows=rows, live=False)
            self.assertEqual(ok['action'], 'reminder')
            self.assertTrue((Path(d) / 'selected-shot.json').is_file())
            with self.assertRaisesRegex(ValueError, '缺素材'):
                edit.agent_find('找一段无人机航拍', rows=rows, live=False)
            with self.assertRaisesRegex(ValueError, '缺素材'):
                edit.agent_find('找到折扣权限不足后老板审批拦截的画面', rows=rows, live=False)

    def test_harness_broll_chain(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d, patch.object(edit, 'P', Path(d)), patch.object(edit, 'OUT', Path(d)):
            (Path(d) / 'harness.mp4').write_bytes(b'rendered-harness')
            (Path(d) / 'window.mp4').write_bytes(b'broll-window')
            with patch.object(edit, 'duration', return_value=6.0):
                plan = edit.make_list('harness', insert='window.mp4')
            self.assertEqual(plan['base'], 'harness.mp4')
            self.assertEqual(plan['base_dir'], 'out')
            self.assertEqual(plan['insert'], 'window.mp4')
            self.assertEqual(plan['frames'], 48)

    def test_short_episode_centered_insert(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d, patch.object(edit, 'P', Path(d)), patch.object(edit, 'OUT', Path(d)):
            (Path(d) / 'daily01.mp4').write_bytes(b'episode')
            (Path(d) / 'window.mp4').write_bytes(b'insert')
            for frames in (48, 49, 50, 59, 60, 71, 72):
                with self.subTest(frames=frames), patch.object(edit, 'duration', return_value=frames / 24):
                    plan = edit.make_list('daily01', insert='window.mp4')
                    self.assertEqual(plan['start'], (frames - 48) // 2)
                    self.assertLessEqual(plan['start'] + plan['frames'], frames)
            with patch.object(edit, 'duration', return_value=47 / 24), self.assertRaisesRegex(ValueError, '底片不足'):
                edit.make_list('daily01', insert='window.mp4')
