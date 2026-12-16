"""09–12: local RSS inbox, persisted jobs and the Vue workbench."""
import argparse, datetime as dt, hashlib, json, os, sqlite3, time, threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field
import studio

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv('STUDIO_DATA', ROOT/'private'/'desk'))
DATA.mkdir(parents=True,exist_ok=True)
FEED='https://github.blog/feed/'
pool=ThreadPoolExecutor(max_workers=1)
app=FastAPI(docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','testserver'])

def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()

def db():
    c=sqlite3.connect(DATA/'studio.db',timeout=15,isolation_level=None)
    c.row_factory=sqlite3.Row
    return c

def setup():
    with closing(db()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,title TEXT,status TEXT DEFAULT '待选',draft TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS sources(url TEXT PRIMARY KEY,event TEXT,title TEXT);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,event TEXT,spec TEXT,state TEXT,error TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS runs(day TEXT PRIMARY KEY);
        """)
setup()

def canonical(url):
    p = urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username:
        raise ValueError('需要 HTTPS 来源')
    query = sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                   if not k.lower().startswith('utm_'))
    return urlunsplit(('https', p.netloc.lower(), p.path, urlencode(query), ''))

def parse(body):
    if len(body) > 4_000_000 or b'<!ENTITY' in body:
        raise ValueError('订阅格式异常')
    items = []
    for el in ET.fromstring(body).findall('./channel/item')[:30]:
        title = (el.findtext('title') or '').strip()
        link = (el.findtext('link') or '').strip()
        if title and link and urlsplit(link).scheme == 'https' and urlsplit(link).hostname:
            items.append(dict(title=title, url=link))
    if not items:
        raise ValueError('没有 RSS 条目')
    return items

def ingest(items):
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        n = 0
        for item in items:
            url = canonical(item['url'])
            event = item.get('event') or digest(url)[:24]
            if c.execute('SELECT 1 FROM sources WHERE url=?', (url,)).fetchone():
                continue
            c.execute('INSERT OR IGNORE INTO events(id,title) VALUES(?,?)', (event, item['title']))
            c.execute('INSERT INTO sources VALUES(?,?,?)', (url, event, item['title']))
            n += 1
        c.commit()
        return n

def sample_feed():
    return ingest([dict(title='练习 · 如何知道代码改对了', event='sample-harness', url='https://example.org/code?utm_source=rss')])

def feed(live=False):
    if not live:
        return parse(b'<rss><channel><item><title>Harness</title>'
                     b'<link>https://example.org/post?id=7&amp;utm_source=rss</link>'
                     b'</item></channel></rss>')
    r = requests.get(FEED, timeout=15)
    r.raise_for_status()
    return parse(r.content)

def collect():
    rows = feed(live=True)
    n = ingest(rows)
    print(f'收到 {len(rows)} 条，新增来源 {n} 条', flush=True)
    return rows

def due(now, fetch, hour=7):
    day = now.date().isoformat()
    with closing(db()) as c:
        if now.hour < hour or c.execute('SELECT 1 FROM runs WHERE day=?', (day,)).fetchone():
            return False
        fetch()
        c.execute('INSERT OR IGNORE INTO runs VALUES(?)', (day,))
        return True

@app.middleware('http')
async def local_only(request:Request,call_next):
    if request.method=='POST' and (request.headers.get('x-studio')!='1' or
        request.headers.get('origin',str(request.base_url).rstrip('/'))!=str(request.base_url).rstrip('/')):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail':'仅同源工作台'},status_code=403)
    return await call_next(request)

@app.get('/')
def home(): return FileResponse(ROOT/'desk.html')
@app.get('/vue.js')
def vue(): return FileResponse(os.getenv('VUE_JS',ROOT/'web/node_modules/vue/dist/vue.global.prod.js'),media_type='text/javascript')
@app.get('/inbox')
def inbox():
    with closing(db()) as c:
        return [dict(**r,links=[dict(x) for x in c.execute('SELECT url,title FROM sources WHERE event=?',(r['id'],))])
          for r in c.execute("SELECT * FROM events ORDER BY rowid DESC")]
@app.get('/presets')
def presets():
    return {p.stem:json.loads(p.read_text(encoding='utf-8-sig')) for p in (ROOT/'episodes').glob('*.json')}

class Decision(BaseModel):
    status: str
    draft: str = Field(max_length=400)

@app.post('/choose/{eid}')
def choose(eid: str, body: Decision):
    if body.status not in ('待选', '已选', '放弃'):
        raise HTTPException(400, '状态无效')
    with closing(db()) as c:
        result = c.execute('UPDATE events SET status=?,draft=? WHERE id=?',
                           (body.status, body.draft, eid))
        if not result.rowcount:
            raise HTTPException(404, '无此选题')
    return body
class Task(BaseModel):
    model_config = ConfigDict(extra='allow')
    episode:str
    title:str=Field(min_length=1,max_length=32)
    line:str=Field(min_length=1,max_length=100)
    template:str
    screen:str=''
    code:str=''

def execute(jid):
    with closing(db()) as c:
        claimed = c.execute("UPDATE jobs SET state='制作中' WHERE id=? AND state='排队'", (jid,))
        if not claimed.rowcount:
            return
        try:
            row = c.execute('SELECT spec FROM jobs WHERE id=?', (jid,)).fetchone()
            spec = json.loads(row[0])
            if spec.get('mode') == 'series':
                render_series(jid, spec)
            else:
                expected = spec.pop('_inputs', None)
                if expected != inputs_for(spec):
                    raise ValueError('排队期间素材已变化，请重新提交')
                studio.render(spec, jid)
            c.execute("UPDATE jobs SET state='完成' WHERE id=?", (jid,))
        except Exception as exc:
            c.execute("UPDATE jobs SET state='失败',error=? WHERE id=?", (str(exc)[:400], jid))

def inputs_for(job):
    video = ROOT/'private'/job['speaker']
    files = [ROOT/'index.jsx', video, video.with_suffix('.shot.json')]
    for key in ('screen', 'figure'):
        if job.get(key):
            files.append(ROOT/'private'/job[key])
    return [hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None for p in files]

def enqueue(eid, job):
    spec = json.dumps(dict(job, _inputs=inputs_for(job)), sort_keys=True, ensure_ascii=False)
    jid = digest(eid + '|' + spec)[:24]
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        saved = c.execute("SELECT draft FROM events WHERE id=? AND status='已选'", (eid,)).fetchone()
        if not saved or saved[0] != job['line']:
            raise HTTPException(409, '先保存选题和确认台词')
        fresh = c.execute("INSERT OR IGNORE INTO jobs(id,event,spec,state) VALUES(?,?,?,'排队')",
                          (jid, eid, spec)).rowcount
        if not fresh:
            fresh = c.execute("UPDATE jobs SET state='排队',error='' "
                              "WHERE id=? AND state IN ('失败','中断')", (jid,)).rowcount
        c.commit()
    if fresh:
        pool.submit(execute, jid)
    return dict(id=jid, new=bool(fresh))
@app.post('/make/{eid}')
def make(eid:str,body:Task):
    import library
    j=presets().get(body.episode)
    if not j: raise HTTPException(400,'人物不存在')
    if j['line']!=body.line: raise HTTPException(409,'新台词请先在第一课重拍，避免旧口型')
    if j['template']!=body.template: j.pop('caption',None)
    try:
        tpl = library.get_template(body.template)
        for k, v in (tpl.get('defaults') or {}).items():
            j.setdefault(k, v)
    except ValueError:
        pass
    j.update(body.model_dump(exclude={'episode'}))
    try:studio.validate(j)
    except ValueError as exc:raise HTTPException(400,str(exc))
    return enqueue(eid, j)

def editorial(c):
    table = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='rules'")
    if table.fetchone():
        import memory
        return memory.active(c,'Harness','剪辑')
    return []

def selected_plan():
    import produce
    plan = produce.load()
    with closing(db()) as c:
        row = c.execute("SELECT status,draft FROM events WHERE id='harness'").fetchone()
    if not row or row['status'] != '已选' or row['draft'] != plan.shots[0].line:
        raise HTTPException(409, '先选中 Harness 并保存与第一镜相同的台词')
    return plan

def render_series(jid, spec):
    import produce, shutil
    plan = selected_plan()
    if plan.model_dump() != spec['plan'] or produce.snapshot(plan, spec['submit']) != spec['inputs']:
        raise ValueError('制作单已变更')
    produce.run(plan, submit=spec['submit'])
    for suffix, name in [('.mp4','series.mp4'), ('.png','cover.png')]:
        shutil.copyfile(ROOT/'out'/name, ROOT/'out'/(jid+suffix))

@app.post('/series')
def series(submit: bool = False):
    import produce, uuid
    plan = selected_plan()
    spec = dict(mode='series', title=plan.title, plan=plan.model_dump(),
                submit=submit, inputs=produce.snapshot(plan, submit))
    jid = uuid.uuid4().hex[:24]
    with closing(db()) as c:
        c.execute('BEGIN IMMEDIATE')
        spec['editor'] = editorial(c)
        current = c.execute("SELECT id,spec FROM jobs WHERE event='series' "
                            "AND state IN ('排队','制作中')").fetchone()
        if current:
            if json.loads(current['spec']) != spec:
                raise HTTPException(409, '已有其他双镜任务，请完成后再提交')
            return dict(id=current['id'], new=False)
        c.execute("INSERT INTO jobs(id,event,spec,state) VALUES(?,?,?,'排队')",
                  (jid, 'series', json.dumps(spec)))
        c.commit()
    pool.submit(execute, jid)
    return dict(id=jid, new=True)
@app.get('/cover/{jid}')
def get_cover(jid:str):
    if not any(x['id']==jid and x['event']=='series' and x['state']=='完成' for x in jobs()):raise HTTPException(404)
    return FileResponse(ROOT/'out'/(jid+'.png'))

@app.get('/jobs')
def jobs():
    with closing(db()) as c:
        return [dict(r) for r in c.execute('SELECT * FROM jobs ORDER BY rowid DESC LIMIT 60')]

@app.get('/clip/{jid}')
def clip(jid:str):
    with closing(db()) as c:
        if not c.execute("SELECT id FROM jobs WHERE id=? AND state='完成'",(jid,)).fetchone():
            raise HTTPException(404)
    return FileResponse(ROOT/'out'/(jid+'.mp4'),media_type='video/mp4')

import versions
versions.install(app,db,DATA,ROOT)


class AssetIn(BaseModel):
    kind: str
    path: str
    tags: list[str] = []
    summary: str = ''


class DistillIn(BaseModel):
    project: str = 'Harness'
    role: str = '剪辑'
    note: str
    live: bool = False


class ApproveIn(BaseModel):
    exception: str


@app.get('/templates')
def list_templates_api():
    import library
    return library.list_templates()


@app.get('/assets')
def list_assets_api(q: str = '', kind: str = ''):
    import library
    with closing(db()) as c:
        library.setup_library(c)
        return library.search_assets(c, query=q, kind=kind or None)


@app.post('/assets')
def register_asset_api(item: AssetIn):
    import library
    try:
        with closing(db()) as c:
            library.setup_library(c)
            return library.register_asset(c, item.kind, item.path, tags=item.tags, summary=item.summary)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc))


@app.get('/agents/status')
def agents_status_api():
    import agent_cli
    return agent_cli.status()


@app.get('/memory/rules')
def memory_rules_api(project: str = 'Harness', role: str = '剪辑'):
    import memory
    project = memory.normalize_project(project)
    with closing(db()) as c:
        memory.setup(c)
        rows = c.execute(
            'SELECT id, project, role, advice, exception, state FROM rules WHERE project=? AND role=? ORDER BY id DESC',
            (project, role),
        )
        return [dict(r) for r in rows]


@app.post('/memory/distill')
def memory_distill_api(body: DistillIn):
    import memory
    try:
        with closing(db()) as c:
            memory.setup(c)
            return memory.distill_feedback(c, body.project, body.role, body.note, live=body.live)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post('/memory/approve/{rule_id}')
def memory_approve_api(rule_id: int, body: ApproveIn):
    import memory
    try:
        with closing(db()) as c:
            memory.setup(c)
            memory.approve(c, rule_id, body.exception)
            return {'ok': True, 'id': rule_id}
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post('/memory/withdraw/{rule_id}')
def memory_withdraw_api(rule_id: int):
    import memory
    try:
        with closing(db()) as c:
            memory.setup(c)
            memory.withdraw(c, rule_id)
            return {'ok': True, 'id': rule_id}
    except ValueError as exc:
        raise HTTPException(400, str(exc))

if __name__=='__main__':
    import uvicorn
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['feed','once','cron','daily','serve','examples','sample','outline'])
    p.add_argument('--port',type=int,default=8740)
    p.add_argument('--live',action='store_true')
    a=p.parse_args()
    if a.action=='feed':print(feed(a.live)[:2])
    if a.action=='sample':print('新增',sample_feed())
    if a.action=='outline':
        try:plan=selected_plan()
        except HTTPException as exc:raise SystemExit(exc.detail)
        target=ROOT/'out'/'outline.json'
        target.write_text(plan.model_dump_json(indent=2),encoding='utf8')
        print(target,plan.shots[0].line)
    if a.action=='once':collect()
    if a.action=='cron':print('已补采' if due(dt.datetime.now(),collect) else '今日已采或未到点')
    if a.action=='examples':
        for name,j in presets().items():
            with closing(db()) as c:
                c.execute('INSERT OR IGNORE INTO events(id,title,draft) VALUES(?,?,?)',(name,j['title'],j['line']))
    if a.action=='daily':
        while True:
            try:due(dt.datetime.now(),collect)
            except Exception as e:print('采集失败，下一分钟重试',e,flush=True)
            time.sleep(60)
    if a.action=='serve':
        with closing(db()) as c:
            c.execute("UPDATE jobs SET state='中断',error='需核实上次输出' WHERE state='制作中'")
            for r in c.execute("SELECT id FROM jobs WHERE state='排队'"):pool.submit(execute,r[0])
        import asyncio
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=a.port))
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve())

