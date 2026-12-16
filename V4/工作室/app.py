from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import json,secrets,shutil,webbrowser,sys,tempfile,threading,os
from render import BASE, MEDIA, OUT, need, sha, probe, file, render, load, reopen
token=secrets.token_hex(20)
# Browser storage is scoped to the origin, which may be reused by another copy.
workspace_key=hashlib.sha256(os.path.normcase(str(BASE.resolve())).encode('utf8')).hexdigest()[:24]
lock=threading.Lock()
def info(k):
    f=file(k)
    return dict(key=k,sourceHash=sha(f),frames=probe(f))
def catalog():
    items=[]
    for path in sorted(OUT.glob('*/制作单.json'),reverse=True):
        try:
            r=load(path.parent.name)
            items.append(dict(agent=bool(r['project'].get('projectId')),id=path.parent.name,title=r['project']['title'],style=r['project']['style'],music=r['project']['music']))
        except (ValueError,KeyError,OSError):continue
    return items
class Api(BaseHTTPRequestHandler):
    def send(self,data,mime='application/json',code=200):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
        self.end_headers();self.wfile.write(data)
    def video(self,f):
        size=f.stat().st_size; start=0;end=size-1
        r=self.headers.get('Range')
        if r:
            a,b=r.removeprefix('bytes=').split('-')
            start=int(a);end=min(end,int(b)) if b else end
            need(0<=start<=end,'错误的播放范围')
        self.send_response(206 if r else 200)
        if r:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Accept-Ranges','bytes');self.send_header('Content-Type','video/mp4')
        left=end-start+1
        self.send_header('Content-Length',str(left));self.end_headers()
        with f.open('rb') as fd:
            fd.seek(start)
            while left:
                buf=fd.read(min(left,256*1024))
                if not buf:break
                self.wfile.write(buf);left-=len(buf)
    def route(self):
        need(self.headers.get('Host')==self.server.server_address[0]+':'+str(self.server.server_port),'本机地址无效')
        path=urlsplit(self.path).path
        if self.command=='GET' and path=='/story':
            return self.send((BASE/'story.html').read_text('utf-8-sig').replace('@@KEY@@',token).replace('@@WORKSPACE@@',workspace_key).encode(),'text/html; charset=utf-8')
        if self.command=='GET' and path in ('/','/edit'):
            if path=='/' and (BASE/'agent.html').exists():return self.send((BASE/'agent.html').read_text('utf8').replace('@@KEY@@',token).replace('@@WORKSPACE@@',workspace_key).encode(),'text/html; charset=utf-8')
            return self.send((BASE/'studio.html').read_text(encoding='utf8').replace('@@KEY@@',token).replace('@@WORKSPACE@@',workspace_key).encode(),'text/html; charset=utf-8')
        prefix='/'+token+'/'
        need(path.startswith(prefix),'请从工作台首页打开')
        action=path[len(prefix):]
        if self.command=='GET':
            if action.startswith('file/'):
                import actor
                kind,k=action[5:].split('/')
                need(kind in ['voice','image','bed'],'类型无效')
                f=actor.asset(kind,k)
                return self.send(f.read_bytes(),{'.wav':'audio/wav','.mp3':'audio/mpeg','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg'}.get(f.suffix.lower(),'application/octet-stream'))
            if action.startswith('result/'):
                _,v,ext=action.split('/')
                r=load(v)
                if ext=='vtt':
                    import story
                    track=OUT/v/'字幕.vtt'
                    return self.send(track.read_bytes() if track.exists() else story.webvtt(r['subtitles']).encode('utf8'),'text/vtt;charset=utf-8')
                name,mime={'mp4':('成片.mp4','video/mp4'),'srt':('字幕.srt','text/plain;charset=utf-8'),'json':('制作单.json','application/json')}[ext]
                return self.send((OUT/v/name).read_bytes(),mime)
            if action=='init':
                takes=json.loads((MEDIA/'takes.json').read_text(encoding='utf8'))
                return self.send(dict(takes=[dict(**info(k),**v) for k,v in takes.items()],items=catalog()))
            cmd,k=action.split('/')
            if cmd=='src':return self.video(file(k))
            if cmd=='play':
                load(k);return self.video(OUT/k/'成片.mp4')
            if cmd=='load':return self.send(reopen(k))
            raise ValueError('此版本不可用')
        need(self.headers.get('X-Studio')==token,'请求来源无效')
        size=int(self.headers['Content-Length'])
        if action.startswith('story/'):
            import story
            return story.route(self,action[6:],size,lock)
        if action.startswith('upload/'):
            import agent_api
            need(0<size<=36*1024**2,'请上传 36 MiB 以内的参考素材')
            return self.send(agent_api.upload(action.split('/')[1],self.rfile.read(size)))
        if action in ['clip','screen']:
            need(0<size<=240*1024**2,'请使用 240 MB 以内的视频')
            with tempfile.TemporaryDirectory(dir=MEDIA) as td:
                f=Path(td)/'clip.mp4'
                with f.open('wb') as fd:
                    while size:
                        part=self.rfile.read(min(size,1024**2));need(part,'文件未传完')
                        fd.write(part);size-=len(part)
                with f.open('rb') as fd:prefix=fd.read(32)
                need(b'ftyp' in prefix,'请选择 MP4 文件')
                n=probe(f,action=='screen');k=sha(f);dest=MEDIA/(k+'.mp4')
                if not dest.exists():f.rename(dest)
                need(sha(dest)==k,'同名素材损坏，请检查 media')
                return self.send(dict(key=k,sourceHash=k,frames=n))
        need(size<=65536,'配置过大');p=json.loads(self.rfile.read(size))
        if action.startswith('promo/'):
            import promo
            if action=='promo/list':return self.send(promo.choices())
            if action=='promo/history':
                return self.send([x for x in catalog() if x['agent'] and load(x['id'])['project'].get('projectId')=='promo'])
            if action=='promo/load':
                data=load(p['id'])
                need(data['project'].get('projectId')=='promo','请选择宣传片版本')
                need(data['template']==promo.choices()[data['project']['kind']],'模板已经变化，请新建')
                need(sha(promo.STORE/data['template']['plate'])==data['hashes']['plate'],'动效文件发生变化')
                for i,s in enumerate(data['project']['slots'],1):need(sha(file(s['key']))==data['hashes']['slot'+str(i)],'片段已变化')
                return self.send(data['project'])
            if action=='promo/render':
                need(lock.acquire(False),'正在导出，稍后再试')
                try:return self.send(promo.compile_trailer(p))
                finally:lock.release()
        if action.startswith('agent/'):
            import agent_api
            return self.send(agent_api.action(action.split('/')[1],p))
        if action=='open':
            load(p);os.startfile(str(OUT/p));return self.send(True)
        if action=='render':
            need(lock.acquire(False),'正在导出，稍后再试')
            try:r=render(p)
            finally:lock.release()
            return self.send(dict(id=r['version'],frames=r['frames'],items=catalog()))
        raise ValueError('请求无效')
    def do_GET(self):
        try:self.route()
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        except Exception as e:
            try:self.send(dict(error=str(e)),code=400)
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
    do_POST=do_GET
    def log_message(self,*args):pass
def claim_workspace():
    # Byte zero stays locked for the server lifetime. The port follows it.
    import msvcrt,time
    root=BASE/'工作数据'
    root.mkdir(exist_ok=True)
    f=(root/'.instance').open('a+b',buffering=0)
    f.seek(0)
    try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        for _ in range(30):
            f.seek(1)
            value=f.read(10).strip()
            if value.isdigit() and 0<int(value)<65536:
                url='http://127.0.0.1:'+str(int(value))
                print(url,' 已有同目录工作台，复用原窗口',flush=True)
                if '--no-browser' not in sys.argv:webbrowser.open(url)
                sys.exit(0)
            time.sleep(.1)
        sys.exit('该目录工作台正在启动，请回到原窗口')
    f.truncate(1)
    return f

if __name__=='__main__':
    if sys.version_info<(3,10):sys.exit('请使用 Python 3.12')
    if not all(shutil.which(k) for k in ('ffmpeg','ffprobe')):sys.exit('缺少 FFmpeg 或 ffprobe，请检查 PATH')
    if not Path('C:/Windows/Fonts/msyhbd.ttc').exists():sys.exit('缺少微软雅黑粗体字库')
    if os.name=='nt':ThreadingHTTPServer.allow_reuse_address=False
    instance=claim_workspace() if os.name=='nt' else None
    port=os.getenv('STUDIO_PORT')
    try:s=ThreadingHTTPServer(('127.0.0.1',18765 if port is None else int(port)),Api)
    except OSError as err:
        import errno
        if port is not None or err.errno not in (errno.EADDRINUSE,10048):raise
        s=ThreadingHTTPServer(('127.0.0.1',0),Api)
    url='http://127.0.0.1:'+str(s.server_port)
    if instance:instance.write(str(s.server_port).encode('ascii'))
    print(url,'  Ctrl+C 停止',flush=True)
    if '--no-browser' not in sys.argv:webbrowser.open(url)
    try:s.serve_forever()
    except KeyboardInterrupt:s.server_close()
