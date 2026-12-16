"""Pluggable Template Registry and Unified Asset Library (articles + B-roll + visuals)."""
import datetime
import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATES_DIR = ROOT / 'templates'
ASSET_KINDS = ('article', 'broll', 'screen', 'figure', 'speaker')


def list_templates(base=None):
    folder = Path(base) if base else TEMPLATES_DIR
    items = []
    if not folder.is_dir():
        return items
    for meta_file in sorted(folder.glob('*/template.json')):
        data = json.loads(meta_file.read_text(encoding='utf8'))
        if not data.get('id') or not data.get('name'):
            raise ValueError('模板配置缺少 id 或 name：' + str(meta_file))
        items.append(data)
    return items


def get_template(template_id, base=None):
    for item in list_templates(base):
        if item['id'] == template_id:
            return item
    raise ValueError('未在模板库中找到模板：' + str(template_id))


def validate_episode(job, base=None):
    """Validate an episode dict against its registered template Schema."""
    if not isinstance(job, dict) or not job.get('template'):
        raise ValueError('节目配置缺少 template 字段')
    tpl = get_template(job['template'], base=base)
    for field in tpl.get('required_fields', []):
        val = job.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"模板 {tpl['id']} 缺少必填字段 {field}")
    one_of = tpl.get('one_of_fields') or []
    if one_of and not any(isinstance(job.get(f), str) and job[f].strip() for f in one_of):
        raise ValueError(f"模板 {tpl['id']} 至少需要填写其一：{', '.join(one_of)}")
    return tpl


def setup_library(c):
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS assets(
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            path TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '[]',
            summary TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )


def _file_sha256(path):
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(p)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def register_asset(c, kind, path, tags=(), summary=''):
    """Idempotently register a media/source asset by (kind, sha256)."""
    if kind not in ASSET_KINDS:
        raise ValueError('不支持的素材类型：' + str(kind))
    p = Path(path)
    digest = _file_sha256(p)
    aid = f'{kind}-{digest[:16]}'
    clean_tags = sorted({str(t).strip() for t in tags if str(t).strip()})
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    c.execute(
        """
        INSERT INTO assets(id, kind, path, sha256, tags, summary, created_at)
        VALUES(?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            path=excluded.path,
            tags=excluded.tags,
            summary=CASE WHEN excluded.summary != '' THEN excluded.summary ELSE assets.summary END
        """,
        (aid, kind, str(p), digest, json.dumps(clean_tags, ensure_ascii=False), summary.strip(), now),
    )
    return dict(id=aid, kind=kind, path=str(p), sha256=digest, tags=clean_tags, summary=summary.strip())


def search_assets(c, query='', kind=None):
    """Search registered assets and verify on-disk SHA-256 freshness."""
    sql = 'SELECT id, kind, path, sha256, tags, summary, created_at FROM assets'
    params = []
    clauses = []
    if kind:
        clauses.append('kind=?')
        params.append(kind)
    if query.strip():
        like = f'%{query.strip()}%'
        clauses.append('(summary LIKE ? OR tags LIKE ? OR path LIKE ?)')
        params.extend([like, like, like])
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY created_at DESC, id ASC'
    rows = []
    for aid, k, p, digest, tags_json, summary, created_at in c.execute(sql, params):
        fp = Path(p)
        fresh = fp.is_file() and hashlib.sha256(fp.read_bytes()).hexdigest() == digest
        rows.append(
            dict(
                id=aid,
                kind=k,
                path=p,
                sha256=digest,
                tags=json.loads(tags_json),
                summary=summary,
                created_at=created_at,
                fresh=fresh,
            )
        )
    return rows
