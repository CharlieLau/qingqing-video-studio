"""End-to-end regression replay in an isolated temporary database."""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
from contextlib import closing

import memory
import produce
import versions
from produce import OUT, ROOT


def receipts(plan, local=True):
    rows = []
    for shot in plan.shots:
        p = ROOT / 'private' / produce.episode(shot.id)['speaker']
        if local:
            rows.append(dict(id=shot.id, task=versions.sha(p)))
            continue
        meta = p.with_suffix('.shot.json')
        if not meta.exists():
            raise ValueError('缺视频任务回执 ' + shot.id)
        data = json.loads(meta.read_text(encoding='utf8'))
        record = p.parent / (data['cid'] + '.json')
        task = json.loads(record.read_text(encoding='utf8'))['task_ids'][0]
        if data['sha256'] != versions.sha(p) or data['line'] != shot.line:
            raise ValueError('旧镜头不符')
        rows.append(dict(id=shot.id, task=task))
    return rows


def retake(plan):
    revised = plan.model_copy(deep=True)
    last = revised.shots[-1]
    last.id = 'loop_v2'
    last.line = produce.episode(last.id)['line']
    return produce.check(revised, ['harness', 'loop_v2'])


def mark(path):
    return dict(file=path.name, modified=path.stat().st_mtime_ns, sha256=versions.sha(path))


def replay(local=True):
    import desk
    from fastapi.testclient import TestClient

    plan = produce.load()
    day = datetime.datetime(2026, 12, 14, 7)

    def sample():
        desk.ingest([dict(title='Harness', event='harness', url='https://example.org/harness')])

    if not desk.due(day, fetch=sample) or desk.due(day, fetch=sample):
        raise ValueError('采集次数异常')
    event = desk.inbox()[0]
    desk.choose(event['id'], desk.Decision(status='已选', draft=plan.shots[0].line))
    plan = desk.selected_plan()
    with closing(desk.db()) as c:
        memory.setup(c)
        ctx = memory.dispatch(c, event['title'], '编导')
        if any(produce.episode(s.id)['template'] != ctx['template'] for s in plan.shots):
            raise ValueError('模板不匹配')
        key = memory.propose(c, event['title'], '剪辑', '检查画面停留时间')
        memory.approve(c, key, '有报错时先让读者看完')
        notes = memory.dispatch(c, event['title'], '剪辑')

    first_cmd = "import produce, json; p = produce.run(produce.load(), first=True)[0]; print(json.dumps(p.name))"
    raw = subprocess.check_output([sys.executable, '-c', first_cmd], cwd=ROOT)
    shot = OUT / json.loads(raw.splitlines()[-1])
    cache = mark(shot)
    ids = receipts(plan, local)
    clips = produce.run(plan)
    resumed = mark(clips[0])
    if resumed != cache:
        raise ValueError('恢复时重复渲染')

    with TestClient(desk.app, headers={'X-Studio': '1'}) as client:
        def post(path, data=None):
            r = client.post('/review/' + path, json=data)
            r.raise_for_status()
            return r.json()

        first = post('send/tech')['id']
        if not post(
            'vote/' + first,
            dict(
                decision='退回',
                note='第二句要点明改完再测',
                at_ms=round(produce.studio.duration(clips[0]) * 1000),
            ),
        )['applied']:
            raise ValueError('退回失败')
        revised = retake(plan)
        updated = receipts(revised, local)
        if ids[0] != updated[0] or ids[1]['task'] == updated[1]['task']:
            raise ValueError('任务或素材未按要求替换')
        files = produce.run(revised, revision=True)
        if files[0] != clips[0] or cache != mark(files[0]) or files[1] == clips[1]:
            raise ValueError('复用不符')
        second = post('send/revision')['id']
        late = post('vote/' + first, dict(decision='通过', note='旧意见'))
        log = client.get('/review/log').json()
        if late['applied'] or log['current'][0]['id'] != second or log['current'][0]['state'] != '待审':
            raise ValueError('误放行')

    report = dict(
        original=ids,
        revision=updated,
        template=ctx,
        editor=notes,
        review=log,
        identity='sha256' if local else 'provider',
        before=cache,
        resumed=resumed,
        after=mark(files[0]),
        reused_first=True,
    )
    (OUT / 'replay.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print('OK: Harness / tech / first shot reused / revision pending')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as td:
        os.environ['STUDIO_DATA'] = td
        parser = argparse.ArgumentParser()
        parser.add_argument('--local', action='store_true')
        parser.add_argument('--provider-receipt', action='store_true')
        args = parser.parse_args()
        replay(local=not args.provider_receipt)
