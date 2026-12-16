"""H3 Task Manager adapter (optional plugin). Needs the author's local service on 127.0.0.1:4790.

Readers without H3 use MockProvider or a cloud provider in providers.py.
"""
import json, os, time, uuid
import requests

PROFILE = 'h3_ref2va_turbo8_v1'
BASE = 'http://127.0.0.1:4790/api/v1/'
SETTINGS = dict(width=576, height=1024, frames=158, fps=24, steps=8, seed=12090721, turbo=True)
PROMPT = ('「{line}」 S1 speaks the Mandarin dialogue in quotes exactly once. Match the timbre of Audio 1. '
          'Speak at a clear conversational pace with a natural pause. Keep the same face, outfit and posture '
          'as Picture 1. Gentle head motion and steady eye contact. Locked camera. End with relaxed lips. '
          'Clean synchronized speech. No titles, music or graphics.')


def session():
    token = os.getenv('H3TM_TOKEN', '').strip()
    if not token:
        raise RuntimeError('H3_UNAVAILABLE: 缺 H3TM_TOKEN')
    s = requests.Session()
    s.trust_env = False
    s.headers['Authorization'] = 'Bearer ' + token
    return s


def _field(obj, name, kind=str):
    value = obj.get(name) if isinstance(obj, dict) else None
    if not isinstance(value, kind) or (kind is str and not value.strip()) or (kind is list and not value):
        raise RuntimeError(f'H3_INVALID_RESPONSE: 缺少或无效的 {name}')
    return value.strip() if kind is str else value


def _task_id(batch):
    task_id = _field(batch, 'task_ids', list)[0]
    if not isinstance(task_id, str) or not task_id.strip():
        raise RuntimeError('H3_INVALID_RESPONSE: 无效的 task_ids')
    return task_id.strip()


def call(client, path, key=None, **kw):
    for attempt in range(6):
        try:
            r = client.request('POST' if key else 'GET', BASE + path,
                headers={'Idempotency-Key': str(uuid.uuid5(uuid.NAMESPACE_URL, key))} if key else {},
                timeout=90, allow_redirects=False, **kw)
            if 200 <= r.status_code < 300:
                try:
                    payload = r.json()
                except ValueError as exc:
                    raise RuntimeError(f'H3_INVALID_RESPONSE: {path} 非 JSON') from exc
                return _field(payload, 'data', dict)
            if r.status_code not in (502, 503, 504) or attempt == 5:
                raise RuntimeError(f'H3_HTTP_ERROR: {path} HTTP {r.status_code}')
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 5:
                raise
        time.sleep(3)


def upload(client, file, kind):
    from providers import sha
    raw = file.read_bytes()
    name = kind + file.suffix.lower()
    info = dict(kind=kind, original_name=name, size=len(raw), sha256=sha(raw))
    data = call(client, 'assets', kind + name + sha(raw),
                files={'file': (name, raw)}, data={'metadata': json.dumps(info)})
    return _field(data, 'asset_id')


def preflight():
    s = session()
    if _field(call(s, 'status'), 'paused', bool):
        raise RuntimeError('Dispatcher paused')
    if not _field(call(s, 'capabilities?workflow_profile=' + PROFILE), 'ready', bool):
        raise RuntimeError('H3_UNAVAILABLE: ' + PROFILE)
    return s


def create(cid, image, voice, line, *, client=None):
    s = client if client is not None else preflight()
    img = upload(s, image, 'image')
    audio = upload(s, voice, 'audio')
    prompt = PROMPT.format(line=line)
    from providers import sha
    task = dict(unit=cid, client_candidate_id=cid, kind='h3_video', prompt=prompt,
        prompt_sha256=sha(prompt.encode()), preparation_version='studio.1', workflow_profile=PROFILE,
        settings=SETTINGS,
        anchors=dict(mode='first_last', first_asset_id=img, last_asset_id=img),
        images=[dict(slot=1, asset_id=img, purpose='presenter')],
        audios=[dict(slot=1, asset_id=audio, character_id='host', voice_id='reference', purpose='timbre_only')],
        subjects=[dict(subject=1, character_id='host', picture_slot=1, speech_mode='spoken', speaker='S1', audio_slot=1)],
        dialogue=[dict(order=1, speaker='S1', character_id='host', text=line)], dependencies=[],
        approval=dict(authorized_by='user', authorization_note='User requested this local H3 course demonstration'))
    batch = call(s, 'batches', cid, json=dict(episode='STUDIO', label=cid, start_paused=True, tasks=[task]))
    _task_id(batch)
    _field(batch, 'batch_id')
    return batch


def status(batch):
    """Start a paused batch if needed, then report the task state."""
    s = session()
    tid = _task_id(batch)
    t = call(s, 'tasks/' + tid)
    state = _field(t, 'state').lower()
    if batch.get('paused') is True and state == 'queued':
        key = batch.get('cid') or batch.get('label') or tid
        call(s, 'batches/' + _field(batch, 'batch_id') + '/start', key + '-start',
             json=dict(expected_revision=batch.get('revision', 1), confirm_single_dispatcher=True))
    if state != 'completed':
        # Normalize the manager's in-flight states to the provider protocol.
        if state in ('preparing', 'dispatching', 'submitted', 'collecting', 'cancel_requested'):
            state = 'running'
        return dict(state=state, error=t.get('error'))
    pid = _field(_field(t, 'attempts', list)[-1], 'prompt_id')
    result = call(s, 'artifacts?prompt_id=' + pid)
    art = _field(result, 'items', list)[0]
    return dict(state='completed', sha256=_field(art, 'sha256'), artifact=_field(art, 'artifact_id'))


def download(artifact):
    r = session().get(BASE + 'artifacts/' + artifact + '/content', timeout=90)
    r.raise_for_status()
    return r.content
