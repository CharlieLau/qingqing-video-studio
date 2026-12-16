import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import h3
import providers


class H3StateTests(unittest.TestCase):
    def test_token_whitespace(self):
        with patch.dict('os.environ', {'H3TM_TOKEN': '  \t'}):
            self._run_preflight_case('H3TM_TOKEN')
        with patch.dict('os.environ', {'H3TM_TOKEN': '  example\n'}), h3.session() as client:
            self.assertEqual(client.headers['Authorization'], 'Bearer example')

    def test_invalid_success_envelope(self):
        with patch.object(h3, 'session') as session:
            client = session.return_value
            response = client.request.return_value
            response.status_code = 200
            response.json.side_effect = [ValueError(), None, [], {}, {'data': []}]
            for _ in range(5):
                with self.assertRaisesRegex(RuntimeError, 'H3_INVALID_RESPONSE'):
                    h3.call(client, 'status')

    def test_invalid_preflight_leaves_no_pending(self):
        for status, caps in [(None, {}), ({}, {}), ({'paused': 0}, {}),
                             ({'paused': False}, []), ({'paused': False}, {}),
                             ({'paused': False}, {'ready': 'false'})]:
            def reply(client, path):
                return status if path == 'status' else caps
            with self.subTest(status=status, caps=caps), patch.object(h3, 'session'), patch.object(
                h3, 'call', side_effect=reply
            ):
                self._run_preflight_case('H3_INVALID_RESPONSE')

    def test_invalid_batch_or_artifact(self):
        done = dict(state='completed', attempts=[dict(prompt_id='p')])
        for replies in [[{}], [dict(state=' ')], [dict(state='completed', attempts=[])],
                        [dict(state='completed', attempts=[None])], [done, dict(items=[])],
                        [done, dict(items=[{}])], [done, dict(items=[None])]]:
            with self.subTest(replies=replies), patch.object(h3, 'session'), patch.object(
                h3, 'call', side_effect=replies
            ), self.assertRaisesRegex(RuntimeError, 'H3_INVALID_RESPONSE'):
                h3.status(dict(task_ids=['task']))
        with patch.object(h3, 'session'), self.assertRaisesRegex(RuntimeError, 'task_ids'):
            h3.status(dict(task_ids=[]))

    def test_one_preflight_and_normalized_states(self):
        replies = [dict(paused=False), dict(ready=True), dict(asset_id='img'), dict(asset_id='wav'),
                   dict(task_ids=['task'], batch_id='b', paused=True), dict(state=' Queued '), {},
                   dict(state=' COLLECTING '), dict(state=' Completed ', attempts=[dict(prompt_id='p')]),
                   dict(items=[dict(sha256=providers.sha(b'media'), artifact_id='file')])]
        with tempfile.TemporaryDirectory() as td, patch.object(h3, 'session'), patch.object(
            h3, 'call', side_effect=replies
        ) as call, patch.object(h3, 'download', return_value=b'media'), patch('time.sleep'):
            root = Path(td)
            img, voice = root / 'ref.png', root / 'ref.wav'
            img.write_bytes(b'img')
            voice.write_bytes(b'wav')
            request = dict(name='test', line='离线', image=str(img), voice=str(voice))
            out = providers.run(providers.H3Provider(), request, root / 'out', attempts=3)
            self.assertEqual(out.read_bytes(), b'media')
            paths = [c.args[1] for c in call.call_args_list]
            self.assertEqual(paths.count('status'), 1)
            self.assertEqual(paths.count('capabilities?workflow_profile=' + h3.PROFILE), 1)
            self.assertEqual(paths.count('batches/b/start'), 1)

    def test_h3_inflight_and_final_states(self):
        job = dict(task_ids=['task'])
        for raw in [
            'queued', 'preparing', 'dispatching', 'submitted', 'running',
            'collecting', 'cancel_requested', 'uncertain', 'failed', 'cancelled', 'unexpected',
        ]:
            with self.subTest(raw=raw), patch.object(h3, 'session'), patch.object(
                h3, 'call', return_value=dict(state=raw)
            ):
                state = providers.H3Provider().poll(job)['state']
                if raw in ('failed', 'cancelled', 'uncertain', 'unexpected'):
                    self.assertEqual(state, raw)
                else:
                    self.assertIn(state, providers.ACTIVE)

    def test_completed_keeps_artifact_reference(self):
        result = [
            dict(state='completed', attempts=[dict(prompt_id='p')]),
            dict(items=[dict(sha256='digest', artifact_id='file')]),
        ]
        with patch.object(h3, 'session'), patch.object(h3, 'call', side_effect=result):
            self.assertEqual(
                providers.H3Provider().poll(dict(task_ids=['task'])),
                dict(state='completed', sha256='digest', artifact='file'),
            )

    def _run_preflight_case(self, expect_regex):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            img = root / 'ref.png'
            voice = root / 'ref.wav'
            img.write_bytes(b'img')
            voice.write_bytes(b'wav')
            req = dict(name='harness', line='测试预检', image=str(img), voice=str(voice))
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, expect_regex):
                    providers.run(providers.H3Provider(), req, root / 'out', attempts=1)
            self.assertEqual(list((root / 'out').glob('*.pending')), [])

    def test_missing_token_leaves_no_pending_lock(self):
        with patch.dict('os.environ', {'H3TM_TOKEN': ''}):
            self._run_preflight_case('H3TM_TOKEN')

    def test_paused_dispatcher_leaves_no_pending_lock(self):
        with patch.object(h3, 'session'), patch.object(h3, 'call', return_value=dict(paused=True)):
            self._run_preflight_case('Dispatcher paused')

    def test_unready_workflow_leaves_no_pending_lock(self):
        def fake_call(_s, path, *a, **kw):
            return dict(paused=False) if path == 'status' else dict(ready=False)

        with patch.object(h3, 'session'), patch.object(h3, 'call', side_effect=fake_call):
            self._run_preflight_case('H3_UNAVAILABLE')
