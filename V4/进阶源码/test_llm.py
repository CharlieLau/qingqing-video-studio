"""Lessons 01 and 03: async video jobs and the model layer. No network, no GPU, no bill."""
import json, shutil, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import llm, providers, topics


class FakeProvider(providers.Provider):
    """Counts submits. Finishes on the second poll, like a slow remote service."""
    name = 'fake'
    interval = 0

    def __init__(self, fail=None):
        self.submits, self.polls, self.fail = 0, 0, fail

    def submit(self, cid, request):
        self.submits += 1
        return dict(task_ids=['t-' + cid])

    def poll(self, record):
        self.polls += 1
        if self.fail:
            return dict(state=self.fail, error='boom')
        return dict(state='completed' if self.polls >= 2 else 'running')

    def fetch(self, record, state):
        return b'video:' + record['task_ids'][0].encode()


def reply(content=None, tool_calls=None):
    message = {'role': 'assistant', 'content': content}
    if tool_calls:
        message['tool_calls'] = tool_calls
    return {'choices': [{'message': message}]}


class Jobs(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.request = dict(name='demo', line='客户问八折')

    def test_run_twice_submits_once(self):
        p = FakeProvider()
        first = providers.run(p, self.request, self.dir)
        again = providers.run(p, self.request, self.dir)
        self.assertEqual((first, again, p.submits), (self.dir / 'demo.mp4', first, 1))
        meta = json.loads((self.dir / 'demo.shot.json').read_text(encoding='utf8'))
        self.assertEqual(meta['line'], '客户问八折')

    def test_resume_after_crash_does_not_resubmit(self):
        p = FakeProvider(fail='uncertain')
        with self.assertRaisesRegex(RuntimeError, 'uncertain'):
            providers.run(p, self.request, self.dir)
        p.fail = None
        providers.run(p, self.request, self.dir)
        self.assertEqual(p.submits, 1)

    def test_failed_job_archives_record_and_allows_retry(self):
        p = FakeProvider(fail='failed')
        with self.assertRaisesRegex(RuntimeError, 'failed'):
            providers.run(p, self.request, self.dir)
        p.fail = None
        providers.run(p, self.request, self.dir)
        self.assertEqual(p.submits, 2)
        self.assertEqual(len(list(self.dir.glob('*.failed.json'))), 1)

    def test_new_line_refuses_to_overwrite(self):
        p = FakeProvider()
        providers.run(p, self.request, self.dir)
        with self.assertRaisesRegex(FileExistsError, '归档'):
            providers.run(p, dict(self.request, line='客户问七折'), self.dir)

    def test_bad_download_is_rejected(self):
        p = FakeProvider()
        p.poll = lambda record: dict(state='completed', sha256='0' * 64)
        with self.assertRaisesRegex(ValueError, '摘要'):
            providers.run(p, self.request, self.dir)
        self.assertFalse((self.dir / 'demo.mp4').exists())

    @unittest.skipUnless(shutil.which('ffmpeg'), 'needs ffmpeg')
    def test_mock_provider_makes_a_real_video(self):
        p = providers.MockProvider(self.dir / 'service')
        out = providers.run(p, dict(name='demo', line='一句很短的话'), self.dir / 'private')
        self.assertGreater(out.stat().st_size, 1000)

    def test_concurrent_or_timeout_submit_blocks_double_billing(self):
        import threading

        class SlowProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.entered = threading.Event()
                self.release = threading.Event()

            def submit(self, cid, request):
                self.submits += 1
                self.entered.set()
                self.release.wait(timeout=2)
                raise TimeoutError('submit response timed out')

        with tempfile.TemporaryDirectory() as d:
            provider = SlowProvider()

            def worker():
                try:
                    providers.run(provider, {'name': 'demo', 'line': '并发测试'}, Path(d), attempts=1)
                except Exception:
                    pass

            t1 = threading.Thread(target=worker)
            t1.start()
            provider.entered.wait(timeout=2)
            with self.assertRaisesRegex(RuntimeError, '状态未知'):
                providers.run(provider, {'name': 'demo', 'line': '并发测试'}, Path(d), attempts=1)
            provider.release.set()
            t1.join(timeout=3)
            self.assertEqual(provider.submits, 1)
            with self.assertRaisesRegex(RuntimeError, '状态未知'):
                providers.run(provider, {'name': 'demo', 'line': '并发测试'}, Path(d), attempts=1)
            self.assertEqual(provider.submits, 1)

    def test_delayed_lock_rechecks_record_and_avoids_duplicate_submit(self):
        import os, threading

        real_open = os.open
        pause, resume = threading.Event(), threading.Event()
        provider = FakeProvider(fail='uncertain')

        def controlled_open(path, *a, **k):
            if str(path).endswith('.pending') and threading.current_thread().name == 'A':
                pause.set()
                if not resume.wait(5):
                    raise TimeoutError()
            return real_open(path, *a, **k)

        def submit():
            try:
                providers.run(provider, dict(name='race', line='同一任务'), self.dir / 'race', attempts=1)
            except Exception:
                pass

        with patch.object(os, 'open', side_effect=controlled_open):
            a = threading.Thread(target=submit, name='A')
            a.start()
            self.assertTrue(pause.wait(3))
            try:
                submit()
            finally:
                resume.set()
                a.join(timeout=3)
        self.assertEqual(provider.submits, 1)

    def test_same_name_different_line_concurrent_write_keeps_receipt_consistent(self):
        import threading

        folder = self.dir / 'same'
        folder.mkdir()
        a_ready, release_a = threading.Event(), threading.Event()
        real_write = providers.atomic_write

        def delayed_write(path, data):
            real_write(path, data)
            if threading.current_thread().name == 'A' and str(path).endswith('.shot.json'):
                a_ready.set()
                if not release_a.wait(5):
                    raise TimeoutError()

        results = {}

        def worker(line):
            try:
                providers.run(FakeProvider(), dict(name='same', line=line), folder, attempts=3)
                results[line] = 'ok'
            except Exception as exc:
                results[line] = type(exc).__name__

        with patch.object(providers, 'atomic_write', side_effect=delayed_write):
            t = threading.Thread(name='A', target=worker, args=('A',))
            t.start()
            try:
                self.assertTrue(a_ready.wait(3))
                worker('B')
            finally:
                release_a.set()
                t.join(timeout=3)
        self.assertEqual(results['A'], 'ok')
        self.assertEqual(results['B'], 'FileExistsError')
        meta = json.loads((folder / 'same.shot.json').read_text(encoding='utf8'))
        self.assertEqual(meta['line'], 'A')
        self.assertEqual(meta['sha256'], providers.sha((folder / 'same.mp4').read_bytes()))

    def test_missing_key_does_not_leave_pending_lock(self):
        with patch.dict('os.environ', {'DASHSCOPE_API_KEY': '', 'LLM_API_KEY': '', 'CLOUD_VIDEO_MODEL': 'demo'}):
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, 'DASHSCOPE_API_KEY'):
                    providers.run(providers.DashScopeProvider(), dict(name='check', line='test'), self.dir, attempts=1)
        self.assertEqual(list(self.dir.glob('*.pending')), [])


class Model(unittest.TestCase):
    def setUp(self):
        read = lambda n: json.loads((topics.ROOT / n).read_text(encoding='utf-8-sig'))
        self.sources, self.samples = read('sources.json'), read('sample.json')

    def test_repair_loop_feeds_the_error_back(self):
        bad = dict(self.samples[0], quote='以后所有故障都能自动解决')
        answers = [reply(json.dumps({'candidates': [bad]}, ensure_ascii=False)),
                   reply(json.dumps({'candidates': self.samples}, ensure_ascii=False))]
        seen = []
        def fake(payload):
            seen.append(json.loads(json.dumps(payload['messages'])))
            return answers[len(seen) - 1]
        with patch.object(llm, 'post', fake):
            got = topics.ask(topics.PICK, self.sources,
                             check=lambda a: topics.checked(a['candidates'], self.sources))
        self.assertEqual([x['id'] for x in got], ['A', 'C', 'D'])
        self.assertIn('引文未在原文中出现', seen[1][-1]['content'])

    def test_repair_loop_handles_null_field_without_attribute_error(self):
        bad = dict(self.samples[0], quote=None)
        answers = iter([reply(json.dumps({'candidates': [bad]}, ensure_ascii=False)),
                        reply(json.dumps({'candidates': self.samples}, ensure_ascii=False))])
        with patch.object(llm, 'post', lambda payload: next(answers)):
            got = topics.ask(topics.PICK, self.sources,
                             check=lambda a: topics.checked(a['candidates'], self.sources))
        self.assertEqual([x['id'] for x in got], ['A', 'C', 'D'])

    def test_repair_loop_gives_up(self):
        with patch.object(llm, 'post', lambda payload: reply('不是 JSON')):
            with self.assertRaisesRegex(llm.ModelError, '3 次'):
                llm.chat_json('输出 JSON', {}, retries=2)

    def test_agent_loop_runs_tools_until_answer(self):
        calls = iter([
            reply(tool_calls=[{'id': '1', 'type': 'function',
                               'function': {'name': 'find', 'arguments': '{"action": "reminder"}'}}]),
            reply(tool_calls=[{'id': '2', 'type': 'function',
                               'function': {'name': 'delete_all', 'arguments': '{}'}}]),
            reply('reminder 在 7 到 10 秒'),
        ])
        tools = {'find': ('按动作找镜头', {'type': 'object', 'properties': {'action': {'type': 'string'}}},
                          lambda action: {'file': 'bargain.mp4', 'start': 7, 'end': 10})}
        initial = [{'role': 'user', 'content': '找红字'}]
        with patch.object(llm, 'post', lambda payload: next(calls)):
            answer, trace = llm.run_agent_loop(initial, tools)
        self.assertEqual(len(initial), 1)
        self.assertEqual(answer, 'reminder 在 7 到 10 秒')
        self.assertEqual(trace[0]['result']['start'], 7)
        self.assertIn('没有这个工具', trace[1]['result']['error'])

    def test_agent_loop_has_a_step_budget(self):
        loop = reply(tool_calls=[{'id': '1', 'type': 'function',
                                  'function': {'name': 'find', 'arguments': '{}'}}])
        tools = {'find': ('找', {'type': 'object', 'properties': {}}, lambda: {'error': '缺素材'})}
        with patch.object(llm, 'post', lambda payload: loop):
            with self.assertRaisesRegex(llm.ModelError, '3 步') as ctx:
                llm.run_agent_loop([{'role': 'user', 'content': '找'}], tools, max_steps=3)
            self.assertEqual(len(ctx.exception.trace), 3)

    def test_missing_key_fails_before_network(self):
        with patch.dict('os.environ', {'LLM_API_KEY': '', 'DASHSCOPE_API_KEY': ''}):
            with self.assertRaisesRegex(llm.ModelError, 'LLM_API_KEY'):
                llm.post({})


if __name__ == '__main__':
    unittest.main()
