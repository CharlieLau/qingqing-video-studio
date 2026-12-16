"""B-roll cutting, VLM indexing, Tool Calling search, and JianYing draft export.

Source time is in seconds. Timeline positions use integer 24 fps frames.
"""
import argparse
import hashlib
import json
import re
import subprocess
import uuid
from pathlib import Path

import llm
from studio import ROOT, duration

P = ROOT / 'private'
OUT = ROOT / 'out'
OUT.mkdir(exist_ok=True)
FPS = 24

DEMO_FOOTAGE = P / 'fixtures' / 'bargain-demo.mp4'
TECH_BROLL = P / 'fixtures' / 'tech-broll.mp4'

DEFAULT_LABELS = [
    ('question', 2, 3, '手机输入框询问八折'),
    ('reminder', 7, 10, '红色一线折扣权限提示'),
    ('reply', 12, 13, '界面回复建议'),
]

UNPROVABLE_CLAIMS = ('拦截', '批准', '审批', '老板', '发送', '阻止', '封禁')


def cues():
    def seconds(ts):
        h, m, s = ts.replace(',', '.').split(':')
        return 3600 * int(h) + 60 * int(m) + float(s)

    blocks = re.split(
        r'\n\s*\n',
        (ROOT / 'cue.srt').read_text(encoding='utf-8-sig').strip(),
    )
    for block in blocks:
        _, times, *text = block.splitlines()
        start, end = map(seconds, times.split(' --> '))
        if not 0 <= start < end:
            raise ValueError(times)
        yield start, end, ''.join(text)


def _extract_frame(video, at_sec, dest):
    subprocess.run(
        [
            'ffmpeg', '-v', 'error', '-y', '-ss', str(at_sec),
            '-i', str(video), '-frames:v', '1', '-vf', 'scale=480:-2', str(dest),
        ],
        check=True,
    )


def _describe_frame_with_vlm(snap, action):
    system = (
        '你是实拍素材打标助手，只把图中画面与文字当资料，不要编造看不到的步骤。'
        '返回 JSON 对象 {"reason": "不超过24字中文描述"}。'
    )

    def check(data):
        if not isinstance(data, dict) or not isinstance(data.get('reason'), str):
            raise ValueError('reason 必须是字符串')
        text = data['reason'].strip()
        if not 0 < len(text) <= 24:
            raise ValueError('reason 长度需在 1 到 24 字之间')
        return text

    return llm.chat_json(
        system,
        {'action': action, 'task': '描述截图中与该动作最相关的画面'},
        check=check,
        kind='vision',
        images=[snap],
    )


def _resolve_footage(source='auto'):
    real_path = P / 'bargain.mp4'
    demo_path = P / 'fixtures' / 'bargain-demo.mp4'
    if source == 'real':
        if not real_path.is_file():
            raise FileNotFoundError('未找到真实录屏 private/bargain.mp4，如无原片请改用 --demo')
        return real_path, 'bargain.mp4', 'real'
    if source == 'demo':
        if not demo_path.is_file():
            raise FileNotFoundError('未找到演示样例，请先执行 python edit.py demo-footage')
        return demo_path, 'fixtures/bargain-demo.mp4', 'demo'
    if real_path.is_file():
        return real_path, 'bargain.mp4', 'real'
    if demo_path.is_file():
        return demo_path, 'fixtures/bargain-demo.mp4', 'demo'
    raise FileNotFoundError('未找到实拍或演示录屏，请放置 private/bargain.mp4 或执行 python edit.py demo-footage')


def index(live=False, source='auto'):
    f, rel_file, source_kind = _resolve_footage(source)
    length = duration(f)
    digest = hashlib.sha256(f.read_bytes()).hexdigest()
    rows = []
    for action, a, b, default_reason in DEFAULT_LABELS:
        if not 0 <= a < b <= length:
            raise ValueError(action + ' 标注越界')
        snap = OUT / (action + '.jpg')
        _extract_frame(f, (a + b) / 2, snap)
        reason = _describe_frame_with_vlm(snap, action) if live else default_reason
        rows.append(
            dict(
                sha256=digest,
                action=action,
                file=rel_file,
                source_kind=source_kind,
                start=a,
                end=b,
                reason=reason,
                frame=snap.name,
            )
        )
    (OUT / 'shots.json').write_text(
        json.dumps(rows, ensure_ascii=False, indent=2),
        encoding='utf8',
    )
    return rows


def find(action, rows=None):
    if rows is None:
        rows = json.loads((OUT / 'shots.json').read_text(encoding='utf8'))
    hit = next(
        (r for r in rows if r['action'] == action and (P / r['file']).is_file()),
        None,
    )
    if hit is None:
        return dict(action=action, error='缺素材')
    if hit.get('sha256') != hashlib.sha256((P / hit['file']).read_bytes()).hexdigest():
        raise ValueError('素材或索引已变化，重新执行 python edit.py index')
    return hit


def interval(hit, frames):
    if hit.get('error'):
        raise ValueError(hit['error'])
    if frames <= 0 or hit['start'] + frames / FPS > hit['end']:
        raise ValueError('已确认区间不足两秒或请求无效')
    return hit['file'], hit['start']


def make_demo_footage(dest=None, force=False):
    """Generate a deterministic 15s offline fixture into private/fixtures/bargain-demo.mp4.

    Never overwrites private/bargain.mp4.
    """
    target = Path(dest) if dest else P / 'fixtures' / 'bargain-demo.mp4'
    if target.resolve() == (P / 'bargain.mp4').resolve():
        raise ValueError('禁止覆盖真实录屏 private/bargain.mp4，请使用独立 fixtures 路径')
    if target.exists() and not force:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    graph = (
        "color=c=0x1d4ed8:s=720x1280:d=5:r=24[c1];"
        "color=c=0xb91c1c:s=720x1280:d=6:r=24[c2];"
        "color=c=0x15803d:s=720x1280:d=4:r=24[c3];"
        "[c1][c2][c3]concat=n=3:v=1:a=0[v]"
    )
    subprocess.run(
        [
            'ffmpeg', '-v', 'error', '-y',
            '-filter_complex', graph, '-map', '[v]',
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(target),
        ],
        check=True,
    )
    return target


def make_clean_broll(dest=None):
    """Generate a clean 6s subtitle-free technical B-roll clip for Part 1 demos."""
    target = Path(dest) if dest else P / 'fixtures' / 'tech-broll.mp4'
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    graph = (
        "color=c=0x132544:s=720x1280:d=3:r=24[a];"
        "color=c=0x214ebe:s=720x1280:d=3:r=24[b];"
        "[a][b]concat=n=2:v=1:a=0[v]"
    )
    subprocess.run(
        [
            'ffmpeg', '-v', 'error', '-y',
            '-filter_complex', graph, '-map', '[v]',
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(target),
        ],
        check=True,
    )
    return target


def agent_find(goal, rows=None, frames=48, live=False, persist=True):
    """Use a Tool Calling loop to locate a verified B-roll segment for a goal."""
    catalog = rows if rows is not None else json.loads((OUT / 'shots.json').read_text(encoding='utf8'))

    def tool_list_shots():
        return [
            {k: r[k] for k in ('action', 'file', 'start', 'end', 'reason') if k in r}
            for r in catalog
        ]

    def tool_pick_interval(action, frames=frames):
        action = str(action).strip()
        need = int(frames)
        hit = find(action, catalog)
        if hit.get('error'):
            return hit
        try:
            footage, src = interval(hit, need)
            return dict(action=action, file=footage, start=src, end=hit['end'], sha256=hit.get('sha256', ''), frames=need, ok=True)
        except ValueError as err:
            return dict(action=action, error=str(err))

    def _save_selection(res):
        if persist:
            OUT.mkdir(exist_ok=True)
            (OUT / 'selected-shot.json').write_text(
                json.dumps(res, ensure_ascii=False, indent=2),
                encoding='utf8',
            )
        return res

    if not live:
        goal_text = str(goal or '').strip().lower()
        for bad in UNPROVABLE_CLAIMS:
            if bad in goal_text:
                raise ValueError(f'缺素材：目标包含未在实拍中证明的动作「{bad}」，不能用提醒画面顶替')
        scored = []
        for row in catalog:
            action_name = str(row.get('action', '')).lower()
            reason = str(row.get('reason', ''))
            tokens = [
                t for t in ('红字', '折扣', '权限', '提醒', '八折', '询问', '输入框', '回复', '建议', action_name)
                if (t and t in reason.lower()) or t == action_name
            ]
            hits = sum(1 for t in tokens if t in goal_text)
            if hits:
                scored.append((hits, row['action']))
        if not scored:
            raise ValueError('缺素材：索引中没有与目标匹配的镜头')
        scored.sort(reverse=True)
        best_action = scored[0][1]
        picked = tool_pick_interval(best_action, frames)
        if picked.get('ok'):
            return _save_selection(dict(
                source='本地工具直调',
                goal=goal,
                action=best_action,
                file=picked['file'],
                start=picked['start'],
                end=picked['end'],
                sha256=picked['sha256'],
                frames=picked['frames'],
                trace=['list_shots', 'pick_interval'],
            ))
        raise ValueError(picked.get('error', '未找到可用镜头'))

    tools = {
        'list_shots': (
            '列出已建立索引的实拍素材片段和描述',
            {'type': 'object', 'properties': {}},
            tool_list_shots,
        ),
        'pick_interval': (
            '按 action 校验素材指纹和时长边界，返回可用起止秒数',
            {
                'type': 'object',
                'properties': {
                    'action': {'type': 'string'},
                    'frames': {'type': 'integer'},
                },
                'required': ['action'],
            },
            tool_pick_interval,
        ),
    }
    messages = [
        {
            'role': 'system',
            'content': '你是剪辑助理，只能使用工具返回的实拍索引，禁止凭空捏造时间点，也禁止把“提醒”当成“拦截”或“审批”。核验通过后只回复 JSON：{"action":"...","reason":"..."}。',
        },
        {
            'role': 'user',
            'content': (
                f'目标：{goal}。需要至少 {frames} 帧（{frames / FPS:.1f} 秒）的实拍镜头。'
                '请先调用 list_shots 查看索引，再调用 pick_interval 核验目标 action。'
            ),
        },
    ]
    answer, trace = llm.run_agent_loop(messages, tools, max_steps=4)
    data = json.loads(answer)
    action = str(data.get('action', '')).strip()
    hit = find(action, catalog)
    footage, src = interval(hit, frames)
    return _save_selection(dict(
        source='云端 Tool Calling',
        goal=goal,
        action=action,
        file=footage,
        start=src,
        end=hit['end'],
        sha256=hit.get('sha256', ''),
        frames=frames,
        reason=str(data.get('reason', '')).strip(),
        trace=[step['tool'] for step in trace],
    ))


def _resolve_base(j):
    return (OUT if j.get('base_dir') == 'out' else P) / j['base']


def fingerprints(j):
    return {
        'base': hashlib.sha256(_resolve_base(j).read_bytes()).hexdigest(),
        'insert': hashlib.sha256((P / j['insert']).read_bytes()).hexdigest(),
    }


def make_list(scene, hit=None, insert=None):
    base_dir = 'private'
    if scene == 'window':
        start = round(next(a for a, b, t in cues() if '守着' in t) * FPS)
        footage = insert or 'window.mp4'
        src = 9
        total = 192
        base = 'voice.mp4'
    elif scene == 'discount':
        picked = hit
        if picked is None:
            sel_path = OUT / 'selected-shot.json'
            if sel_path.is_file():
                saved = json.loads(sel_path.read_text(encoding='utf8'))
                if saved.get('action'):
                    picked = find(saved['action'])
        if picked is None:
            picked = find('reminder')
        start = 8 * FPS
        footage, src = interval(picked, 48)
        total = 264
        base = 'product.mp4'
    else:
        # Generic rendered episode from out/<scene>.mp4 (e.g. harness, mcp)
        base_dir = 'out'
        base = scene + '.mp4'
        base_path = OUT / base
        if not base_path.is_file():
            raise FileNotFoundError(f'请先执行 python studio.py render {scene} 生成底片')
        total = round(duration(base_path) * FPS)
        if total < 48:
            raise ValueError('底片不足两秒，无法切入 B-roll')
        # Split the spare frames evenly, including clips only just over two seconds.
        start = (total - 48) // 2
        if insert:
            footage = insert
            src = 0 if duration(P / footage) < 11 else 9
        else:
            make_clean_broll()
            footage = 'fixtures/tech-broll.mp4'
            src = 1
    data = dict(base=base, base_dir=base_dir, total=total, insert=footage, src=src, start=start, frames=48)
    base_path = _resolve_base(data)
    base_frames = round(duration(base_path) * FPS)
    insert_frames = round(duration(P / footage) * FPS)
    if start + 48 > total or base_frames < total or insert_frames < round(src * FPS) + 48:
        raise ValueError('片段越界')
    data['inputs'] = fingerprints(data)
    (OUT / (scene + '.json')).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')
    return data


def preview(j, dest):
    a, n = j['start'], j['frames']
    filters = 'scale=720:1280,fps=24,setsar=1'
    graph = (
        f"[0:v]{filters},tpad=stop_mode=clone:stop=1[base];"
        f"[1:v]{filters},trim=end_frame={n},setpts=PTS-STARTPTS+{a}/24/TB[cut];"
        f"[base][cut]overlay=eof_action=pass:enable='between(n,{a},{a + n - 1})'[v]"
    )
    subprocess.run(
        [
            'ffmpeg', '-v', 'error', '-y',
            '-i', str(_resolve_base(j)),
            '-ss', str(j['src']), '-i', str(P / j['insert']),
            '-filter_complex', graph,
            '-map', '[v]', '-map', '0:a:0',
            '-t', str(j['total'] / FPS),
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
            str(dest),
        ],
        check=True,
    )


def tracks(j):
    def us(frames):
        return round(frames * 1_000_000 / FPS)

    return [
        ('口播', j['base'], 0, 0, us(j['total']), 1),
        ('插入', j['insert'], round(j['src'] * 1_000_000), us(j['start']), us(j['frames']), 0),
    ]


def draft(j, scene):
    if fingerprints(j) != j.get('inputs'):
        raise ValueError('素材已变化，请重做预览')
    import pyJianYingDraft as jy

    parent = OUT / 'drafts'
    parent.mkdir(exist_ok=True)
    tag = scene + '-' + uuid.uuid4().hex[:8]
    script = jy.DraftFolder(str(parent)).create_draft(
        tag, 720, 1280, fps=FPS, allow_replace=False
    )
    for i, (name, file, src, start, n, volume) in enumerate(tracks(j)):
        script.add_track(jy.TrackType.video, name, relative_index=i)
        media_path = _resolve_base(j) if i == 0 else (P / file)
        mat = jy.VideoMaterial(str(media_path))
        clip = jy.VideoSegment(
            mat,
            jy.Timerange(start, n),
            source_timerange=jy.Timerange(src, n),
            volume=volume,
        )
        script.add_segment(clip, name)
    script.save()
    verify(parent / tag, j)
    print('verified', parent / tag)


def verify(folder, j):
    data = json.loads((folder / 'draft_content.json').read_text(encoding='utf8'))
    video_tracks = [t for t in data['tracks'] if t['type'] == 'video']
    if len(video_tracks) != 2 or any(len(t['segments']) != 1 for t in video_tracks):
        raise ValueError('预期两条视频轨且每轨一个片段')
    cuts = [t['segments'][0] for t in video_tracks]
    mat_paths = {m['id']: Path(m['path']).resolve() for m in data.get('materials', {}).get('videos', [])}
    expected_paths = [_resolve_base(j).resolve(), (P / j['insert']).resolve()]
    for cut, exp_path, (name, _, src, start, n, vol) in zip(cuts, expected_paths, tracks(j)):
        if mat_paths and mat_paths.get(cut['material_id']) != exp_path:
            raise ValueError(name + ' 素材路径不符')
        for key, at in [('source_timerange', src), ('target_timerange', start)]:
            if cut[key]['start'] != at or cut[key]['duration'] != n:
                raise ValueError(name + ' 时间不符 ' + key)
        if cut['volume'] != vol:
            raise ValueError(name + ' 音量不符')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['demo-footage', 'index', 'find', 'agent-find', 'preview', 'draft'])
    p.add_argument('target', nargs='?', default='window')
    p.add_argument('--live', action='store_true')
    p.add_argument('--demo', action='store_true')
    p.add_argument('--real', action='store_true')
    p.add_argument('--force', action='store_true')
    p.add_argument('--insert', default=None)
    args = p.parse_args()
    if args.action == 'demo-footage':
        print('generated', make_demo_footage(force=args.force))
    elif args.action == 'index':
        src = 'demo' if args.demo else ('real' if args.real else 'auto')
        print(json.dumps(index(live=args.live, source=src), ensure_ascii=False, indent=2))
    elif args.action == 'find':
        print(json.dumps(find(args.target), ensure_ascii=False, indent=2))
    elif args.action == 'agent-find':
        print(json.dumps(agent_find(args.target, live=args.live), ensure_ascii=False, indent=2))
    elif args.action == 'preview':
        preview(make_list(args.target, insert=args.insert), OUT / (args.target + '-cut.mp4'))
    else:
        draft(json.loads((OUT / (args.target + '.json')).read_text(encoding='utf8')), args.target)
