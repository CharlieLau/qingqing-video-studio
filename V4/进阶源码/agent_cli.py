"""Claude Code CLI + Zhipu GLM multi-agent isolated runner.

Each role runs in a fresh, non-persistent `claude -p` process with its own
system prompt, tool whitelist, and GLM Anthropic-compatible environment.
"""
import argparse
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ZHIPU_ANTHROPIC_URL = 'https://open.bigmodel.cn/api/anthropic'
DEFAULT_GLM_MODEL = 'glm-4.7'

ROLES = {
    'selector': {
        'title': '选题 Agent',
        'system': '你是视频工作室的选题助手。只从原文挑选候选，必须调用 topics.py --verify 核验引文，不得替用户拍板。',
        'allowed_tools': ['Read', 'Bash(python topics.py --verify *)'],
    },
    'director': {
        'title': '编导 Agent',
        'system': '你是视频工作室的编导。严格按照模板库 Schema 和已有台词拆多镜，禁止篡改已确认台词，只输出 JSON。',
        'allowed_tools': ['Read'],
    },
    'editor': {
        'title': '剪辑找素材 Agent',
        'system': '你是视频工作室的剪辑助理。只通过 edit.py 和资料库索引查找 B-roll 片段，找不到就如实回报缺素材。',
        'allowed_tools': ['Read', 'Bash(python edit.py *)'],
    },
    'auditor': {
        'title': '独立质检 Agent',
        'system': '你是独立质检员。你看不到编导草稿意图，只有只读权限，只基于证据指出画面未证明的台词，绝不批准发布。',
        'allowed_tools': [],
    },
    'retro': {
        'title': '持续学习复盘 Agent',
        'system': (
            '你是视频工作室的复盘学习助理。阅读审片退回理由、局部返工记录和现有规则库，'
            '提炼 1 条不重复、可执行的候选经验。只输出 JSON：{"advice":"不超过40字","suggested_exception":"建议反例"}'
        ),
        'allowed_tools': [],
    },
}


def find_claude():
    explicit = os.getenv('CLAUDE_BIN', '').strip()
    if explicit:
        return explicit
    return shutil.which('claude.cmd') or shutil.which('claude')


def glm_env(model=None):
    """Build subprocess env pointing Claude CLI to Zhipu GLM without mutating global config."""
    env = dict(os.environ)
    env['PYTHONUTF8'] = '1'
    zhipu_key = (os.getenv('ZHIPU_API_KEY') or os.getenv('GLM_API_KEY') or '').strip()
    if zhipu_key:
        env['ANTHROPIC_BASE_URL'] = os.getenv('ANTHROPIC_BASE_URL', ZHIPU_ANTHROPIC_URL).strip()
        env['ANTHROPIC_AUTH_TOKEN'] = zhipu_key
        env['ANTHROPIC_MODEL'] = (model or os.getenv('GLM_MODEL') or DEFAULT_GLM_MODEL).strip()
    elif model:
        env['ANTHROPIC_MODEL'] = model.strip()
    return env


def build_command(role, prompt, *, system_extra='', model=None, claude_bin=None):
    if role not in ROLES:
        raise ValueError('未知 Agent 角色：' + role)
    exe = claude_bin or find_claude()
    if not exe:
        raise FileNotFoundError('未找到 claude CLI，请先安装 Claude Code 或设置 CLAUDE_BIN')
    spec = ROLES[role]
    system_prompt = spec['system']
    if system_extra.strip():
        system_prompt = system_prompt + '\n\n' + system_extra.strip()
    cmd = [
        exe,
        '-p',
        prompt,
        '--output-format', 'json',
        '--no-session-persistence',
        '--system-prompt', system_prompt,
    ]
    if model or os.getenv('GLM_MODEL'):
        cmd += ['--model', (model or os.getenv('GLM_MODEL')).strip()]
    tools = spec['allowed_tools']
    if tools:
        cmd += ['--allowedTools', *tools]
    else:
        cmd += ['--tools', '']
    return cmd


def run_role(role, prompt, *, system_extra='', model=None, cwd=None, timeout=180):
    """Execute a single physically isolated Agent role via claude -p."""
    cmd = build_command(role, prompt, system_extra=system_extra, model=model)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd or ROOT),
        env=glm_env(model),
        capture_output=True,
        text=True,
        encoding='utf8',
        timeout=timeout,
        check=True,
    )
    raw = json.loads(proc.stdout)
    text = raw.get('result', '') if isinstance(raw, dict) else str(raw)
    return dict(
        role=role,
        title=ROLES[role]['title'],
        model=glm_env(model).get('ANTHROPIC_MODEL', ''),
        result=text,
        raw=raw,
    )


def run_parallel(tasks, max_workers=3):
    """Fan out multiple isolated role calls concurrently. Each task is (role, prompt, kwargs)."""
    def _one(item):
        role, prompt, kwargs = item
        return run_role(role, prompt, **kwargs)

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(_one, tasks))


def status():
    exe = find_claude()
    has_glm = bool((os.getenv('ZHIPU_API_KEY') or os.getenv('GLM_API_KEY') or '').strip())
    return dict(
        claude_bin=exe or '',
        glm_configured=has_glm,
        base_url=os.getenv('ANTHROPIC_BASE_URL', ZHIPU_ANTHROPIC_URL) if has_glm else os.getenv('ANTHROPIC_BASE_URL', ''),
        model=os.getenv('GLM_MODEL', DEFAULT_GLM_MODEL) if has_glm else os.getenv('ANTHROPIC_MODEL', ''),
        roles={k: v['title'] for k, v in ROLES.items()},
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['status', 'run'])
    parser.add_argument('--role', default='director')
    parser.add_argument('--prompt', default='')
    args = parser.parse_args()
    if args.action == 'status':
        print(json.dumps(status(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(run_role(args.role, args.prompt), ensure_ascii=False, indent=2))
