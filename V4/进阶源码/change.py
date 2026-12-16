"""Partial retake: rebuild only the target shot and reuse untouched shots."""
import argparse
import hashlib
import json
import subprocess

from produce import OUT, join


def frames(p):
    info = json.loads(
        subprocess.check_output(
            [
                'ffprobe', '-v', 'error', '-select_streams', 'v:0',
                '-show_entries', 'stream=r_frame_rate,nb_frames',
                '-of', 'json', str(p),
            ]
        )
    )['streams'][0]
    if info['r_frame_rate'] != '24/1':
        raise ValueError('本例只接受 24 fps')
    return int(info['nb_frames'])


def hold(source, target, extra):
    if extra <= 0:
        raise ValueError('停顿必须为正帧数')
    seconds = (frames(source) + extra) / 24
    subprocess.run(
        [
            'ffmpeg', '-v', 'error', '-y', '-i', str(source),
            '-vf', f'tpad=stop={extra}:stop_mode=clone',
            '-af', f'apad,atrim=end={seconds}',
            '-c:v', 'libx264', '-c:a', 'aac', str(target),
        ],
        check=True,
    )


def _digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _after_retake(report):
    from contextlib import closing
    import desk, memory

    if not hasattr(memory, 'distill_feedback'):
        return None
    with closing(desk.db()) as c:
        memory.setup(c)
        return memory.distill_feedback(
            c,
            'Harness',
            '剪辑',
            f"局部返工 {report['target']} 增加 {report['new'] - report['old']} 帧停顿，未改动镜头复用",
            change_report=report,
            live=False,
        )


def change(target_id=None, extra=12):
    rows = json.loads((OUT / 'timeline.json').read_text(encoding='utf8'))
    if len(rows) < 2:
        raise ValueError('时间线至少需要两个镜头才能演示局部返工')
    target_id = target_id or rows[0]['id']
    if not any(r['id'] == target_id for r in rows):
        raise ValueError('时间线中未找到目标镜头：' + target_id)

    paths = [OUT / r['file'] for r in rows]
    for p in paths:
        if _digest(p) != p.with_suffix('.sha256').read_text(encoding='utf8').strip():
            raise ValueError('缓存损坏：' + p.name)

    before = {r['id']: _digest(OUT / r['file']) for r in rows}
    target_idx = next(i for i, r in enumerate(rows) if r['id'] == target_id)
    target_path = paths[target_idx]
    old_frames = frames(target_path)

    rebuilt = OUT / f'{target_id}-hold.mp4'
    hold(target_path, rebuilt, extra)

    new_list = list(paths)
    new_list[target_idx] = rebuilt
    dest = OUT / 'retake.mp4'
    join(new_list, dest)

    reused_paths = [p for i, p in enumerate(paths) if i != target_idx]
    reused_ids = [r['id'] for i, r in enumerate(rows) if i != target_idx]
    expected_total = old_frames + extra + sum(frames(p) for p in reused_paths)
    if (
        frames(rebuilt) != old_frames + extra
        or any(_digest(OUT / rows[i]['file']) != before[rows[i]['id']] for i in range(len(rows)) if i != target_idx)
        or frames(dest) != expected_total
    ):
        raise ValueError('返工帧数或复用失败')

    report = dict(
        target=target_id,
        old=old_frames,
        new=old_frames + extra,
        reused=reused_paths[0].name if len(reused_paths) == 1 else [p.name for p in reused_paths],
        reused_ids=reused_ids,
        total=frames(dest),
        inputs={
            target_id: [target_path.name, f'hold {extra} frames'],
            'reused': [p.name for p in reused_paths],
            'render': [p.name for p in new_list],
            'cover': ['approved.json:title', 'cover.jsx'],
            'speaker': ['episode:line', 'reference image', 'reference voice', 'video provider'],
        },
    )
    if '_after_retake' in globals():
        try:
            report['candidate'] = _after_retake(report)
        except Exception as exc:
            report['candidate'] = None
            report['candidate_error'] = str(exc)
    (OUT / 'changes.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', default=None)
    parser.add_argument('--extra', type=int, default=12)
    args = parser.parse_args()
    change(target_id=args.target, extra=args.extra)
