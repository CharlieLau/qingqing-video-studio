import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import agent_cli
import library
import memory


class AgentCliTests(unittest.TestCase):
    def test_glm_env_configures_zhipu_anthropic_endpoint(self):
        with patch.dict('os.environ', {'ZHIPU_API_KEY': 'zhipu-test-key'}, clear=True):
            env = agent_cli.glm_env()
        self.assertEqual(env['ANTHROPIC_BASE_URL'], agent_cli.ZHIPU_ANTHROPIC_URL)
        self.assertEqual(env['ANTHROPIC_AUTH_TOKEN'], 'zhipu-test-key')
        self.assertEqual(env['ANTHROPIC_MODEL'], agent_cli.DEFAULT_GLM_MODEL)

    def test_build_command_enforces_isolation_and_tool_sandbox(self):
        cmd_editor = agent_cli.build_command('editor', '找红字提醒', claude_bin='claude.cmd')
        self.assertIn('--no-session-persistence', cmd_editor)
        self.assertIn('--allowedTools', cmd_editor)
        self.assertIn('Bash(python edit.py *)', cmd_editor)

        cmd_auditor = agent_cli.build_command('auditor', '核对证据', claude_bin='claude.cmd')
        self.assertIn('--no-session-persistence', cmd_auditor)
        self.assertNotIn('--allowedTools', cmd_auditor)
        self.assertIn('--tools', cmd_auditor)

    def test_run_parallel_isolates_roles(self):
        class FakeProc:
            def __init__(self, role):
                self.stdout = json.dumps({'result': f'ok-{role}'})

        def fake_run(cmd, **kwargs):
            role = 'auditor' if '--tools' in cmd else 'director'
            return FakeProc(role)

        with patch.object(agent_cli, 'find_claude', return_value='claude.cmd'), patch.object(
            agent_cli.subprocess, 'run', side_effect=fake_run
        ):
            results = agent_cli.run_parallel([
                ('director', '拆两镜', {}),
                ('auditor', '独立核对', {}),
            ])
        self.assertEqual([r['role'] for r in results], ['director', 'auditor'])
        self.assertEqual([r['result'] for r in results], ['ok-director', 'ok-auditor'])


class LibraryAndLearningTests(unittest.TestCase):
    def test_pluggable_template_registry(self):
        names = [t['id'] for t in library.list_templates()]
        self.assertIn('tech', names)
        self.assertIn('product', names)

        with tempfile.TemporaryDirectory() as td:
            custom = Path(td) / 'quote-card'
            custom.mkdir()
            (custom / 'template.json').write_text(
                json.dumps({
                    'id': 'quote-card',
                    'name': '金句卡片',
                    'required_fields': ['title', 'quote', 'speaker'],
                }),
                encoding='utf8',
            )
            tpl = library.validate_episode(
                {'template': 'quote-card', 'title': '复盘', 'quote': '少即是多', 'speaker': 'a.mp4'},
                base=td,
            )
            self.assertEqual(tpl['name'], '金句卡片')
            with self.assertRaisesRegex(ValueError, '缺少必填字段 quote'):
                library.validate_episode({'template': 'quote-card', 'title': '复盘', 'speaker': 'a.mp4'}, base=td)

    def test_unified_asset_library_idempotency_and_freshness(self):
        with tempfile.TemporaryDirectory() as td, closing(sqlite3.connect(':memory:')) as c:
            library.setup_library(c)
            clip = Path(td) / 'window.mp4'
            clip.write_bytes(b'raw-broll-bytes')
            first = library.register_asset(c, 'broll', clip, tags=['窗边', '空镜'], summary='窗边守着一方天地')
            second = library.register_asset(c, 'broll', clip, tags=['窗边'], summary='')
            self.assertEqual(first['id'], second['id'])

            hits = library.search_assets(c, query='窗边', kind='broll')
            self.assertEqual(len(hits), 1)
            self.assertTrue(hits[0]['fresh'])

            clip.write_bytes(b'modified-broll-bytes')
            stale_hits = library.search_assets(c, query='窗边', kind='broll')
            self.assertFalse(stale_hits[0]['fresh'])

    def test_continuous_learning_distill_stays_pending_until_approved(self):
        with closing(sqlite3.connect(':memory:')) as c:
            memory.setup(c)
            fake_reply = {
                'role': 'retro',
                'result': json.dumps({
                    'advice': '涉及报错画面结尾留足12帧停顿',
                    'suggested_exception': '快节奏口播开场钩子不适用',
                }, ensure_ascii=False),
            }
            with patch.object(agent_cli, 'run_role', return_value=fake_reply):
                cand = memory.distill_feedback(
                    c, 'Harness', '剪辑', '第一镜结束太急，多停半秒', {'extra': 12}, live=True
                )
            self.assertEqual(cand['state'], '候选')
            self.assertEqual(memory.active(c, 'Harness', '剪辑'), [])

            memory.approve(c, cand['id'], cand['suggested_exception'])
            enabled = memory.active(c, 'Harness', '剪辑')
            self.assertEqual(len(enabled), 1)
            self.assertEqual(enabled[0]['advice'], '涉及报错画面结尾留足12帧停顿')

    def test_workbench_api_wires_templates_assets_agents_and_memory(self):
        import desk
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory() as td, patch.object(desk, 'DATA', Path(td)):
            desk.setup()
            sample_clip = Path(td) / 'window.mp4'
            sample_clip.write_bytes(b'broll-video')
            with TestClient(desk.app, headers={'X-Studio': '1'}) as client:
                tpls = client.get('/templates').json()
                self.assertIn('tech', [t['id'] for t in tpls])
                self.assertIn('product', [t['id'] for t in tpls])

                st = client.get('/agents/status').json()
                self.assertIn('retro', st['roles'])

                reg = client.post('/assets', json={
                    'kind': 'broll',
                    'path': str(sample_clip),
                    'tags': ['窗边'],
                    'summary': '窗边空镜',
                })
                self.assertEqual(reg.status_code, 200)
                found = client.get('/assets', params={'q': '窗边'}).json()
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0]['fresh'])

                cand = client.post('/memory/distill', json={'note': '结尾多停半秒'}).json()
                self.assertEqual(cand['state'], '候选')
                self.assertEqual(client.post(f"/memory/approve/{cand['id']}", json={'exception': ''}).status_code, 400)
                self.assertEqual(
                    client.post(f"/memory/approve/{cand['id']}", json={'exception': '报错画面除外'}).status_code, 200
                )
                rules = client.get('/memory/rules').json()
                self.assertEqual(rules[0]['state'], '启用')
                self.assertEqual(client.post(f"/memory/withdraw/{cand['id']}").status_code, 200)
                rules_after = client.get('/memory/rules').json()
                self.assertEqual(rules_after[0]['state'], '撤回')

    def test_pluggable_template_passes_studio_validate(self):
        import studio

        with tempfile.TemporaryDirectory() as td:
            custom = Path(td) / 'quote-card'
            custom.mkdir()
            (custom / 'template.json').write_text(
                json.dumps({'id': 'quote-card', 'name': '金句卡片', 'required_fields': ['title', 'quote', 'speaker']}),
                encoding='utf8',
            )
            with patch.object(library, 'TEMPLATES_DIR', Path(td)):
                job = {'template': 'quote-card', 'title': '复盘', 'quote': '少即是多', 'speaker': 'a.mp4'}
                self.assertEqual(studio.validate(job)['template'], 'quote-card')

    def test_rejection_vote_auto_distills_pending_candidate(self):
        import desk, versions
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory() as td, patch.object(desk, 'DATA', Path(td)):
            desk.setup()
            out_dir = Path(td) / 'out'
            out_dir.mkdir()
            (out_dir / 'retake.mp4').write_bytes(b'retake-bytes')
            app = desk.FastAPI()
            versions.install(app, desk.db, Path(td), Path(td))
            with TestClient(app) as client:
                bid = client.post('/review/send/retake').json()['id']
                res = client.post(
                    f'/review/vote/{bid}',
                    json={'decision': '退回', 'note': '第一镜停顿太短', 'at_ms': 3000},
                ).json()
                self.assertTrue(res['applied'])
                self.assertEqual(res['candidate']['state'], '候选')

    def test_director_injects_memory_rules(self):
        import llm, produce

        with tempfile.TemporaryDirectory() as td, patch.object(produce, 'OUT', Path(td)), closing(sqlite3.connect(':memory:')) as c:
            memory.setup(c)
            k = memory.propose(c, 'Harness', '编导', '画面说明注明结尾留半秒停顿')
            memory.approve(c, k, '无文字画面不适用')
            captured = {}

            def fake_chat_json(system, data, **kwargs):
                captured['system'] = system
                return produce.load()

            with patch.object(llm, 'chat_json', side_effect=fake_chat_json):
                produce.direct(['harness', 'loop'], memory_conn=c)
            self.assertIn('画面说明注明结尾留半秒停顿', captured['system'])
            self.assertTrue((Path(td) / 'proposed.json').is_file())
