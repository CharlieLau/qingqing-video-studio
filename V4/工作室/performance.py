"""Performance plans for a single shot or an ordered multi-shot script."""
from actor import need,shot_spec

def design(p):
    import eyes,writer
    lines=[l.strip() for l in p['text'].splitlines() if l.strip()]
    need(1<=len(lines)<=12 and all(len(l)<=42 for l in lines),'每镜至多 42 字，最多 12 镜')
    prior=p.get('shots') or [{} for _ in lines]
    need(len(prior)==len(lines),'分镜已变化，先更新分镜')
    items=[]
    for line,s in zip(lines,prior):
        need(s.get('line',line)==line,'台词已变化')
        item=dict(line=line,goal=s.get('goal',''),pauseAfter=s.get('pauseAfter',''),pauseMs=s.get('pauseMs',0))
        if item['pauseMs']:
            need(item['pauseAfter'] and line.count(item['pauseAfter'])==1,'停顿短语必须唯一')
        items.append(item)
    prompt="""你是竖屏真人口播导演。给定台词、创作要求和每镜目标，优先满足明确的要求。先确定听众和情绪转折，再安排视线落点、身体与手势的先后。以动作起点和终点的可见差异表达变化，不能缺少先决状态。状态变化要明显且持续约一秒供人观察。眼睛跟随视线目标，头部适当配合。不能添加道具、台词或镜头运动。允许要求保持静止。每镜6.58秒，固定中景，参考图是首尾帧。不要把关键动作挤到边界。每个目标设计2到4个依次可验的中文画面标准，每条只写画面可见的姿态或变化，避免主观动机。acting 用简洁英文按顺序描述可见动作、视线方向和转折时机，尽量具体，控制在300个ASCII字符内；voice 只写英文语气，100字符内。不要在两个英文提示里写台词。已有停顿保持原锚点和时长，否则可选唯一的台词短语和0到1500毫秒，或空串和0。不得拆合输入行。按顺序输出 {"shots":[{"beat":"中文表演意图","voice":"...","acting":"...","checks":["起始状态","变化","结束状态"],"pauseAfter":"","pauseMs":0}]}。"""
    if writer.SKILL.is_file():prompt=writer.SKILL.read_text('utf-8-sig')[:3000]+'\n'+prompt
    data=dict(topic=p.get('topic',''),brief=p.get('brief',''),shots=items)
    import json
    need(len(json.dumps(data,ensure_ascii=False))<9000,'请缩短要求')
    raw=eyes.ask(prompt,data).get('shots')
    need(isinstance(raw,list) and len(raw)==len(items),'导演改变了镜数')
    result=[]
    for item,r in zip(items,raw):
        checks=r.get('checks')
        need(isinstance(checks,list) and 2<=len(checks)<=4 and all(isinstance(x,str) and 0<len(x.strip())<=120 for x in checks),'缺少可见验收标准')
        shot={k:r[k] for k in ('beat','voice','acting','checks')}
        need(isinstance(shot['beat'],str) and 0<len(shot['beat'])<=200,'缺少表演意图')
        shot.update(line=item['line'],goal=item['goal'],director=writer.MODEL)
        timing=item if item['pauseMs'] else r
        shot.update(pauseAfter=timing.get('pauseAfter',''),pauseMs=timing.get('pauseMs',0))
        shot_spec(shot)
        result.append(shot)
    return dict(shots=result)
