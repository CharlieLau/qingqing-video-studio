"""Scoped, explicitly approved editing memory with A/B prompt injection."""
import json
import sqlite3
import sys
from contextlib import closing

from change import OUT, frames

DEFAULT_SCOPES = [
    ('Harness', 'tech', ''),
    ('绿泡泡', 'product', '折扣录像只证明红字提醒'),
]

PROJECT_ALIASES = {
    'discount': '绿泡泡',
    'harness': 'Harness',
}


def normalize_project(project):
    key = str(project or '').strip()
    return PROJECT_ALIASES.get(key.lower(), key)


def setup(c):
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS scopes(
            project TEXT PRIMARY KEY, template TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS rules(
            id INTEGER PRIMARY KEY, project TEXT, role TEXT,
            advice TEXT, exception TEXT, state TEXT
        );
        CREATE TABLE IF NOT EXISTS dispatch(id INTEGER PRIMARY KEY, context TEXT);
        """
    )
    for project, template, evidence in DEFAULT_SCOPES:
        c.execute(
            'INSERT OR IGNORE INTO scopes(project, template, evidence) VALUES(?, ?, ?)',
            (project, template, evidence),
        )
    c.execute("UPDATE rules SET project='绿泡泡' WHERE project='discount'")


def register_scope(c, project, template, evidence=''):
    if not project.strip() or not template.strip():
        raise ValueError('项目名与模板名不能为空')
    c.execute(
        'INSERT OR REPLACE INTO scopes(project, template, evidence) VALUES(?, ?, ?)',
        (project.strip(), template.strip(), evidence.strip()),
    )


def active(c, project, role):
    project = normalize_project(project)
    rows = c.execute(
        """SELECT id, advice, exception FROM rules
           WHERE project=? AND role=? AND state='启用' ORDER BY id""",
        (project, role),
    )
    return [dict(id=k, advice=text, exclude=ex) for k, text, ex in rows]


def dispatch(c, project, role):
    project = normalize_project(project)
    context = dict(project=project, role=role, rules=active(c, project, role))
    scope = c.execute(
        'SELECT template, evidence FROM scopes WHERE project=?',
        (project,),
    ).fetchone()
    if role == '口播':
        context.update(image='HOST_IMAGE', voice='HOST_VOICE')
    if role == '编导':
        if not scope:
            raise KeyError('未注册项目作用域：' + project)
        context['template'] = scope[0]
    if scope and scope[1] and role in ('编导', '质检'):
        context['evidence'] = scope[1]
    c.execute(
        'INSERT INTO dispatch(context) VALUES(?)',
        (json.dumps(context, ensure_ascii=False),),
    )
    return context


def inject_rules(c, project, role, base_prompt):
    """Append only active, scoped rules (with counter-examples) to an Agent prompt."""
    rules = active(c, project, role)
    if not rules:
        return base_prompt
    lines = [
        base_prompt.rstrip(),
        '',
        f'【已启用的 {project}/{role} 经验规则】',
    ]
    for r in rules:
        lines.append(f"- 规则 #{r['id']}：{r['advice']}（反例/不适用：{r['exclude']}）")
    return '\n'.join(lines)


def ab_prompt(c, project, role, base_prompt):
    """Build a reproducible before/after prompt pair for A/B memory evaluation."""
    rules = active(c, project, role)
    return dict(
        project=project,
        role=role,
        rule_ids=[r['id'] for r in rules],
        without_memory=base_prompt,
        with_memory=inject_rules(c, project, role, base_prompt),
    )


def propose(c, project, role, advice):
    project = normalize_project(project)
    if not advice.strip():
        raise ValueError('建议不能为空')
    return c.execute(
        "INSERT INTO rules VALUES(NULL, ?, ?, ?, '', '候选')",
        (project, role, advice),
    ).lastrowid


def approve(c, key, exception):
    if not exception.strip():
        raise ValueError('先给一个反例')
    changed = c.execute(
        "UPDATE rules SET state='启用', exception=? WHERE id=? AND state='候选'",
        (exception, key),
    )
    if not changed.rowcount:
        raise ValueError('只能确认候选')


def withdraw(c, key):
    changed = c.execute(
        "UPDATE rules SET state='撤回' WHERE id=? AND state='启用'",
        (key,),
    )
    if not changed.rowcount:
        raise ValueError('只能撤回已启用的规则')


def distill_feedback(c, project, role, rejection_note, change_report=None, live=False):
    """Continuous learning: distill a rejection/retake into a PENDING candidate rule."""
    project = normalize_project(project)
    note = str(rejection_note or '').strip()
    if not note:
        raise ValueError('退回理由不能为空')
    existing = active(c, project, role)
    if live:
        import agent_cli

        payload = dict(
            project=project,
            role=role,
            rejection_note=note,
            change_report=change_report or {},
            existing_rules=existing,
        )
        reply = agent_cli.run_role(
            'retro',
            '根据以下审片退回和返工记录，提炼 1 条不重复的候选经验：\n'
            + json.dumps(payload, ensure_ascii=False),
        )
        data = json.loads(reply['result'])
        advice = str(data.get('advice', '')).strip()
        suggested_exception = str(data.get('suggested_exception', '')).strip()
    else:
        advice = f'避免重复返工：{note[:32]}'
        suggested_exception = '画面展示报错或关键代码时需留足阅读时间'

    if not advice:
        raise ValueError('复盘未提炼出有效建议')
    dup = c.execute(
        "SELECT id FROM rules WHERE project=? AND role=? AND advice=? AND state='候选'",
        (project, role, advice),
    ).fetchone()
    if dup:
        key = dup[0]
    else:
        key = propose(c, project, role, advice)
    return dict(
        id=key,
        project=project,
        role=role,
        advice=advice,
        suggested_exception=suggested_exception,
        state='候选',
    )


def manage(args):
    import desk

    with closing(desk.db()) as c:
        setup(c)
        if args[0] == 'propose':
            print(propose(c, 'Harness', '剪辑', args[1]))
        elif args[0] == 'approve':
            approve(c, int(args[1]), args[2])
        elif args[0] == 'withdraw':
            withdraw(c, int(args[1]))
        print(active(c, 'Harness', '剪辑'))


def demo():
    with closing(sqlite3.connect(':memory:')) as c:
        setup(c)
        for project in ('绿泡泡', 'Harness'):
            for role in ('选题', '编导', '口播', '质检'):
                print(dispatch(c, project, role))
        if sys.argv[1:] == ['scope']:
            return
        a, b = [frames(OUT.parent / 'private' / name) for name in ['voice.mp4', 'short.mp4']]
        if (a, b) != (192, 185):
            raise ValueError('请使用发刊词 A、B 两段')
        key = propose(c, 'Harness', '剪辑', '短停顿先对听两个版本，保留自然换气')

        def send():
            return dispatch(c, 'Harness', '剪辑')['rules']

        pending = send()
        approve(c, key, '命令或报错还在屏幕上时先留足阅读时间')
        enabled = send()
        withdraw(c, key)
        gone = send()
        log = [json.loads(r[0]) for r in c.execute('SELECT context FROM dispatch ORDER BY id')]
        if pending or not enabled or gone or log[-2]['rules'] != enabled:
            raise ValueError('历史不符')
        (OUT / 'memory-log.json').write_text(
            json.dumps(log, indent=2, ensure_ascii=False),
            encoding='utf8',
        )
        print(a, b, [len(x) for x in (pending, enabled, gone)])


if __name__ == '__main__':
    if sys.argv[1:2] in (['propose'], ['approve'], ['withdraw'], ['list']):
        manage(sys.argv[1:])
    else:
        demo()
