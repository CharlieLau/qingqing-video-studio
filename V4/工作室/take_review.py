"""Inspect the rendered file, never the desired prompt alone."""
import json,math,re,subprocess,tempfile
from pathlib import Path
import actor,eyes,render as rr
from actor import need,save,read,DATA

def clean(text):
    return re.sub(r'[^\w]','',text).lower()

def boundary(s,words):
    goal=clean(s['pauseAfter'])
    line=clean(s['line'])
    need(goal and line.count(goal)==1,'停顿位置不唯一')
    text='';times=[]
    for w in words:
        chars=clean(w['text'])
        if not chars: continue
        a,b=float(w['start']),float(w['end'])
        need(0<=a<b and (not times or a>=times[-1][1]-.001),'识别时间异常')
        text+=chars
        times.extend((a+(b-a)*i/len(chars),a+(b-a)*(i+1)/len(chars)) for i in range(len(chars)))
    need(text==line,'实听转写与台词不一致，请先核对，未自动剪切')
    i=line.index(goal)+len(goal)
    need(i<len(times),'句尾没有下一句，无法测量内部停顿')
    return times[i-1][1],times[i][0]

def quiet(f):
    run=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(f),'-vn','-ac','1','-af','aresample=16000,silencedetect=noise=-35dB:d=0.07','-f','null','-'],capture_output=True,timeout=50,check=True)
    data=run.stderr.decode('utf8','replace')
    return [(float(a),float(b)) for a,b in re.findall(r'silence_start: ([\d.]+).*?silence_end: ([\d.]+)',data,re.S)]

def measure(s,words,gaps):
    a,b=boundary(s,words)
    hits=[(x,y) for x,y in gaps if abs(x-a)<.24 and abs(y-b)<.24 and min(y,b)>max(x,a)]
    need(len(hits)==1,'未找到唯一且与台词相符的静音段，保留原片')
    x,y=hits[0]
    return dict(start=x,end=y,asrMs=round(1000*(b-a)),ms=round(1000*(y-x)),target=s['pauseMs'])

def retime(f,g,out):
    # Change only the low-energy middle; protect both speech edges.
    n=rr.probe(f)
    x,y=g['start'],g['end']
    delta=round((g['target']/1000-(y-x))*24)
    if not delta:return 0
    a=math.ceil((x+.045)*24);b=math.floor((y-.045)*24)
    need(b-a>=2 and b-a+delta>=2 and abs(delta)<=30 and 0<a<b<n,'静音段过短或改动过大，未自动剪切')
    need(delta<=max(6,2*(b-a)),'延长会使表演明显变慢，请重拍')
    # Resample the moving picture only inside the pause. Splice mono/stereo audio at its quiet center.
    t=(a+b-delta if delta<0 else a+b)//2
    stop=t+min(delta,0)
    cmd=['ffmpeg','-v','error','-y','-i',str(f)]
    v=f'[0:v]trim=end_frame={a},setpts=PTS-STARTPTS[v0];[0:v]trim=start_frame={a}:end_frame={b},setpts=(PTS-STARTPTS)*{b-a+delta}/{b-a},fps=24,tpad=stop_mode=clone:stop_duration=2,trim=end_frame={b-a+delta},setpts=N/(24*TB)[v1];[0:v]trim=start_frame={b},setpts=PTS-STARTPTS[v2];[v0][v1][v2]concat=n=3:v=1:a=0[v]'
    # Keep the room tone. Each crossfade consumes 720 samples (15 ms).
    cut=stop*2000
    left=f'[l]atrim=end_sample={cut+360},asetpts=PTS-STARTPTS[a0];'
    right=f'[r]atrim=start_sample={t*2000-360},asetpts=PTS-STARTPTS[a1];'
    fade='acrossfade=ns=720:c1=qsin:c2=qsin'
    if delta<0:
        audio='[0:a]aresample=48000,asplit=2[l][r];'+left+right+f'[a0][a1]{fade}[a]'
    else:
        # Loop only the protected interior. Never repeat either syllable.
        room_samples=(b-a)*2000
        mid=f'[m]atrim=start_sample={a*2000}:end_sample={b*2000},asetpts=PTS-STARTPTS,areverse,aloop=loop=5:size={room_samples},atrim=end_sample={delta*2000+720},asetpts=PTS-STARTPTS[room];'
        audio='[0:a]aresample=48000,asplit=3[l][r][m];'+left+right+mid+f'[a0][room]{fade}[am];[am][a1]{fade}[a]'
    rr.run(cmd+['-filter_complex',v+';'+audio,'-map','[v]','-map','[a]','-c:v','libx264','-crf','16','-pix_fmt','yuv420p','-r','24','-c:a','aac','-b:a','192k','-movflags','+faststart',str(out)])
    need(rr.probe(out)==n+delta,'修订帧数异常')
    return delta

def visual(f,s,gap=None):
    n=rr.probe(f)
    ids=[round(i*(n-1)/11) for i in range(12)]
    if gap:
        lo,hi=gap['start']*24,gap['end']*24
        extra=sorted(set(range(n))-set(ids),key=lambda i:min(abs(i-(lo+(hi-lo)*k/5)) for k in range(6)))
        ids=sorted(ids+extra[:6])
    pics=[rr.run(['ffmpeg','-v','error','-i',str(f),'-vf',f'select=eq(n\\,{i}),scale=540:960','-frames:v','1','-q:v','2','-f','image2pipe','-vcodec','mjpeg','-']) for i in ids]
    observations=[]
    for k in range(0,len(ids),6):
        obj=eyes.ask('你是场记。不要猜剧本。按图片先后各记录一项，写明手的位置和形状、头部角度、眼睛看向何处、表情和其他可见变化。瞳孔不清就写视线不确定，闭眼和低头不等于视线移动。严格返回 {"frames":["第一张的客观描述", ...]}，每项不超过60字。看不到则返回空列表。',{'frames':ids[k:k+6]},pics[k:k+6])
        rows=obj.get('frames')
        need(isinstance(rows,list) and len(rows)==6 and all(isinstance(t,str) and t.strip() for t in rows),'视觉模型未逐帧返回，待人工复核')
        observations.extend(dict(frame=i,at=round(i/24,3),seen=t) for i,t in zip(ids[k:k+6],rows))
    criteria=s.get('checks') or [s.get('goal') or s['beat'],s['acting']]
    result=eyes.ask('你是审片人。只依据场记的实际观察，按每条标准顺序逐一判定。必须有具体帧号支持，不能把看不清当作通过。时序或方向不符判未达成，缺证据判待核实，不能因为两帧之间缺少采样而断言未发生。返回 {"items":[{"state":"通过或未达成或待核实","frames":[0],"why":"简短中文解释"}]}。',dict(criteria=criteria,observations=observations))
    items=result.get('items')
    need(isinstance(items,list) and len(items)==len(criteria),'审片条数不匹配')
    for criterion,item in zip(criteria,items):
        need(item.get('state') in ('通过','未达成','待核实') and isinstance(item.get('frames'),list) and all(type(i)==int and i in ids for i in item['frames']) and isinstance(item.get('why'),str),'审片证据无效')
        if not item['frames']:item['state']='待核实'
        item['criterion']=criterion
    return dict(model=eyes.VISION,frames=observations,items=items)

def review_take(key,s,fix=True,vision=True):
    import agent_api as api
    f=rr.file(key)
    actor.shot_spec(s)
    report=dict(original=key,key=key,plan=s,frames=rr.probe(f),issues=[],deltaFrames=0)
    need(report['frames']<=360,'表演验收只接受单镜试片')
    if s.get('pauseMs'):
        try:
            with eyes.ASR_LOCK: words=api.words(f)
            g=measure(s,words,quiet(f))
            report['before']=g
            report['after']=g
            if fix and abs(g['ms']-g['target'])>22:
                with tempfile.TemporaryDirectory(dir=DATA) as folder:
                    dest=Path(folder)/'修订.mp4'
                    delta=retime(f,g,dest)
                    need(delta,'无需改帧')
                    with eyes.ASR_LOCK: check=api.words(dest)
                    after=measure(s,check,quiet(dest))
                    need(abs(after['ms']-g['target'])<=42,'复测偏差超过一帧，保留原片')
                    rows,raw,warnings=api.caption(dest,s['line'])
                    need(not warnings,'修订后台词待核实，保留原片')
                    report.update(key=actor.store_media(dest),after=after,deltaFrames=delta,frames=rr.probe(dest),subs=api.text_rows(rows))
        except Exception as e:
            report['issues'].append('停顿待核实：'+str(e)[:160])
    # A shot without a pause target can still contain extra dialogue.
    try:
        with eyes.ASR_LOCK: _,raw,errors=api.caption(rr.file(report['key']),s['line'])
        report['heard']=raw
        report['issues'].extend(errors)
        if not raw and not errors:report['issues'].append('没有识别到台词')
    except Exception as e:report['issues'].append('台词待核实：'+str(e)[:120])
    if vision:
        try:report['visual']=visual(rr.file(report['key']),s,report.get('after'))
        except Exception as e:report['issues'].append('画面待核实：'+str(e)[:150])
    report['id']=actor.uuid.uuid4().hex
    save(DATA/'performance'/(report['id']+'.json'),report)
    return report

def review_job(p):
    import agent_api as api
    j=read(DATA/'jobs'/(api.ident(p['job'])+'.json'))
    need(j['mode']=='trial' and j['state']=='完成' and j['key']==p['key'],'请载入原试片后再验收')
    s=j['project']['shots'][j['project']['sample']]
    return review_take(j['key'],s,vision=p.get('vision') is True)
