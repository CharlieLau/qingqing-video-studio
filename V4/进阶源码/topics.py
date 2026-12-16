"""Topic assistant. The model proposes, Python checks sources, a human picks."""
import argparse, json
from pathlib import Path
import llm
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'out'
PICK=('给在职开发者挑三个能演示的不同选题。只用 origin=true 的来源。'
      '输出 JSON 对象 {"candidates": [...]}，每项含 id 原文编号、title 中文标题、'
      'quote 原文连续摘录（一字不改）、reason 推荐理由。')
WRITE='只据这一条写一句能在六秒内读完的中文口播，不超过26字。输出 JSON 对象，唯一字段 line。'

def checked(items, sources):
    originals = {s['id']: s for s in sources if s['origin']}
    seen = set()
    if not isinstance(items, list) or not 1 <= len(items) <= 3:
        raise ValueError('需要 1 到 3 个候选')
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('每条候选必须是对象')
        for field in ('id', 'title', 'quote', 'reason'):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError('字段无效或缺失 ' + field)
        src = originals.get(item['id'])
        if not src or src['event'] in seen:
            raise ValueError('非原文或重复事件')
        if item['quote'] not in src['text']:
            raise ValueError('引文未在原文中出现')
        seen.add(src['event'])
    return items

def ask(instruction,data,check=None):
    return llm.chat_json(instruction,data,check=check)

def short_line(answer):
    line=answer['line']
    if not isinstance(line,str) or not 0<len(line.strip())<=26:
        raise ValueError('line 必须是 1 到 26 个字')
    return answer

def selected(choices, sources, key):
    valid = checked(choices, sources)
    if not any(item['id'] == key for item in valid):
        raise ValueError('请从已审核候选中选择')
    return next(src for src in sources if src['id']==key and src['origin'])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pick')
    parser.add_argument('--verify',help='校验通用 Agent 生成的候选 JSON 文件')
    parser.add_argument('--fixture',action='store_true',help='验证样例，不调用模型')
    args=parser.parse_args()
    sources=json.loads((ROOT/'sources.json').read_text(encoding='utf-8-sig'))
    OUT.mkdir(exist_ok=True)
    if args.verify:
        data=checked(json.loads(Path(args.verify).read_text(encoding='utf-8-sig')),sources)
        print(f'校验通过：{len(data)} 条候选均来自原文且无重复事件')
        return
    target=OUT/('fixture.json' if args.fixture else 'candidates.json')
    if args.fixture and args.pick: parser.error('样例只供校验')
    if not args.pick:
        if args.fixture:
            data=checked(json.loads((ROOT/'sample.json').read_text(encoding='utf8')),sources)
        else:
            data=ask(PICK,sources,check=lambda answer:checked(answer['candidates'],sources))
    else:
        source=selected(json.loads(target.read_text(encoding='utf8')),sources,args.pick)
        data={'id':args.pick,'line':ask(WRITE,source,check=short_line)['line']}
        target=OUT/'draft.json'
    target.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    print(target.read_text(encoding='utf8'))
if __name__=='__main__':main()
