"""Local, single-shot lesson runner. Keep personal assets out of Git."""
import hashlib, argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATES = {'tech': ('code',), 'product': ('screen',)}
def validate(job):
    template = job.get('template')
    if template not in TEMPLATES:
        import library
        try:
            library.validate_episode(job)
        except ValueError as exc:
            raise ValueError('未知模板：' + str(exc)) from exc
    else:
        extra = () if template == 'tech' and job.get('figure') else TEMPLATES[template]
        for key in ('topic', 'title', 'line', 'speaker', *extra):
            if not isinstance(job.get(key), str) or not job[key].strip():
                raise ValueError('缺少 ' + key)
    for k in ('speaker', 'screen', 'figure'):
        name = job.get(k)
        if not name:
            continue
        if not isinstance(name, str):
            raise ValueError('素材文件名必须是字符串 ' + k)
        allowed = ('.jpg', '.png') if k == 'figure' else ('.mp4',)
        if Path(name).name != name or '/' in name or '\\' in name or Path(name).suffix.lower() not in allowed:
            raise ValueError('素材只填写文件名 ' + k)
    return job

def speak(name, job, provider=None, image=None, voice=None):
    import providers
    if job['speaker'] != name + '.mp4':
        raise ValueError('speaker 应与任务名一致')
    request = dict(name=name, line=job['line'])
    for key, value in (('image', image), ('voice', voice)):
        if value: request[key] = str(Path(value).resolve())
    return providers.run(providers.get(provider), request, ROOT/'private')

def duration(path):
    result = subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=duration', '-of', 'csv=p=0', str(path),
    ])
    return float(result.strip().split(b',')[0])

def check_screen(job, assets, frames):
    screen = assets / job['screen']
    if not screen.is_file():
        raise FileNotFoundError(screen)
    focus = job.get('focus')
    rate = 1.0
    if focus is not None:
        if not isinstance(focus, dict):
            raise ValueError('focus 必须是对象')
        vals = [focus.get(k, d) for k, d in (('from', 0), ('to', 1), ('scale', 1), ('rate', 1))]
        if any(type(v) not in (int, float) for v in vals) or vals[0] >= vals[1] or vals[2] <= 0 or vals[3] <= 0:
            raise ValueError('focus 参数无效')
        rate = max(vals[3], 1.0)
    if round(duration(screen) * 24 / rate) < frames:
        raise ValueError('产品画面短于口播，请补足素材')
    return screen
def render(job, name):
    validate(job)
    assets, out, public = ROOT / 'private', ROOT / 'out', ROOT / 'public'
    public.mkdir(exist_ok=True)
    out.mkdir(exist_ok=True)
    files = [assets / job['speaker']]
    if job['template'] == 'tech' and job.get('figure'):
        files.append(assets / job['figure'])
    for f in files:
        if not f.is_file():
            raise FileNotFoundError(f)
    receipt = files[0].with_suffix('.shot.json')
    if receipt.exists():
        meta = json.loads(receipt.read_text(encoding='utf8'))
        if meta['line'] != job['line'] or meta['sha256'] != hashlib.sha256(files[0].read_bytes()).hexdigest():
            raise ValueError('台词或视频已变更，请核对人物镜头')
    frames = round(duration(files[0]) * 24)
    trim = job.get('trim', 0)
    if type(trim) is not int or trim < 0 or trim >= frames:
        raise ValueError('裁剪帧数无效')
    frames -= trim
    if frames < 1:
        raise ValueError('空视频')
    if job['template'] == 'product':
        files.append(check_screen(job, assets, frames))
    for f in files:
        shutil.copyfile(f, public / f.name)
    props = out / (name + '.props.json')
    props.write_text(json.dumps(dict(job, frames=frames), ensure_ascii=False), encoding='utf8')
    cmd = [
        'node', 'node_modules/@remotion/cli/remotion-cli.js', 'render', 'index.jsx',
        'Episode', str(out / (name + '.mp4')), '--props=' + str(props), '--concurrency=2', '--overwrite',
    ]
    if os.getenv('CHROME_BIN'):
        cmd.append('--browser-executable=' + os.environ['CHROME_BIN'])
    subprocess.run(cmd, cwd=ROOT, check=True)

def episode_name(name):
    import re
    if not re.fullmatch('[a-z][a-z0-9_-]{0,39}',name):
        raise argparse.ArgumentTypeError('节目名用小写字母开头，最多40个字母数字、短横线或下划线')
    return name

def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['check','speak','render'])
    p.add_argument('name',type=episode_name)
    p.add_argument('--image')
    p.add_argument('--voice')
    p.add_argument('--provider',choices=['mock','h3','dashscope'])
    p.add_argument('--submit',action='store_true')
    a=p.parse_args()
    job=validate(json.loads((ROOT/'episodes'/(a.name+'.json')).read_text(encoding='utf-8-sig')))
    if a.action=='speak':
        if not a.submit:p.error('确认台词后再加 --submit，真的交单')
        print(speak(a.name,job,a.provider,a.image,a.voice))
    elif a.action=='render': render(job,a.name)
    else: print('字段通过',job['template'],job['line'])
if __name__=='__main__':main()

