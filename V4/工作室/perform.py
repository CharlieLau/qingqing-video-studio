"""Run one authorized portrait at a time with the course H3 adapter."""
import sys, os, json, time, re
from pathlib import Path
LINE='我让人工智能写了个程序。五分钟写完了。我修了两天。'
TAKES={
 'take1':('平静交代时间', 'Even conversational pace with neutral prosody throughout.', 'Maintain calm eye contact and relaxed shoulders, hands still.', '',0),
 'take2':('先得意，后无奈', 'Proud, bright start with emphasis on the first time span. Slow down and drop in pitch for the last sentence.', 'Start with a slight smile and a small nod. Then soften the smile and give one rueful little head shake.', '五分钟写完了',480),
 'take3':('先认真，收尾自嘲', 'Begin matter-of-fact, emphasize the quick result, land the last sentence in a dry resigned tone.', 'Look into the lens with raised eyebrows, then briefly lift one open palm at chest level in a small shrug and finish with a wry smile.', '五分钟写完了',700)}
def direct(line,beat,voice,acting,anchor,ms):
    if not line.strip() or len(line)>42 or any(c in line for c in '{}「」'):raise ValueError('台词长度或引号')
    if not all(re.fullmatch(r'[ -~]{1,350}',x) and not set('{}').intersection(x) for x in (voice,acting)):raise ValueError('表演指令')
    if bool(anchor)!=bool(ms) or (ms and (not 0<ms<=3500 or line.count(anchor)!=1)):raise ValueError('停顿位置不唯一或时长不合规')
    timing=f'Allow a {ms/1000:.2f} second beat about {(line.index(anchor)+len(anchor))/len(line):.0%} through the line. ' if ms else ''
    prompt='S1, the man in Picture 1, speaks naturally in Mandarin, matching Audio 1 timbre. '+voice+' '+timing+acting+' Locked camera. Clean synchronized speech. S1 says exactly once: 「{line}」. Then lips close and silence. No other voices, music or text.'
    return dict(line=line,beat=beat,voice=voice,acting=acting,pauseAfter=anchor,pauseMs=ms,prompt=prompt)
def generate(folder,name,plan):
    root=Path(__file__).resolve().parent
    sys.path.insert(0,str(root.parent/'进阶源码' if (root.parent/'进阶源码').is_dir() else root.parents[1]))
    import h3, providers
    # Process-local template, no shared server globals.
    h3.PROMPT=plan['prompt']
    req=dict(name=name,line=plan['line'],image=os.environ['HOST_IMAGE'],voice=os.environ['HOST_VOICE'])
    t=time.monotonic()
    out=providers.run(providers.H3Provider(),req,folder)
    print(name,out,round(time.monotonic()-t,1))

def custom(f):
    doc=json.loads(Path(f).read_text(encoding='utf-8-sig'))
    name=doc.pop('name')
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,38}',name):raise ValueError('请用字母开头的英文短名')
    return name,direct(doc['line'],doc['beat'],doc['voice'],doc['acting'],doc['pauseAfter'],doc['pauseMs'])
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('names',nargs='*',choices=None)
    parser.add_argument('--script')
    parser.add_argument('--dry-run',action='store_true')
    opts=parser.parse_args()
    if bool(opts.script)==bool(opts.names):parser.error('提供一张表演单或样片名 take1 / take2 / take3')
    jobs=[custom(opts.script)] if opts.script else [(k,direct(LINE,*TAKES[k])) for k in opts.names]
    for name,plan in jobs:
        if opts.dry_run:print(name,json.dumps(plan,ensure_ascii=False,indent=2))
        else:generate(opts.output,name,plan)
