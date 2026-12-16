"""Ground an editable Remotion design in the current project's assets."""
import os, json, re, math, hashlib, tempfile, shutil, subprocess as sp, threading
from pathlib import Path
from actor import DATA, read, save
import render as rr
from render import need
import eyes
ROOT=rr.BASE/'motion'
LOCK=threading.Lock()
FPS=24
PROMPT="""你是产品短片导演。写面向指定观众的短片。看素材索引和画面记录后，决定先后顺序，串成有起因、实际动作、结果与简单邀请的片子。必须使用至少1段原素材和1至2段MG动画。每镜一行屏幕文案，最多14个汉字，末镜至少2秒，静态图duration为null表示不限时长，清楚自然，不讲技术术语，不喊空口号。尽量贴近目标秒数。MG只用来解释看不见的关系、总结或引出问题，不能假装实测。拍到结果才能承诺，素材不足在warnings中指明，不生造。至少一处MG要专为当前产品演示一个变化过程。原素材镜asset填编号、start填素材入点秒，seconds不能超余量。录屏保持动作完整，文字清楚；只有人物对白才保留声音并照录台词。图文镜layout可用海报、全屏、展台、聚光、特写条。motion可用定镜、推进、拉远、升起、横移、倾转。MG镜asset填0，seconds在2到6，design用一句话交代动画的视觉隐喻、元素、动作、终点。原素材镜design留空。用细腻的节奏变化，连续两镜避免素材与内容完全重复。返回 {"idea":"核心创意","warnings":[],"shots":[{"text":"屏幕文字","asset":1,"start":0,"seconds":3,"layout":"海报","motion":"定镜","sound":false,"why":"这镜依据","design":""}]}。共3至8镜。只返回 JSON。"""
DESIGN="""你是MG动态图形设计师，按 brief 和标出的动画镜头独立创作，使用画面的构图、运动和元素关系清楚地解释产品，不套用现成版式。默认沿用工作室的视觉语言：背景 #101116，面板 #1B1C26，文字 #F4F3FA，操作 #947CFF，保留或通过 #74E0C0，冲突或移除 #FF9E90。用户明确指定品牌色时优先使用指定配色。相同语义跨镜用同色，状态还要用文字标明。每镜4到18个图层。必须有标题或主题短句，清楚呈现给定镜头的意思。大标题、高对比、留白、克制配色，图形动作要有意义。不要堆满文字。严禁捏造数字，严禁把示意说成实际界面。所有图层由底向上绘制。
仅返回 {"scenes":[{"bg":"#123456","layers":[["text","标题",50,18,80,12,"#ffffff",0,20,"rise"],["rect","",45,52,20,18,"#f56130",8,25,"grow"]]}]}。按标出的MG镜头顺序，每个镜头一个scene。每个图层严格10项，依次为种类text/rect/oval/ring/line/arrow，文字或空，中心X%，中心Y%，宽度%，高度%，六位十六进制颜色，开始时间占镜头的百分数，运动时长占镜头的百分数，动作rise/drop/left/right/pop/grow/draw/fade/mergeLeft/mergeRight/spin。全部数字0到100，x±宽/2与y±高/2不能越界，留出安全区。text按宽高缩小，文字不要过长，文字框彼此不重叠。rect是圆角矩形，可垫在文字下。arrow是从左向右的水平箭头。mergeLeft与mergeRight分别向左或向右移动一个自身宽度并消失，适合删除或归并。其余动作结束后元素停在给定位置。时序错开，动作在80%时间前完成。"""
def brief(p):
    return {k:p.get(k,'') for k in ('brand','audience','claim','goal','format','target','bpm','color')}
def evidence(p):
    import story
    assets=p['assets']
    need(0<len(assets)<=40,'先导入产品素材')
    out=[]
    for i,a in enumerate(assets,1):
        if a.get('mg'):continue
        report=a.get('report') or {}
        need(report.get('source')==a['key'],'请先分析原素材')
        path=story.media({'assets':[a]})[0]
        out.append(dict(id=i,duration=rr.probe(path,True)/FPS if a['type']=='video' else None,
            visual=report['summary'],frames=[(x['at'],x['seen']) for x in report['frames']],
            voice=''.join(w['text'] for w in report['words'])[:280],correction=a.get('note','')[:200] if a.get('manual') else ''))
    need(1<=len(out)<=16,'请选择 1 到 16 份原素材')
    return out
def direct(p):
    data=evidence(p)
    plan=eyes.ask(PROMPT,dict(brief=brief(p),assets=data))
    for shot in plan['shots']:
        if not shot.get('asset'):shot['asset']=0
        if shot['asset']:
            item=next((x for x in data if x['id']==shot['asset']),None)
            need(item,'选镜编号不属于原素材，请重试')
            if item['duration']:
                t=round(max(0,min(float(shot.get('start',0)),item['duration']-.5))*24)/24
                shot['start']=t
                shot['seconds']=min(item['duration']-t,float(shot['seconds']))
    return plan
def design(p,plan):
    scenes=[{'text':s['text'],'design':s['design'],'seconds':s['seconds']} for s in plan['shots'] if s['asset']==0]
    need(1<=len(scenes)<=2,'导演需要设计 1～2 个动画镜头')
    return eyes.ask(DESIGN,dict(brief=brief(p),idea=plan['idea'],mg=scenes,assets=evidence(p)))


def colour(s):
    need(type(s)==str and re.fullmatch(r'#[0-9a-fA-F]{6}',s),'请用 # 加六位十六进制颜色')
    return s

def num(x,low,high,msg):
    need(type(x) in (int,float) and math.isfinite(x) and low<=x<=high,msg)
    return x

def clean(scene,frames):
    rows=scene['layers']
    need(type(rows)==list and 1<=len(rows)<=24,'每镜需要 1～24 个图层')
    layers=[]
    for j,row in enumerate(rows,1):
        need(type(row)==list and len(row)==10,f'图层 {j} 要有十个参数')
        kind,text,x,y,w,h,color,start,length,anim=row
        need(kind in ('text','rect','oval','ring','line','arrow'),'不支持的图形')
        need(anim in ('rise','drop','left','right','pop','grow','draw','fade','mergeLeft','mergeRight','spin'),'不支持的动效')
        need(type(text)==str and len(text)<=48 and (kind!='text' or text.strip()),'文字长度有误')
        for z in (w,h,length):num(z,.1,100,'宽高和时长是 0.1～100 之间的数')
        for center,extent in ((x,w),(y,h)):num(center,extent/2,100-extent/2,f'图层 {j} 超出画面')
        num(start,0,100-length,'动作结束时间超过镜头')
        layers.append([kind,text,x,y,w,h,colour(color),start,length,anim])
    return dict(bg=colour(scene['bg']),layers=layers,frames=frames)

def validate(board,plan,graphics):
    import story
    shots=plan['shots']
    need(type(shots)==list and 2<=len(shots)<=12,'需要 2～12 镜')
    need(board['format'] in ('16:9','9:16'),'画幅有误')
    need(type(plan['idea'])==str and type(plan.get('warnings',[]))==list,'方向或提示有误')
    need(1<=len(graphics['scenes'])<=2 and sum(s['asset']==0 for s in shots)==len(graphics['scenes']),'MG 数量不一致')
    need(len(shots)>len(graphics['scenes']),'还需要实物素材镜头')
    originals=board['assets']
    need(len(originals)+len(graphics['scenes'])<=40,'素材数量超限')
    job={'vertical':board['format']=='9:16','scenes':[]}
    result=[];total=0
    for i,s in enumerate(shots,1):
        k=s['asset'];need(type(k)==int and 0<=k<=len(originals),'素材编号不存在')
        n=math.floor(num(s['seconds'],.5 if k else 1,15 if k else 8,'镜长无效')*FPS+.5);total+=n
        need(isinstance(s['text'],str) and 0<len(s['text'].strip())<=36 and '\n' not in s['text'],'文案需 1 到 36 字')
        item=dict(text=s['text'],asset=k,seconds=n/FPS,voice=0,voiceStart=0,cut='硬切',motion='定镜',layout='原幅',start=0,sound=False,proof=str(s['why'])[:180],x=50,y=50,scale=1.13)
        if k:
            a=originals[k-1];need(not a.get('mg'),'请选择真实素材编号')
            if a['type']=='video':
                item.update(start=round(num(s.get('start',0),0,90,'入点有误')*FPS)/FPS,sound=s.get('sound') is True)
            item.update(layout=s['layout'],motion=s['motion'])
            need(item['layout'] in ('海报','全屏','展台','聚光','特写条','并排','原幅'),'实物构图不支持')
            story.check_cam(item)
        else:
            j=len(job['scenes'])
            job['scenes'].append(clean(graphics['scenes'][j],n))
            item['asset']=len(originals)+j+1
        result.append(item)
    need(total<=1440,'成片超过 60 秒')
    story.validate(dict(board,shots=[s for s in result if s['asset']<=len(originals)]))
    return job,result

def setup():
    runtime=Path(os.getenv('STUDIO_REMOTION_DIR') or ROOT).resolve()
    node=shutil.which('node')
    browser=next((str(c) for c in [Path(os.getenv('STUDIO_CHROME','')),Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')] if c.is_file()),None)
    need(node and browser,'需要 Node 和 Chrome，见接入说明')
    for name in ('remotion','@remotion/bundler','@remotion/renderer','react','react-dom'):
        f=runtime/'node_modules'/name/'package.json'
        need(f.is_file() and read(f)['version']==('19.2.8' if name.startswith('react') else '4.0.535'),name+' 缺失或版本不符，见接入说明的 MG 环境')
    return runtime,node,browser

def draw(job):
    fingerprint={'job':job,'engine':[rr.sha(ROOT/f) for f in ('Scene.tsx','render.cjs')]}
    key=hashlib.sha256(json.dumps(fingerprint,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    cache=DATA/'motion'/(key+'.json')
    if cache.exists():
        ids=read(cache)
        if len(ids)==len(job['scenes']) and all((rr.MEDIA/(i+'.mp4')).is_file() and rr.sha(rr.file(i))==i for i in ids):
            return ids,True
    runtime,node,browser=setup()
    with tempfile.TemporaryDirectory(dir=runtime,prefix='studio-mg-') as name:
        temp=Path(name)
        for f in ('Scene.tsx','render.cjs'):shutil.copyfile(ROOT/f,temp/f)
        save(temp/'job.json',job)
        env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','PATH','PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA','APPDATA','USERPROFILE','TEMP','TMP','PATHEXT','COMSPEC','WINDIR','HOMEDRIVE','HOMEPATH','NUMBER_OF_PROCESSORS')}
        proc=sp.run([node,str(temp/'render.cjs'),str(temp/'job.json'),browser],cwd=temp,env=env,timeout=300,capture_output=True)
        need(proc.returncode==0,'Remotion 渲染失败 '+proc.stderr.decode('utf8','replace')[:540])
        ids=[]
        for j,scene in enumerate(job['scenes']):
            path=temp/(str(j)+'.mp4')
            v=json.loads(rr.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,nb_frames,avg_frame_rate','-of','json',str(path)]))['streams'][0]
            need(int(v['nb_frames'])==scene['frames'] and v['avg_frame_rate']=='24/1' and (v['width'],v['height'])==((1080,1920) if job['vertical'] else (1920,1080)),'动画输出与分镜不匹配')
            k=rr.sha(path);ids.append(k)
            dest=rr.MEDIA/(k+'.mp4')
            if not dest.exists():shutil.copyfile(path,dest)
            need(rr.sha(dest)==k,'动画素材损坏')
        save(cache,ids)
        return ids,False

def compose(board,plan,graphics):
    import story
    job,shots=validate(board,plan,graphics)
    need(LOCK.acquire(timeout=300),'渲染繁忙，请从编辑动画重试')
    try:ids,cached=draw(job)
    finally:LOCK.release()
    generated=[]
    for j,k in enumerate(ids):
        s=next(x for x in shots if x['asset']==len(board['assets'])+j+1)
        generated.append(dict(key=k,type='video',mg=True,name='MG '+str(j+1)+' · '+s['text'],note=s['proof'],duration=s['seconds']))
    story.validate(dict(board,shots=shots,assets=board['assets']+generated))
    return dict(generated=generated,shots=shots,cached=cached)


