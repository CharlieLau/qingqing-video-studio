"""Deterministic 24 fps render and source-bound project files."""
from pathlib import Path
import subprocess as sp, json, re, shutil, tempfile, time, hashlib, uuid, math
BASE=Path(__file__).resolve().parent
MEDIA=BASE/'media'
OUT=BASE/'作品'
FPS=24
def sha(f):
    h=hashlib.sha256()
    with f.open('rb') as fd:
        for block in iter(lambda:fd.read(1024**2),b''):h.update(block)
    return h.hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def run(cmd,wd=None):
    p=sp.run(cmd,cwd=wd,capture_output=True,timeout=480)
    if p.returncode:raise ValueError(p.stderr.decode('utf8','replace')[-400:])
    return p.stdout
def probe(f,screen=False):
    data=json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',str(f)]))['streams']
    v=next((s for s in data if s['codec_type']=='video' and not s['disposition'].get('attached_pic')),None)
    need(v and v['width']*v['height']<=9000000,'需要可解码的 MP4，最大约 4K')
    angle=next((s.get('rotation',0) for s in v.get('side_data_list',[]) if 'rotation' in s),0)
    w,h=v['width'],v['height']
    if angle%180:w,h=h,w
    if not screen:
        need(abs(w/h-9/16)<0.02,'口播请用 9:16 竖屏视频')
        need(any(s['codec_type']=='audio' for s in data),'口播视频需要音轨')
    secs=float(v.get('duration',0))
    need(1<=secs<=90,'请选择 1～90 秒的 MP4')
    return round(secs*FPS)
def file(key):
    need(isinstance(key,str) and re.fullmatch(r'(?:[ABC]|[a-f0-9]{64})',key),'素材编号有误')
    f=MEDIA/(key+'.mp4')
    need(f.is_file(),'素材丢失，请从备份找回')
    need(len(key)==1 or key==sha(f),f'素材已换（{f.name}）。请恢复原文件，或重新导入后核对时间和字幕')
    return f
def title(t):
    need(isinstance(t,str) and 0<len(t.strip())<=13 and t.isprintable(),'标题和每条字幕须为 1～13 个可见字符')
    return t
def pair(v,total):
    if not v:return None
    need(type(v)==list and len(v)==2,'区间需要开始秒和结束秒')
    a,b=[round(float(x)*FPS) for x in v]
    need(0<=a<b<=total,'时间区间重叠、为空或超过原片')
    return a,b
def plan(p,n):
    cut=pair(p.get('cut'),n); keep=pair(p.get('keep'),n); over=pair(p.get('over'),n)
    need(not (over and cut),'先分开练覆盖和删停顿，每次选一种')
    def hit(r,s):return r and s and r[0]<s[1] and s[0]<r[1]
    need(not hit(cut,keep),'删减范围碰到保护气口，请保留动作或修改区间')
    last=0; rows=[]
    for line in p['subs'].splitlines():
        if not line.strip():continue
        bits=line.split(maxsplit=2)
        need(len(bits)==3,'每行填写 开始秒 结束秒 字幕')
        a,b=pair(bits[:2],n)
        need(a>=last,'字幕有重叠或顺序不对')
        need(not hit(cut,(a,b)),'只能剪字幕之间的空档，请核对原声')
        last=b
        shift=cut[1]-cut[0] if cut and a>=cut[1] else 0
        rows.append([a-shift,b-shift,title(bits[2])])
    need(rows,'至少写一条字幕')
    return rows,cut,over,n-(cut[1]-cut[0] if cut else 0)
def stamp(f):
    s,ms=divmod(round(f*1000/FPS),1000)
    return f'00:{s//60:02}:{s%60:02},{ms:03}'
def music_filter(mode):
    if mode=='none':return '[dry]anull[mix]'
    need(mode in ('flat','duck'),'配乐模式无效')
    pre='[1:a]aresample=48000,volume=0.65[bed];'
    if mode=='duck':
        pre+='[dry]asplit[ref][voice];[bed][ref]sidechaincompress=threshold=0.024:ratio=6:attack=12:release=340[low];[voice][low]'
    else:pre+='[dry][bed]'
    return pre+'amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.94:latency=1[mix]'
def bed(p):
    key=p.get('bed')
    if not key:return MEDIA/'bed.wav'
    need(re.fullmatch('[a-f0-9]{64}',key),'配乐编号有误')
    f=BASE/'工作数据'/'bed'/(key+'.wav')
    need(f.is_file() and sha(f)==key,'请恢复原配乐')
    return f
def render(p):
    need(isinstance(p.get('title'),str) and 1<=len(p['title'].strip())<=13,'请先在 02 填写 1～13 字标题。')
    src=file(p['key']);n=probe(src);mode=p.get('music','none')
    rows,cut,over,outn=plan(p,n)
    paths={'key':src}
    if over:
        screen=file(p.get('screen'));paths['screen']=screen
        need(probe(screen,True)>=over[1]-over[0],'录屏长度不足以覆盖指定区间')
    layers=p.get('layers') or []
    need(isinstance(layers,list) and len(layers)<=12 and not (layers and (cut or over)),'逐句覆盖不能与单段覆盖或删减合用')
    last=0;stack=[]
    for i,c in enumerate(layers):
        span=pair(c['range'],n);need(span and span[0]>=last,'画面重叠或时间顺序错误')
        path=file(c['key']);need(probe(path,True)>=span[1]-span[0],'录屏长度不足')
        paths['layer'+str(i)]=path;stack.append((path,*span));last=span[1]
    if mode!='none':paths['music']=bed(p)
    hashes={k:sha(v) for k,v in paths.items()}
    need(p.get('sourceHash')==hashes['key'],'原片内容变化，请重新载入素材并核对字幕')
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d=Path(tmp);tmpout=d/'deliver';tmpout.mkdir()
        shutil.copyfile('C:/Windows/Fonts/msyhbd.ttc',d/'font.ttc')
        args=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-i',str(src)]
        if mode!='none':args+=['-stream_loop','-1','-i',str(paths['music'])]
        graph=[f'[0:v]setpts=PTS-STARTPTS,fps=24,scale=576:1024,setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={n}[v0]',
               f'[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end_sample={n*2000},asetpts=N/SR/TB[a0]']
        if cut:
            a,b=cut
            graph.extend([f"[v0]select='lt(n,{a})+gte(n,{b})',setpts=N[base]",
                f'[a0]asplit[al][ar];[al]atrim=end_sample={a*2000},asetpts=N/SR/TB[l];[ar]atrim=start_sample={b*2000},asetpts=N/SR/TB[r];[l][r]concat=n=2:v=0:a=1[dry]'])
        else:
            graph.append('[a0]anull[dry]')
            if over:
                a,b=over;idx=1 if mode=='none' else 2
                args+=['-i',str(screen)]
                graph.append(f'[{idx}:v]fps=24,scale=576:1024:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=576:1024:(ow-iw)/2:(oh-ih)/2:color=0x122136,setsar=1,setpts=N+{a}[screen]')
                graph.append(f"[v0][screen]overlay=enable='gte(n,{a})*lt(n,{b})',trim=end_frame={n}[base]")
            elif stack:
                prev='v0'
                for i,(path,a,b) in enumerate(stack):
                    ix=i+(1 if mode=='none' else 2)
                    args+=['-i',str(path)]
                    graph.append(f'[{ix}:v]fps=24,scale=576:1024:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=576:1024:(ow-iw)/2:(oh-ih)/2:color=0x122136,setsar=1,setpts=N+{a}[s{i}]')
                    graph.append(f"[{prev}][s{i}]overlay=enable='gte(n,{a})*lt(n,{b})',trim=end_frame={n}[u{i}]")
                    prev=f'u{i}'
                graph.append(f'[{prev}]null[base]')
            else:graph.append('[v0]null[base]')
        def label(text,y,color='white',size=36):
            dest=d/(uuid.uuid4().hex+'.txt')
            dest.write_text(text,encoding='utf8')
            return f'drawtext=fontfile=font.ttc:textfile={dest.name}:expansion=none:fontcolor={color}:fontsize={size}:x=(w-text_w)/2:y={y}:borderw=3:bordercolor=black@0.58'
        palette={'warm':'0xFFE2A0','mint':'0xA9F3DB'}
        ink=palette[p.get('style','warm')]
        vf=['drawbox=x=0:y=0:w=iw:h=110:color=0x0b1b2e@0.86:t=fill',label(title(p['title']),36,ink)]
        for a,b,t in rows:
            ink2,yy,sz={'plain':('white',785,36),'gold':('0xffdd75',750,39),'ice':('0x9dfff3',804,34),'bold':('white',740,41)}[p.get('caption','plain')]
            vf.append(label(t,yy,ink2,sz)+f":enable='gte(n,{a})*lt(n,{b})'")
        graph+=['[base]'+','.join(vf)+'[pic]',music_filter(mode)]
        (d/'graph.txt').write_text(';'.join(graph),encoding='utf8')
        video=tmpout/'成片.mp4'
        run(args+['-filter_complex_script','graph.txt','-map','[pic]','-map','[mix]','-r','24','-fps_mode','cfr','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(video)],d)
        need(probe(video)==outn,f'输出时长与剪辑清单不符 {probe(video)} / {outn}')
        need(hashes=={k:sha(v) for k,v in paths.items()},'渲染中素材改变，请重试')
        (tmpout/'字幕.srt').write_text(''.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{t}\n\n' for i,(a,b,t) in enumerate(rows,1)),encoding='utf8')
        ver=time.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8]
        record=dict(version=ver,project=p,hashes=hashes,fps=24,frames=outn,subtitles=rows,video_sha256=sha(video),srt_sha256=sha(tmpout/'字幕.srt'))
        (tmpout/'制作单.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
        tmpout.rename(OUT/ver)
        return record
def load(ver):
    need(re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{8}',ver),'版本编号无效')
    return json.loads((OUT/ver/'制作单.json').read_text(encoding='utf8'))
def reopen(ver):
    r=load(ver);p=r['project']
    for k,h in r['hashes'].items():
        path=bed(p) if k=='music' else file(p['layers'][int(k[5:])]['key'] if k.startswith('layer') else p[k])
        need(sha(path)==h,'素材已替换，不可恢复旧字幕')
    return p


