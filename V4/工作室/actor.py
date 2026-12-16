"""Speech generation: approved local assets, H3, reusable shots. Never export the references."""
import json,os,sys,hashlib,re,shutil,threading,uuid,time,tempfile,subprocess
from pathlib import Path
import render as rr
from render import BASE,MEDIA,sha,need,probe
from perform import direct
from join import join
DATA=BASE/'工作数据'
DATA.mkdir(exist_ok=True)
ADV=BASE.parent/'进阶源码'
sys.path.insert(0,str(ADV if ADV.is_dir() else BASE.parents[1]))
def read(path):
    return json.loads(path.read_text('utf-8-sig'))
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),'utf8')
    tmp.replace(path)
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def refs():
    if os.getenv('HOST_IMAGE') and os.getenv('HOST_VOICE'):
        files=[Path(os.environ[k]) for k in ('HOST_IMAGE','HOST_VOICE')]
        need(all(f.is_file() for f in files),'本机参考文件不存在')
        return files
    path=Path(os.environ.get('FINECUT_AVATAR_CONFIG',Path.home()/'.finecut/avatar.json'))
    need(path.exists(),'未配置本机形象和声音，请导入授权素材')
    cfg=read(path)
    files=[Path(cfg[k]) for k in ['portrait','voice']]
    need([sha(f) for f in files]==cfg['hashes'],'本机形象或参考音已变化，请核对授权')
    return files
def asset(kind,k):
    if k=='host':return refs()[int(kind=='voice')]
    need(re.fullmatch('[0-9a-f]{64}',k or ''),'无效素材')
    if kind=='image' and (MEDIA/(k+'.png')).is_file():
        f=MEDIA/(k+'.png');need(sha(f)==k,'随课图片已改变');return f
    if kind=='bed' and (MEDIA/(k+'.wav')).is_file():
        f=MEDIA/(k+'.wav');need(sha(f)==k,'随课配乐已改变');return f
    base=DATA/kind
    f=next((p for p in base.glob(k+'.*') if p.suffix in ['.png','.jpg','.wav','.mp3','.m4a']),None)
    need(f and sha(f)==k,'素材已改变或找不到')
    return f
def shot_spec(s):
    ms=s.get('pauseMs',0)
    need(type(ms)==int,'停顿请填毫秒')
    v=direct(s['line'],s['beat'],s['voice'],s['acting'],s.get('pauseAfter',''),ms)
    if s.get('custom'):v['prompt']=v['prompt'].replace('the man in Picture 1','the speaker in Picture 1')
    return v
def shoot(s,image,voice):
    import providers,h3
    spec=shot_spec(s)
    h3.PROMPT=spec['prompt']
    req=dict(name='voice',line=spec['line'],image=image,voice=voice)
    provider=providers.H3Provider()
    cid=providers.job_id(provider,req)
    req['name']='v'+cid[-16:]
    folder=DATA/'shots'
    seen=(folder/(req['name']+'.mp4')).is_file()
    path=providers.run(provider,req,folder)
    need(probe(path)==158,'H3 返回片长与 158 帧设置不符')
    return path,seen
def store_media(f):
    key=sha(f);dest=MEDIA/(key+'.mp4')
    if not dest.is_file():
        tmp=dest.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        shutil.copyfile(f,tmp);tmp.replace(dest)
    need(sha(dest)==key,'本地素材损坏')
    return key
def master(paths):
    if len(paths)==1:return store_media(paths[0])
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        f=Path(tmp)/'assembled.mp4'
        join(f,paths)
        return store_media(f)

