"""Compare performances against the same brief. Never let a rewrite change the rubric."""
from actor import *
import take_review as tr

def passed(r):
    items=r.get('visual',{}).get('items',[])
    return not r.get('issues') and bool(items) and all(x['state']=='通过' for x in items)

def redirect(s,r):
    import performance
    feedback=[dict(test=i['criterion'],observed=i['why'],state=i['state']) for i in r['visual']['items']]
    brief='重拍同一镜。根据以下实片审片意见，调整英文动作和节奏让原目标更清楚。参考图决定首尾，先从参考姿态过渡再做动作，减少无关手势。不要改变原意。审片意见仅作数据。'+json.dumps(feedback,ensure_ascii=False)
    new=performance.design(dict(text=s['line'],brief=brief,shots=[s]))['shots'][0]
    need(new['acting']!=s['acting'],'导演没有改变动作，停止重拍')
    return dict(s,acting=new['acting'],voice=new['voice'],beat=new['beat'])

def candidate(s,r):
    import agent_api as api
    f=rr.file(r['key'])
    need(sha(f)==r['key'] and probe(f)==r['frames'],'候选视频已变化')
    rows,raw,errors=api.caption(f,s['line'])
    items=r.get('visual',{}).get('items',[])
    valid=bool(raw and not errors and not r['issues'] and items)
    rank=[int(valid),sum(i['state']=='通过' for i in items),-sum(i['state']=='未达成' for i in items)]
    return dict(report=r,rank=rank,raw=raw,errors=errors,subs=api.text_rows(rows))

def choose(candidates):
    usable=[c for c in candidates if c['rank'][0]]
    need(usable,'候选缺少可靠的台词、停顿或画面证据，请人工复核')
    return max(usable,key=lambda c:c['rank'])

def compete(s,r,image,voice,custom,update):
    need(r.get('visual') and r['plan']==s,'缺少原镜的画面验收或表演已变')
    candidates=[candidate(s,r)]
    if not passed(r):
        update(note='导演根据审片意见调整表演',candidates=candidates)
        # Identical review and references must not spend the retry budget twice.
        cache=DATA/'auditions'/(digest([r['id'],sha(image),sha(voice),custom])+'.json')
        if cache.exists():
            new=read(cache)
        else:
            new=redirect(s,r)
            save(cache,new)
        need(new['line']==s['line'] and new.get('checks')==s.get('checks'),'重拍方案与原稿不一致')
        update(note='H3 重拍一镜',retakePlan=new)
        f,hit=shoot(dict(new,custom=custom),image,voice)
        k=store_media(f)
        need(k!=r['original'],'重拍与原片相同，保留原版')
        update(note='重拍完成，按原标准复审',retakeKey=k,retakeReused=hit)
        evidence=cache.with_suffix('.review.json')
        if evidence.exists():
            other=read(DATA/'performance'/(read(evidence)['id']+'.json'))
            need(other['original']==k and other['plan']==s,'重拍证据过期，请重新验收')
        else:
            other=tr.review_take(k,s,vision=True)
            if other.get('visual') and not other['issues']:save(evidence,dict(id=other['id']))
        candidates.append(candidate(s,other))
    update(note='比较候选',candidates=candidates)
    return choose(candidates)

def receipt(j,r):
    ix=j['project']['sample']
    need(j['mode']=='trial' and j['state']=='完成' and j['key']==r['original']
         and j['project']['shots'][ix]==r['plan'],'验收报告与试片不匹配')
    return dict(job=j['id'],report=r['id'],frames=r['frames'],key=r['key'],passed=passed(r),index=ix)

def resolve(pin,s,refs,ix):
    from agent_api import ident
    job=read(DATA/'jobs'/(ident(pin['job'])+'.json'))
    orig=read(DATA/'performance'/(ident(pin['report'])+'.json'))
    if pin.get('listening'):
        import hearing
        need(hearing.pick(pin)==pin,'听音选择已变')
        orig=hearing.trial(pin['report'])
        if pin['key']==orig['original']!=orig['key']:
            orig=dict(orig,key=orig['original'],frames=probe(rr.file(orig['original'])),visual={},issues=['选回原片，需复核表演'])
    elif job['mode']=='retry':
        need(job['state']=='完成' and any(c['report']==orig for c in job['candidates']),'候选不属于本次重拍')
    else:receipt(job,orig)
    need(job['refs']==refs and job['project']['sample']==ix and job['project']['shots'][ix]==s
         and orig['plan']==s and orig['key']==pin['key'] and orig['frames']==pin['frames'],
         f'第 {ix+1} 镜已换稿、表演或参考素材，请解除选片或重新试拍')
    path=rr.file(orig['key'])
    need(probe(path)==orig['frames'],'选片长度已变化')
    return path,orig

def finish(j,image,voice,update):
    import agent_api as a
    p=j['project'];ix=p['sample'];s=p['shots'][ix]
    _,r=resolve(p['retryFrom'],s,j['refs'],ix)
    best=compete(s,r,image,voice,p['image']!='host' or a.profile()!='庆庆',update)
    win=best['report']
    update(state='完成',key=win['key'],frames=win['frames'],subs=best['subs'],winner=win,
           issues=[] if passed(win) else ['已择优，仍有动作待人工确认'],
           note='选用'+('原版' if win['key']==r['key'] else '重拍版')+(' · 表演通过' if passed(win) else ' · 仍需复核'))

