"""Two lesson trailers. The template supplies motion design, never the trial performances."""
from render import *
STORE=MEDIA/'promo'
def choices():
    return json.loads((STORE/'templates.json').read_text('utf8'))
def compile_trailer(p):
    spec=choices()[p['kind']]
    src=STORE/spec['plate']
    need(isinstance(p.get('slots'),list) and len(p['slots'])==len(spec['slots']),'请逐镜选择口播')
    gain=float(p.get('gain',1))
    need(.5<=gain<=1.5,'人声音量应在 50%～150% 之间')
    length=spec['frames']
    rows=[list(x) for x in spec['captions']]
    files={'plate':src}
    args=['ffmpeg','-v','error','-y','-i',str(src)]
    graph=['[0:v]fps=24,setpts=N[base0]','[0:a]aresample=48000,asetpts=N/SR/TB[bed]']
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as wd:
        d=Path(wd)
        shutil.copyfile('C:/Windows/Fonts/msyhbd.ttc',d/'font.ttc')
        for j,(s,slot) in enumerate(zip(p['slots'],spec['slots'])):
            i=j+1
            first=slot['at'];dur=slot['frames'];w,h=slot['size'];x,y=slot['xy']
            k=s['key'];path=file(k);files['slot'+str(i)]=path
            start=round(float(s.get('start',0))*24)
            need(0<=start and start+dur<=probe(path),f'镜头 {i} 可用长度不足，请减小起点或换长一点的原片')
            need(isinstance(s.get('subs'),str) and 0<len(s['subs'])<=800,'每个镜头需填写字幕')
            local=plan({'subs':s['subs']},dur)[0]
            vf=[]
            for idx,(a,z,t) in enumerate(local):
                rows.append([first+a,first+z,t])
                name=f'cap{i}_{idx}.txt'
                (d/name).write_text(t,'utf8')
                size=min(61 if w>900 else 46,int((w-80)/len(t)))
                vf.append(f"drawtext=fontfile=font.ttc:textfile={name}:expansion=none:fontcolor=white:fontsize={size}:x=(w-text_w)/2:y=h*0.80:box=1:boxcolor=0x090e1d@0.76:boxborderw=16:enable='between(n,{a},{z-1})'")
            if p['kind']=='lines':
                vf.extend(["drawbox=x=69:y=92:w=276:h=71:color=0xbaff55:t=fill","drawtext=fontfile=font.ttc:text=试片回放:fontsize=40:fontcolor=0x0b1619:x=122:y=105"])
            args+=['-i',str(path)]
            graph.append(f'[{i}:v]fps=24,trim=start_frame={start}:end_frame={start+dur},setpts=N,scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h},setsar=1,'+','.join(vf)+f',setpts=N+{first}[v{i}]')
            graph.append(f"[base{j}][v{i}]overlay=x={x}:y={y}:enable='between(n,{first},{first+dur-1})':eof_action=pass[base{i}]")
            graph.append(f'[{i}:a]aresample=48000,atrim=start_sample={start*2000}:end_sample={(start+dur)*2000},asetpts=N/SR/TB,afade=t=in:ns=650,afade=t=out:ss={dur*2000-1500}:ns=1500,volume={gain*slot.get("vol",1)},adelay={first*2000}S:all=1[a{i}]')
        before={k:sha(f) for k,f in files.items()}
        graph.append('[bed]'+''.join(f'[a{u}]' for u in range(1,i+1))+f'amix=inputs={i+1}:duration=first:normalize=0,alimiter=limit=0.93:level=0:latency=1,atrim=end_sample={length*2000}[a]')
        dest=d/'result';dest.mkdir()
        video=dest/'成片.mp4';srt=dest/'字幕.srt'
        run(args+['-filter_complex',';'.join(graph),'-map',f'[base{i}]','-map','[a]','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-r','24','-c:a','aac','-b:a','224k','-movflags','+faststart',str(video)],d)
        need(probe(video,True)==length,'宣传片长度异常')
        need(all(sha(f)==before[k] for k,f in files.items()),'制作期间素材有变化')
        rows.sort()
        srt.write_text(''.join(f'{q}\n{stamp(a)} --> {stamp(z)}\n{t}\n\n' for q,(a,z,t) in enumerate(rows,1)),encoding='utf8')
        ver=time.strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8]
        project=dict(kind=p['kind'],slots=p['slots'],gain=gain,title=spec['name'],projectId='promo',music='none',style='mint')
        data=dict(version=ver,project=project,hashes=before,template=spec,fps=24,frames=length,video_sha256=sha(video),srt_sha256=sha(srt),subtitles=rows)
        (dest/'制作单.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
        dest.rename(OUT/ver)
        return dict(id=ver,frames=length)

