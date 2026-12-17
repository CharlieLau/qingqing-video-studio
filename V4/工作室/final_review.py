"""Review exported bytes, never the current unsaved editor state."""
import difflib,json,math,uuid
import actor,eyes,render as rr
from render import need,sha
from take_review import clean,quiet

def bound(version):
    rec=rr.load(version)
    f=rr.OUT/version/'成片.mp4'
    need(rec['version']==version and sha(f)==rec['video_sha256'],'成片已变化，请重新导出')
    return f,rec

def clock(at,rec):
    need(type(at) in (int,float) and 0<=at<rec['frames']/24,'播放位置超出成片')
    return math.floor(at*24)

def lines(rows,words):
    """Map only exact ASR characters. A missing word has no inferred time."""
    cue=''.join(clean(t) for a,b,t in rows)
    spoken='';ts=[]
    for w in words:
        part=clean(w['text'])
        if not part:continue
        a,b=w['start'],w['end']
        need(0<=a<b and (not ts or a>=ts[-1][1]-.001),'识别时间异常')
        spoken+=part
        ts.extend([(a,b)]*len(part))
    need(spoken,'未识别到人声')
    link={};diff=[];edits=[]
    for op,x,y,m,n in difflib.SequenceMatcher(None,cue,spoken,autojunk=False).get_opcodes():
        if op=='equal':link.update(zip(range(x,y),range(m,n)))
        elif edits and x-edits[-1][1]<=1 and m-edits[-1][3]<=1 and n>0 and ts[n-1][1]-ts[edits[-1][2]][0]<1.5:
            # Keep a shared character inside one correction (音乐 / 声音).
            edits[-1][1]=y;edits[-1][3]=n
        else:edits.append([x,y,m,n])
    for x,y,m,n in edits:
        at=ts[m][0] if m<len(ts) else ts[-1][1]
        diff.append(dict(caption=cue[x:y],heard=spoken[m:n],at=at))
    result=[];offset=0
    for a,b,t in rows:
        ids=[link.get(i) for i in range(offset,offset+len(clean(t)))]
        offset+=len(ids)
        item=dict(text=t,at=a/24,end=b/24,state='文字待听')
        if ids and None not in ids and ids[-1]-ids[0]+1==len(ids):
            start,stop=ts[ids[0]][0],ts[ids[-1]][1]
            item.update(heard=start,until=stop,state='检查入点' if abs(start-a/24)>.25 else
                        '检查出点' if b/24-stop<-.25 or b/24-stop>.8 else '对齐')
        result.append(item)
    return dict(cues=result,diffs=diff,transcript=spoken)

def inspect(version):
    import agent_api
    f,r=bound(version)
    n=r['frames'];rows=r['subtitles'];prev=0
    need(r['fps']==24 and rr.probe(f)==n,'帧数或音轨异常')
    streams=json.loads(rr.run(['ffprobe','-v','error','-show_streams','-of','json',str(f)]))['streams']
    v=next(s for s in streams if s['codec_type']=='video')
    need(v['avg_frame_rate']=='24/1' and int(v['nb_frames'])==n,'视频帧率或总帧数异常')
    rr.run(['ffmpeg','-v','error','-xerror','-i',str(f),'-map','0:v:0','-map','0:a:0','-f','null','-'])
    sub=f.with_name('字幕.srt')
    need(sha(sub)==r['srt_sha256'],'字幕文件已变化，请重新导出')
    need(rows,'缺少字幕')
    for a,b,t in rows:
        need(prev<=a<b<=n and t.strip(),'字幕重叠、为空或越界')
        prev=b
    expected=''.join(f'{i}\n{rr.stamp(a)} --> {rr.stamp(b)}\n{t}\n\n' for i,(a,b,t) in enumerate(rows,1))
    need(sub.read_text('utf-8-sig')==expected,'字幕内容与制作单不同')
    rr.reopen(version)
    report=dict(version=version,hash=sha(f),frames=n,count=len(rows),gaps=[],warnings=[])
    try:
        with eyes.ASR_LOCK: words=agent_api.words(f)
        report.update(lines(rows,words))
        report['gaps']=[dict(at=x,end=y,ms=round((y-x)*1000)) for x,y in quiet(f)
                        if x>.05 and y<n/24-.05 and y-x>=.35]
    except Exception as e:report['warnings'].append('语音或停顿待核实：'+str(e)[:100])
    bound(version)
    need(sha(sub)==r['srt_sha256'],'检查期间字幕变化，请重试')
    report['id']=uuid.uuid4().hex
    actor.save(actor.DATA/'checks'/(report['id']+'.json'),report)
    return report

def look(p):
    f,r=bound(p['version'])
    at=clock(p['at'],r)
    goal=p['goal'].strip()
    need(0<len(goal)<=240,'请写明要核对的画面，最多 240 字')
    ids=sorted({max(0,min(r['frames']-1,at+k)) for k in (-12,-6,0,6,12)})
    pics=[rr.run(['ffmpeg','-v','error','-i',str(f),'-vf',f'select=eq(n\\,{i}),scale=720:960:force_original_aspect_ratio=decrease','-frames:v','1','-q:v','2','-f','image2pipe','-vcodec','mjpeg','-']) for i in ids]
    obj=eyes.ask('你是画面审片员。逐张描述可见事实，不能把静态按钮推断为实际执行，不能判断声音、口型或连续流畅度。只返回 {"seen":["每张的简短观察"],"state":"有画面支持或未达成或待核实","reason":"依据及局限","frames":[支持判断的帧号]}。',dict(goal=goal,frames=ids),pics)
    seen=obj.get('seen');refs=obj.get('frames')
    need(isinstance(seen,list) and len(seen)==len(ids) and all(isinstance(x,str) and x.strip() for x in seen),'画面观察不完整')
    need(isinstance(refs,list) and all(type(x)==int and x in ids for x in refs) and obj.get('state') in ('有画面支持','未达成','待核实') and isinstance(obj.get('reason'),str),'画面证据无效')
    bound(p['version'])
    result=dict(id=uuid.uuid4().hex,version=p['version'],hash=r['video_sha256'],at=p['at'],goal=goal,
                state=obj['state'] if refs else '待核实',reason=obj['reason'],frames=refs,seen=list(zip(ids,seen)))
    actor.save(actor.DATA/'observations'/(result['id']+'.json'),result)
    return result

def attach(item):
    from agent_api import ident
    f,r=bound(item['version']);clock(item['at'],r)
    need(item['decision'] in ('自检通过','返工','待核实') and item['comment'].strip(),'请写清决定与理由')
    item['hash']=r['video_sha256']
    item.pop('evidence',None)
    item.pop('soundEvidence',None)
    if item.get('listening'):
        x=actor.read(actor.DATA/'listens'/(ident(item['listening'])+'.json'))
        need(x['version']==item['version'] and x['hashes'][0]==item['hash'],'听音记录属于另一版')
        item['soundEvidence']=x
    for field,folder in [('check','checks'),('observation','observations')]:
        if not item.get(field):continue
        x=actor.read(actor.DATA/folder/(ident(item[field])+'.json'))
        need(x['hash']==item['hash'] and x['version']==item['version'],'审片证据属于另一版')
        if field=='observation':
            need(x['at']==item['at'],'画面证据位置已变化，请重查')
            item['evidence']=x
    item['preference']=str(item.get('preference','')).strip()[:160]
    if item.get('check'):need(sha(f.with_name('字幕.srt'))==r['srt_sha256'],'字幕已变化')
