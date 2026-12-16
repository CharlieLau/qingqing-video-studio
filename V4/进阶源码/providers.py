"""Video providers. One async-task protocol, several backends.

不管人物镜头来自云端生视频、本机 H3，还是零成本的 Mock，调用方只认三个动作：
submit 交单拿回执，poll 查状态，fetch 取成品。断网、重启、重复执行都靠 run 里的同一套规则兜住。
"""
import hashlib, json, os, subprocess, tempfile, time, uuid
from pathlib import Path
import requests

sha = lambda b: hashlib.sha256(b).hexdigest()
DONE, ACTIVE, TERMINAL = 'completed', ('queued', 'running'), ('failed', 'cancelled')


def atomic_write(path, data):
    tmp = path.with_name(f'{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.part')
    try:
        if isinstance(data, bytes):
            tmp.write_bytes(data)
        else:
            tmp.write_text(data, encoding='utf8')
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


class Provider:
    name = 'base'
    interval = 5

    def settings(self, request):
        """Everything that changes the output must appear here."""
        return {}

    def preflight(self, request):
        """Validate before locking. Optionally return a request-scoped submit callable."""
        return None

    def submit(self, cid, request):
        """Send one job. Return a JSON-safe record that contains task_ids."""
        raise NotImplementedError

    def poll(self, record):
        """Return dict(state=..., sha256=optional, error=optional)."""
        raise NotImplementedError

    def fetch(self, record, state):
        """Return the finished video bytes."""
        raise NotImplementedError


class MockProvider(Provider):
    """Zero-cost stand-in. Behaves like a slow remote service: queued -> running -> completed."""
    name = 'mock'
    interval = 0.2

    def __init__(self, folder=None):
        self.folder = Path(folder or Path(tempfile.gettempdir()) / 'studio-mock')

    def settings(self, request):
        seconds = round(min(12, max(2, len(request['line']) * 0.22)), 2)
        return dict(width=576, height=1024, fps=24, seconds=seconds)

    def submit(self, cid, request):
        self.folder.mkdir(parents=True, exist_ok=True)
        task = dict(state='queued', request=request, settings=self.settings(request))
        atomic_write(self.folder / (cid + '.json'), json.dumps(task, ensure_ascii=False))
        return dict(task_ids=[cid])

    def poll(self, record):
        path = self.folder / (record['task_ids'][0] + '.json')
        if not path.exists():
            return dict(state='uncertain', error='mock 服务里找不到这张单')
        task = json.loads(path.read_text(encoding='utf8'))
        if task['state'] == 'queued':
            task['state'] = 'running'
        elif task['state'] == 'running':
            video = path.with_suffix('.mp4')
            self.render(task, video)
            task.update(state=DONE, sha256=sha(video.read_bytes()))
        atomic_write(path, json.dumps(task, ensure_ascii=False))
        return task

    def fetch(self, record, state):
        return (self.folder / (record['task_ids'][0] + '.mp4')).read_bytes()

    @staticmethod
    def render(task, dest):
        s, req = task['settings'], task['request']
        size = f"{s['width']}x{s['height']}"
        if req.get('image'):
            picture = ['-loop', '1', '-t', str(s['seconds']), '-i', req['image']]
            fit = f"scale={s['width']}:{s['height']}:force_original_aspect_ratio=decrease,pad={s['width']}:{s['height']}:(ow-iw)/2:(oh-ih)/2,fps={s['fps']},format=yuv420p"
        else:
            picture = ['-f', 'lavfi', '-i', f"color=c=0x1f2d4d:s={size}:d={s['seconds']}:r={s['fps']}"]
            fit = 'format=yuv420p'
        tone = ['-f', 'lavfi', '-i', f"sine=frequency=330:sample_rate=48000:duration={s['seconds']}"]
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *picture, *tone, '-vf', fit, '-af', 'volume=0.05',
                        '-t', str(s['seconds']), '-c:v', 'libx264', '-c:a', 'aac', str(dest)], check=True)


class H3Provider(Provider):
    """Optional plugin for the author's local H3 Task Manager."""
    name = 'h3'

    def settings(self, request):
        import h3
        return dict(profile=h3.PROFILE, prompt=h3.PROMPT, **h3.SETTINGS)

    def preflight(self, request):
        import h3
        if not request.get('image') or not request.get('voice'):
            raise ValueError('H3 需要 --image 和 --voice')
        from functools import partial
        return partial(self.submit, client=h3.preflight())

    def submit(self, cid, request, *, client=None):
        import h3
        return h3.create(cid, Path(request['image']), Path(request['voice']), request['line'], client=client)

    def poll(self, record):
        import h3
        return h3.status(record)

    def fetch(self, record, state):
        import h3
        return h3.download(state['artifact'])


class DashScopeProvider(Provider):
    """Cloud example using DashScope's async task protocol.

    Protocol: POST with header X-DashScope-Async: enable -> output.task_id;
    GET /api/v1/tasks/{id} -> output.task_status, output.video_url.
    """
    name = 'dashscope'
    interval = 10
    base = 'https://dashscope.aliyuncs.com/api/v1'

    def __init__(self):
        self.key = os.getenv('DASHSCOPE_API_KEY') or os.getenv('LLM_API_KEY')
        self.endpoint = os.getenv('CLOUD_VIDEO_ENDPOINT', self.base + '/services/aigc/video-generation/video-synthesis')
        self.model = os.getenv('CLOUD_VIDEO_MODEL', '')

    def settings(self, request):
        return dict(endpoint=self.endpoint, model=self.model, image_url=request.get('image_url'))

    def preflight(self, request):
        self.headers()

    def headers(self):
        if not self.key or not self.model:
            raise RuntimeError('云端生视频需要 DASHSCOPE_API_KEY 和 CLOUD_VIDEO_MODEL')
        return {'Authorization': 'Bearer ' + self.key}

    def submit(self, cid, request):
        inputs = dict(prompt=request['line'])
        if request.get('image_url'):
            inputs['img_url'] = request['image_url']
        body = dict(model=self.model, input=inputs)
        r = requests.post(self.endpoint, json=body, timeout=60,
                          headers={**self.headers(), 'X-DashScope-Async': 'enable'})
        r.raise_for_status()
        return dict(task_ids=[r.json()['output']['task_id']])

    def poll(self, record):
        r = requests.get(self.base + '/tasks/' + record['task_ids'][0], headers=self.headers(), timeout=60)
        r.raise_for_status()
        out = r.json()['output']
        state = {'PENDING': 'queued', 'RUNNING': 'running', 'SUCCEEDED': DONE,
                 'FAILED': 'failed', 'CANCELED': 'cancelled'}.get(out['task_status'], 'uncertain')
        return dict(state=state, url=out.get('video_url'), error=out.get('message'))

    def fetch(self, record, state):
        r = requests.get(state['url'], timeout=120)
        r.raise_for_status()
        return r.content


def job_id(provider, request):
    files = {k: sha(Path(request[k]).read_bytes()) for k in ('image', 'voice') if request.get(k)}
    identity = [provider.name, provider.settings(request), request['line'], files]
    raw = json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()
    return 'STUDIO-' + request['name'] + '-' + sha(raw)[:16]


def run(provider, request, folder, attempts=720):
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (request['name'] + '.mp4')
    receipt = out.with_suffix('.shot.json')
    cid = job_id(provider, request)
    record_file = folder / (cid + '.json')
    if out.exists():
        meta = json.loads(receipt.read_text(encoding='utf8')) if receipt.exists() else {}
        if meta.get('cid') == cid and meta.get('sha256') == sha(out.read_bytes()):
            return out
        raise FileExistsError('先把旧视频和同名 .shot.json 一起归档，再生成新镜头')
    if record_file.exists():
        record = json.loads(record_file.read_text(encoding='utf8'))
    else:
        submit = provider.preflight(request) or provider.submit
        pending_file = folder / (cid + '.pending')
        try:
            fd = os.open(str(pending_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, 'w', encoding='utf8') as fh:
                fh.write(json.dumps(dict(cid=cid, provider=provider.name), ensure_ascii=False))
        except FileExistsError as exc:
            raise RuntimeError(
                f'任务 {cid} 正在提交或上次提交状态未知，请先核实服务端后再清理 {pending_file.name}'
            ) from exc
        if out.exists():
            pending_file.unlink(missing_ok=True)
            meta = json.loads(receipt.read_text(encoding='utf8')) if receipt.exists() else {}
            if meta.get('cid') == cid and meta.get('sha256') == sha(out.read_bytes()):
                return out
            raise FileExistsError('先把旧视频和同名 .shot.json 一起归档，再生成新镜头')
        if record_file.exists():
            pending_file.unlink(missing_ok=True)
            record = json.loads(record_file.read_text(encoding='utf8'))
        else:
            record = dict(submit(cid, request), provider=provider.name, cid=cid)
            atomic_write(record_file, json.dumps(record, ensure_ascii=False))
            pending_file.unlink(missing_ok=True)
    print(cid, record['task_ids'][0], flush=True)
    for _ in range(attempts):
        state = provider.poll(record)
        if state['state'] == DONE:
            data = provider.fetch(record, state)
            if state.get('sha256') and sha(data) != state['sha256']:
                raise ValueError('下载内容和服务端摘要对不上')
            out_lock = folder / (request['name'] + '.writing')
            try:
                lfd = os.open(str(out_lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(lfd, 'w', encoding='utf8') as lfh:
                    lfh.write(cid)
            except FileExistsError as exc:
                raise FileExistsError('同名输出正在写入，请稍后核对或先归档旧镜头') from exc
            try:
                if out.exists():
                    old_meta = json.loads(receipt.read_text(encoding='utf8')) if receipt.exists() else {}
                    if old_meta.get('cid') == cid and old_meta.get('sha256') == sha(out.read_bytes()):
                        return out
                    raise FileExistsError('同名输出已被其他台词占用，请先归档旧视频与回执')
                meta = dict(line=request['line'], sha256=sha(data), cid=cid, provider=provider.name)
                atomic_write(receipt, json.dumps(meta, ensure_ascii=False))
                atomic_write(out, data)
                return out
            finally:
                out_lock.unlink(missing_ok=True)
        if state['state'] in TERMINAL:
            record_file.replace(record_file.with_suffix('.failed.json'))
            raise RuntimeError(f"{record['task_ids'][0]} {state['state']} {state.get('error') or ''}")
        if state['state'] not in ACTIVE:
            raise RuntimeError(f"{record['task_ids'][0]} {state['state']} {state.get('error') or ''}")
        time.sleep(provider.interval)
    raise TimeoutError(record['task_ids'][0])


PROVIDERS = {'mock': MockProvider, 'h3': H3Provider, 'dashscope': DashScopeProvider}


def get(name=None):
    name = name or os.getenv('VIDEO_PROVIDER', 'mock')
    if name not in PROVIDERS:
        raise ValueError('未知的视频服务 ' + name)
    return PROVIDERS[name]()
