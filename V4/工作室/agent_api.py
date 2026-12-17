from actor import *
from writer import ask,MODEL,SKILL
import difflib
def profile():
    return '本机参考' if os.getenv('HOST_IMAGE') else (os.getenv('STUDIO_PROFILE') or '本机参考')[:24]
ASR=Path(os.getenv('STUDIO_ASR',str(BASE/'中文识别')))
PY=ASR/'.venv/Scripts/python.exe'
def words(f):
    out=DATA/'words'/(sha(f)+'.json')
    if not out.exists():
        need(PY.is_file(),'本机未配置中文 ASR')
        with tempfile.TemporaryDirectory(dir=DATA) as w:
            wav=Path(w)/'speech.wav';result=Path(w)/'result.json'
            rr.run(['ffmpeg','-loglevel','error','-i',str(f),'-ac','1','-ar','16000',str(wav)])
            env={k:v for k,v in os.environ.items() if k not in ['H3TM_TOKEN','STUDIO_LLM_KEY']}
            res=subprocess.run([str(PY),'-B','-X','utf8',str(BASE/'align_local.py'),str(ASR),str(wav),str(result)],env=env,capture_output=True,timeout=160)
            need(res.returncode==0 and result.exists(),'语音识别进程失败，请检查模型环境')
            rows=read(result);need(rows,'未识别到人声');save(out,rows)
    return read(out)
def chunks(line):
    return [part[i:i+12] for part in re.split(r'[，。！？；、,!?;：\n]+',line) if part.strip() for i in range(0,len(part),12) if part[i:i+12].strip()]
def caption(f,script=''):
    n=probe(f);err=''
    try:ws=words(f)
    except Exception as ex:ws=[];err=str(ex)[:100]
    raw=''.join(w['text'] for w in ws)
    parts=chunks(script)
    if not parts:
        need(ws,err or '语音识别失败')
        duration=0;part=''
        for i,w in enumerate(ws):
            if part and (len(part+w['text'])>12 or w['start']-duration>.36):
                parts.extend(chunks(part));part=''
            part+=w['text'];duration=w['end']
        parts.extend(chunks(part))
    need(parts,'没有可显示的台词')
    clean=lambda s:re.sub(r'[^\w]','',s).lower()
    issues=[]
    if err:issues.append('按文稿估时，需手调。'+err)
    if raw and script and clean(raw)!=clean(script):issues.append('识别和原稿不同，请试听：'+raw)
    total=sum(map(len,parts));k=0;rows=[];last=0
    # Keep matched characters anchored. Only interpolate inside gaps.
    joined=''.join(parts)
    source=clean(joined)
    times=[]
    for word in ws:
        chars=clean(word['text'])
        for i in range(len(chars)):
            step=(word['end']-word['start'])/len(chars)
            times.append((word['start']+i*step,word['start']+(i+1)*step))
    aligned={}
    for a,b,size in difflib.SequenceMatcher(None,source,clean(raw),autojunk=False).get_matching_blocks():
        for z in range(size):aligned[a+z]=times[b+z]
    def moment(index,end=False):
        if not times or not source:return round((.07+index/total*.87)*n)
        pos=len(clean(joined[:index]))
        key=pos-int(end)
        if key in aligned:return round(aligned[key][int(end)]*24)
        left=max((x+1 for x in aligned if x<pos),default=0)
        right=min((x for x in aligned if x>=pos),default=len(source))
        t0=aligned[left-1][1] if left else times[0][0]
        t1=aligned[right][0] if right<len(source) else times[-1][1]
        return round((t0+(t1-t0)*(pos-left)/max(1,right-left))*24)
    for i,t in enumerate(parts):
        a=max(last,moment(k));k+=len(t)
        b=min(n,max(a+1,moment(k,True)))
        need(a<b,'字幕切分失败，请手工校时')
        rows.append([a,b,t.strip()]);last=b
    return rows,raw,issues
def text_rows(rows):
    return '\n'.join(f'{a/24:.4f} {b/24:.4f} {t}' for a,b,t in rows)
guard=threading.Lock()
active=set()
def ident(x):
    need(isinstance(x,str) and re.fullmatch('[a-f0-9]{12,64}',x),'编号无效');return x
def documents(kind):
    docs=[read(p) for p in sorted((DATA/kind).glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True) if not p.stem.endswith('.tmp')]
    return docs
def job_view(job):
    if job['state']=='制作中' and job['id'] not in active:
        return dict(job,state='待核实',note='本进程无法确认进度，请先在原工作台或 H3 任务管家核对订单，勿重复提交')
    return job
def meta():
    try:refs();host=True
    except Exception:host=False
    jobs=[job_view(j) for j in documents('jobs')]
    return dict(host=host,profile=profile(),auth=bool(os.getenv('H3TM_TOKEN')),asr=PY.exists(),model=MODEL,director=SKILL.exists(),jobs=jobs[:60],assets=(read(MEDIA/'library.json') if (MEDIA/'library.json').is_file() else [])+documents('assets'),projects=documents('projects'),presets=documents('presets'),reviews=documents('reviews'))
def execute(j):
    f=DATA/'jobs'/(j['id']+'.json')
    def update(**kw):
        j.update(kw);save(f,j)
    try:
        p=j['project'];rows=[];results=[];paths=[];notes=[]
        if j['mode']=='asr':
            path=rr.file(p['key'])
            rows,raw,notes=caption(path)
            update(state='完成',note='请逐句核对识别内容',key=p['key'],subs=text_rows(rows),raw=raw,issues=notes)
            return
        image=asset('image',p['image']);voice=asset('voice',p['voice'])
        need([sha(image),sha(voice)]==j['refs'],'参考素材已变化')
        import casting
        if j['mode']=='retry':
            return casting.finish(j,image,voice,update)
        shots=p['shots']
        picks=p.get('picks',{}) if j['mode']=='full' else {}
        need(isinstance(picks,dict),'选片清单无效')
        chosen={}
        for k,pin in picks.items():
            need(k in map(str,range(len(shots))),'已选镜头不在当前稿件中，请解除选片')
            chosen[int(k)]=casting.resolve(pin,shots[int(k)],j['refs'],int(k))
        offset=0
        selected=[p['sample']] if j['mode']=='trial' else range(len(shots))
        for ix in selected:
            shot=shots[ix]
            update(note=f'第 {ix+1} 镜 · '+('载入已选版本' if ix in chosen else 'H3 排队或生成中'))
            if ix in chosen:
                path,report=chosen[ix];hit=True
                if not casting.passed(report):notes.append(f'镜 {ix+1} · 已选用，表演仍需复核')
            else:
                path,hit=shoot(dict(shot,custom=p['image']!='host' or profile()!='庆庆'),image,voice)
            key=store_media(path);update(note=f'第 {ix+1} 镜 · 对齐声音和台词')
            lines,raw,issues=caption(path,shot['line'])
            n=probe(path)
            rows.extend([[a+offset,b+offset,t] for a,b,t in lines])
            notes.extend(f'镜 {ix+1} · '+e for e in issues)
            paths.append(path);results.append(dict(index=ix,key=key,reused=hit,raw=raw,subs=text_rows(lines),
                frames=n,start=offset,pick=picks.get(str(ix))))
            offset+=n
            update(results=results)
        key=master(paths)
        need(probe(rr.file(key))==offset,'组装总帧数与选片不一致')
        update(state='完成',key=key,frames=offset,issues=notes,subs=text_rows(rows),note=f'共 {len(paths)} 镜，复用 {sum(x["reused"] for x in results)} 镜')
    except Exception as e:
        update(state='失败',note=str(e).splitlines()[0][:240] if str(e) else '任务失败')
    finally:
        with guard:active.discard(j['id'])
def start(p,mode):
    need(mode in ('trial','full','asr','retry'),'无此任务')
    if mode!='asr':
        need(p.get('confirmed') is True,'请确认形象、音色和台词授权')
        need(1<=len(p['shots'])<=12 and 0<=p['sample']<len(p['shots']),'请先分镜，最多 12 镜')
        need(''.join(p['text'].split())==''.join(''.join(s['line'].split()) for s in p['shots']),'文案已变，请重新分镜')
        for s in p['shots']:shot_spec(s)
        hashes=[sha(asset(k,p[k])) for k in ['image','voice']]
    else:hashes=[]
    j=dict(id=uuid.uuid4().hex,project=p,mode=mode,refs=hashes,state='制作中',note='检查素材',time=int(time.time()))
    with guard:
        need(not active,'已有任务正在制作，请稍后再试')
        active.add(j['id']);save(DATA/'jobs'/(j['id']+'.json'),j)
        threading.Thread(target=execute,args=(j,),daemon=True).start()
    return j
def upload(kind,raw):
    need(kind in ('image','voice','bed'),'类型无效')
    key=hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory(dir=DATA) as td:
        src=Path(td)/'src';src.write_bytes(raw)
        suffix='.png' if kind=='image' else '.wav'
        f=Path(td)/('new'+suffix)
        args=['-frames:v','1','-vf','scale=1024:1024:force_original_aspect_ratio=decrease'] if kind=='image' else ['-vn','-ar','48000','-ac','2','-t','180' if kind=='bed' else '30']
        rr.run(['ffmpeg','-v','error','-protocol_whitelist','file,pipe','-i',str(src),*args,str(f)])
        key=sha(f);dest=DATA/kind/(key+suffix);dest.parent.mkdir(exist_ok=True)
        f.replace(dest)
    return key
def action(op,p):
    if op=='listen':
        import hearing
        return hearing.listen(p)
    if op=='listenVersions':
        return sorted([f.parent.name for f in rr.OUT.glob('*/制作单.json') if re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{8}',f.parent.name)],reverse=True)
    if op=='listenPick':
        import hearing
        return hearing.pick(p)
    if op in ('look','inspectFinal'):
        import final_review as final
        return final.look(p) if op=='look' else final.inspect(p['version'])
    if op=='readCheck':
        item=read(DATA/'reviews'/(ident(p['id'])+'.json'))
        report=read(DATA/'checks'/(ident(item['check'])+'.json'))
        need(item['hash']==report['hash'] and item['version']==report['version'],'审片记录与证据不符')
        return report
    if op=='pin':
        from casting import receipt
        return receipt(read(DATA/'jobs'/(ident(p['job'])+'.json')),read(DATA/'performance'/(ident(p['report'])+'.json')))
    if op=='performance':
        from take_review import review_job
        return review_job(p)

    if op=='meta':return meta()
    if op=='health':
        import h3
        h3.preflight();return True
    if op=='ask':return ask(p['task'],p)
    if op=='start':return start(p['project'],p['mode'])
    if op=='job':return job_view(read(DATA/'jobs'/(ident(p['id'])+'.json')))
    if op=='save':
        kind=p['kind'];need(kind in ('assets','presets','projects','reviews'),'不能写入')
        item=p['item'];item['time']=int(time.time());k=ident(item['id'])
        if kind=='reviews':
            from final_review import attach
            attach(item)
            item['id']=k=uuid.uuid4().hex
        save(DATA/kind/(k+'.json'),item);return item
    raise ValueError('未知操作')

