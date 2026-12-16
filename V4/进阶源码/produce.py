"""06–08. Approved script -> shot cards -> cover and MP4."""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
import llm, studio

ROOT = studio.ROOT
OUT = ROOT / 'out'
OUT.mkdir(exist_ok=True)
DIRECTOR_PROMPT = (
    '你是编导。输入按顺序给出已经确认的镜头。拟不超过 14 字中文封面标题。'
    '输出对象 title, shots；每镜严格保留 id, line，另有 kind（有 figure 选 figure，'
    'product 选 screen，否则 code）、prompt（中文画面描述）。'
)

class Shot(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str = Field(pattern=r'^[a-z][a-z0-9_-]{0,39}$')
    line: str = Field(min_length=1, max_length=40)
    kind: Literal['code', 'figure', 'screen']
    prompt: str = Field(min_length=1)

class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: str = Field(min_length=1, max_length=18)
    shots: list[Shot] = Field(min_length=1, max_length=8)

    @model_validator(mode='after')
    def unique(self):
        if len({s.id for s in self.shots}) != len(self.shots):
            raise ValueError('镜号重复')
        return self

def episode(name):
    return studio.validate(json.loads((ROOT/'episodes'/(studio.episode_name(name)+'.json')).read_text(encoding='utf-8-sig')))

def check(plan, ids):
    if ids != [s.id for s in plan.shots]:
        raise ValueError('镜头数量或顺序不符')
    for shot in plan.shots:
        job = episode(shot.id)
        if job['template'] == 'product':
            kind = 'screen'
        else:
            kind = 'figure' if job.get('figure') else 'code'
        if shot.line != job['line'] or shot.kind != kind:
            raise ValueError(shot.id + ' 台词或素材类型不符')
    return plan

def direct(ids, memory_conn=None, project='Harness'):
    payload = [dict(episode(i), id=i) for i in ids]
    prompt = DIRECTOR_PROMPT
    if memory_conn is not None:
        import memory
        prompt = memory.inject_rules(memory_conn, project, '编导', prompt)
    else:
        try:
            from contextlib import closing
            import desk, memory
            if hasattr(memory, 'inject_rules'):
                with closing(desk.db()) as c:
                    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rules'").fetchone():
                        prompt = memory.inject_rules(c, project, '编导', prompt)
        except ImportError:
            pass
    plan = llm.chat_json(prompt, payload,
                         check=lambda draft: check(Plan.model_validate(draft), ids))
    (OUT / 'proposed.json').write_text(plan.model_dump_json(indent=2), encoding='utf8')
    print(plan.model_dump_json(indent=2))
    return plan

def visuals(plan):
    assets = ROOT / 'private'
    assets.mkdir(exist_ok=True)
    for shot in plan.shots:
        job = episode(shot.id)
        if shot.kind == 'figure':
            source = ROOT / 'artwork' / job['figure']
            if not source.is_file():
                raise FileNotFoundError(f'{shot.id} 缺配图 {source.name}。配图要求 {shot.prompt}')
            shutil.copyfile(source, assets / source.name)
        elif shot.kind == 'screen':
            if not (assets / job['screen']).is_file():
                raise FileNotFoundError(shot.id + ' 缺实拍')
        elif not job.get('code'):
            raise ValueError(shot.id + ' 缺代码')

def cover(title, figure='test-loop.png'):
    props = OUT / 'cover.json'
    config = {'title': title, 'figure': figure}
    props.write_text(json.dumps(config, ensure_ascii=False), encoding='utf8')
    (ROOT / 'public').mkdir(exist_ok=True)
    shutil.copyfile(ROOT / 'artwork' / figure, ROOT / 'public' / figure)
    cmd = ['node', 'node_modules/@remotion/cli/remotion-cli.js', 'still',
           'cover.jsx', 'Cover', 'out/cover.png', '--props=out/cover.json', '--overwrite']
    if os.getenv('CHROME_BIN'):
        cmd.append('--browser-executable=' + os.environ['CHROME_BIN'])
    subprocess.run(cmd, check=True, cwd=ROOT)

def join(files, dest):
    args = ['ffmpeg', '-loglevel', 'error', '-y']
    for f in files:
        args += ['-i', str(f)]
    tracks = ''.join(f'[{i}:v:0][{i}:a:0]' for i in range(len(files)))
    subprocess.run(args + ['-filter_complex', tracks + f'concat=n={len(files)}:v=1:a=1[v][a]',
        '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(dest)], check=True)

def speaker(shot, job, submit=False):
    video = ROOT / 'private' / job['speaker']
    if not video.is_file():
        if not submit:
            raise FileNotFoundError(shot.id + ' 缺人物镜头，核准后使用 --submit')
        if video.name != shot.id + '.mp4':
            raise ValueError('人物输出文件名须与镜号一致')
        provider = os.getenv('VIDEO_PROVIDER', 'mock')
        image, voice = os.getenv('HOST_IMAGE'), os.getenv('HOST_VOICE')
        if provider == 'h3' and (not image or not voice or not os.getenv('H3TM_TOKEN')):
            raise ValueError('H3 模式缺 HOST_IMAGE、HOST_VOICE 或 H3TM_TOKEN')
        cmd = [sys.executable, 'studio.py', 'speak', shot.id, '--provider', provider, '--submit']
        if image:
            cmd += ['--image', image]
        if voice:
            cmd += ['--voice', voice]
        subprocess.run(cmd, cwd=ROOT, check=True)
    receipt = video.with_suffix('.shot.json')
    if receipt.is_file():
        meta = json.loads(receipt.read_text(encoding='utf8'))
        if meta['line'] != shot.line or meta['sha256'] != hashlib.sha256(video.read_bytes()).hexdigest():
            raise ValueError('镜头已变更 ' + shot.id)
    return video

def render_shot(shot, submit=False):
    job = episode(shot.id)
    video = speaker(shot, job, submit)
    h = hashlib.sha256(json.dumps(job, sort_keys=True).encode())
    files = [video, ROOT / 'index.jsx']
    files += [ROOT / 'private' / job[k] for k in ('screen', 'figure') if job.get(k)]
    for path in files:
        h.update(path.read_bytes())
    key = 'shot-' + h.hexdigest()[:18]
    path, stamp = OUT / (key + '.mp4'), OUT / (key + '.sha256')
    if path.is_file() and stamp.is_file() and stamp.read_text() == hashlib.sha256(path.read_bytes()).hexdigest():
        return path
    studio.render(job, key)
    stamp.write_text(hashlib.sha256(path.read_bytes()).hexdigest())
    return path

def run(plan, submit=False, first=False, revision=False):
    visuals(plan)
    shots = plan.shots[:1] if first else plan.shots
    clips = []
    for shot in shots:
        path = render_shot(shot, submit)
        clips.append(path)
        print(shot.id, path, flush=True)
    if first:
        return clips
    if not revision:
        cover(plan.title)
    join(clips, OUT / ('revised.mp4' if revision else 'series.mp4'))
    timeline = [{'id': s.id, 'file': p.name, 'seconds': studio.duration(p)}
                for s, p in zip(shots, clips)]
    dest = OUT / ('revised.json' if revision else 'timeline.json')
    dest.write_text(json.dumps(timeline, indent=2))
    return clips

def snapshot(plan, submit=False):
    paths=[ROOT/'index.jsx',ROOT/'cover.jsx',ROOT/'artwork/test-loop.png']
    for shot in plan.shots:
        j=episode(shot.id)
        paths.append(ROOT/'episodes'/(shot.id+'.json'))
        for key in ('speaker','screen','figure'):
            if j.get(key):
                p = ROOT/('artwork' if key=='figure' else 'private')/j[key]
                paths.append(p)
                if key == 'speaker':
                    paths.append(p.with_suffix('.shot.json'))
    if submit:paths.extend(Path(os.environ[k]) for k in ('HOST_IMAGE','HOST_VOICE') if os.getenv(k))
    return [hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None for f in paths]

def load():
    return check(Plan.model_validate_json((ROOT/'approved.json').read_text(encoding='utf-8-sig')),['harness','loop'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['plan','assets','cover','first','build'])
    p.add_argument('--submit',action='store_true')
    a=p.parse_args()
    if a.action=='plan':direct(['harness','loop'])
    elif a.action=='assets':
        plan=load()
        visuals(plan)
        for shot in plan.shots:print(shot.id,shot.kind,'OK')
    elif a.action=='cover':cover(load().title)
    elif a.action=='first':
        plan=load()
        visuals(plan)
        print(render_shot(plan.shots[0],a.submit))
    else:run(load(),a.submit)
