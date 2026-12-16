"""Persist immutable review rounds, including late votes."""
from contextlib import closing
from fastapi import HTTPException
from pydantic import BaseModel
from pathlib import Path
from uuid import uuid4
import hashlib, json, shutil


class Vote(BaseModel):
    decision: str
    note: str
    at_ms: int = 0


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eligible(current, batch, path):
    return (
        current['id'] == batch['id']
        and batch['state'] == '待审'
        and path.is_file()
        and sha(path) == batch['hash']
    )


def _after_reject(c, project, note):
    import memory
    if hasattr(memory, 'distill_feedback'):
        return memory.distill_feedback(c, project, '剪辑', note, live=False)
    return None


def _init_memory(c):
    try:
        import memory
        if hasattr(memory, 'setup'):
            memory.setup(c)
    except ImportError:
        pass


def install(app, db, data, root):
    from fastapi.responses import FileResponse
    with closing(db()) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY,project TEXT,stage TEXT,hash TEXT,state TEXT);
        CREATE TABLE IF NOT EXISTS current(project TEXT PRIMARY KEY,id TEXT);
        CREATE TABLE IF NOT EXISTS markers(vote TEXT PRIMARY KEY,at_ms INTEGER);
        CREATE TABLE IF NOT EXISTS votes(id TEXT PRIMARY KEY,batch TEXT,decision TEXT,note TEXT,applied INTEGER);
        """)
        c.execute('BEGIN IMMEDIATE')
        c.execute("UPDATE batches SET project='绿泡泡' WHERE project='discount'")
        legacy = c.execute("SELECT id FROM current WHERE project='discount'").fetchone()
        if legacy:
            has_new = c.execute("SELECT id FROM current WHERE project='绿泡泡'").fetchone()
            if has_new:
                c.execute("DELETE FROM current WHERE project='discount'")
            else:
                c.execute("UPDATE current SET project='绿泡泡' WHERE project='discount'")
        c.commit()
        _init_memory(c)

    @app.get('/review')
    def page():
        return FileResponse(root / 'review.html')

    @app.get('/review/log')
    def log():
        with closing(db()) as c:
            return dict(
                current=[dict(r) for r in c.execute('SELECT b.* FROM batches b JOIN current c ON b.id=c.id')],
                votes=[dict(r) for r in c.execute('SELECT v.*,m.at_ms,b.project FROM votes v JOIN batches b ON v.batch=b.id LEFT JOIN markers m ON v.id=m.vote ORDER BY v.rowid DESC')],
            )

    @app.get('/review/opinions')
    def opinions():
        p = root / 'out/reviews.json'
        return json.loads(p.read_text(encoding='utf8')) if p.exists() else []

    @app.get('/review/file/{bid}')
    def file(bid: str):
        with closing(db()) as c:
            if not c.execute('SELECT id FROM batches WHERE id=?', (bid,)).fetchone():
                raise HTTPException(404)
        return FileResponse(data / (bid + '.mp4'), media_type='video/mp4')

    @app.post('/review/send/{version}')
    def send(version: str):
        sources = {
            'a': 'demo.mp4', 'b': 'discount-cut.mp4', 'final': 'discount-cut.mp4',
            'tech': 'series.mp4', 'revision': 'revised.mp4', 'retake': 'retake.mp4',
        }
        if version not in sources:
            raise HTTPException(400)
        project = 'Harness' if version in ('tech', 'revision', 'retake') else '绿泡泡'
        src = root / 'out' / sources[version]
        if not src.exists():
            raise HTTPException(409, '缺演示文件：' + sources[version])
        bid = uuid4().hex
        dst = data / (bid + '.mp4')
        shutil.copyfile(src, dst)
        stage_map = {'final': '终审', 'retake': '局部返工', 'revision': '台词修订'}
        stage = stage_map.get(version, '初审')
        with closing(db()) as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('INSERT INTO batches VALUES(?,?,?,?,?)', (bid, project, stage, sha(dst), '待审'))
            c.execute('INSERT OR REPLACE INTO current VALUES(?,?)', (project, bid))
            c.commit()
        return {'id': bid, 'project': project, 'stage': stage, 'source': sources[version]}

    @app.post('/review/vote/{bid}')
    def vote(bid: str, v: Vote):
        if v.decision not in ['通过', '退回'] or not v.note.strip():
            raise HTTPException(400, '需要结论和理由')
        if v.at_ms < 0:
            raise HTTPException(400, '时间点无效')
        with closing(db()) as c:
            _init_memory(c)
            c.execute('BEGIN IMMEDIATE')
            try:
                r = c.execute('SELECT * FROM batches WHERE id=?', (bid,)).fetchone()
                if not r:
                    c.rollback()
                    raise HTTPException(404)
                cur = c.execute('SELECT id FROM current WHERE project=?', (r['project'],)).fetchone()
                applied = eligible(cur, r, data / (bid + '.mp4'))
                key = uuid4().hex
                c.execute('INSERT INTO markers VALUES(?,?)', (key, v.at_ms))
                c.execute('INSERT INTO votes VALUES(?,?,?,?,?)', (key, bid, v.decision, v.note, int(applied)))
                if applied:
                    c.execute('UPDATE batches SET state=? WHERE id=?', (v.decision, bid))
                candidate = None
                if applied and v.decision == '退回' and '_after_reject' in globals():
                    candidate = _after_reject(c, r['project'], v.note)
                c.commit()
            except HTTPException:
                raise
            except Exception as exc:
                c.rollback()
                raise HTTPException(500, '投票与复盘事务已整体回滚：' + str(exc)) from exc
        return dict(applied=applied, candidate=candidate)

    # end routes
