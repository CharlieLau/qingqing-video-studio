"""Build a local reader kit from tracked teaching source only."""
import argparse,json,subprocess,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
# Each edit is an exact source fragment. Do not replace a student's implementation.
SECTIONS={
 '04c':('library.py','def list_templates(', 'def setup_library(', 'py'),
 '15d':('library.py','def register_asset(', 'def search_assets(', 'py'),
 '15e':('library.py','def search_assets(', None, 'py'),
 '05d':('agent_cli.py','def glm_env(', 'def status(', 'py'),
 '06c':('desk.py', 'def collect(', 'def due(', 'py'),
 '06b':('desk.py', 'def ingest(', 'def sample_feed(', 'py'),
 '06a':('desk.py', 'def canonical(', 'def parse(', 'py'),
 '05c':('desk.py', 'def due(', '@app.middleware', 'py'),
 '05b':('desk.py', 'def feed(', 'def collect(', 'py'),
 '05a':('desk.py', 'def parse(', 'def ingest(', 'py'),
 '04b':('index.jsx', 'function Product(', 'function CustomCard(', 'js'),
 '04a':('studio.py', 'def check_screen(', 'def render(', 'py'),
 '03b':('topics.py', 'def selected(', 'def main(', 'py'),
 '03a':('topics.py', 'def checked(', 'def ask(', 'py'),
 '02c':('studio.py', 'def render(', 'def episode_name(', 'py'),
 '02b':('studio.py', 'def duration(', 'def check_screen(', 'py'),
 '02a':('index.jsx', 'function Tech(', 'function Product(', 'js'),
 '01c':('providers.py', 'def run(', 'PROVIDERS = {', 'py'),
 '01b':('providers.py', 'def job_id(', 'def run(', 'py'),
 '01a':('studio.py', 'def validate(', 'def speak(', 'py'),
 '23c':('desk.py', '    table = c.execute("SELECT 1 FROM sqlite_master', '    return []', 'py'),
 '24e':('final.py', '    with TestClient(', 'if __name__', 'py'),
 '24d':('final.py', '    first_cmd = ', '    with TestClient(', 'py'),
 '24c':('final.py', 'def replay(', '    first_cmd = ', 'py'),
 '24b':('final.py', 'def retake(', 'def replay(', 'py'),
 '24a':('final.py', 'def receipts(', 'def retake(', 'py'),
 '23b':('memory.py', 'def manage(', 'def demo(', 'py'),
 '23a':('memory.py', 'def propose(', 'def manage(', 'py'),
 '22d':('memory.py', 'def inject_rules(', 'def propose(', 'py'),
 '22c':('memory.py', 'def dispatch(', 'def inject_rules(', 'py'),
 '22b':('memory.py', 'def active(', 'def dispatch(', 'py'),
 '22a':('memory.py', 'def setup(', 'def register_scope(', 'py'),
 '21b':('versions.py', "    @app.post('/review/vote", '    # end routes', 'py'),
 '21a':('versions.py', 'def eligible(', 'def _after_reject(', 'py'),
 '20b':('change.py', 'def change(', 'if __name__', 'py'),
 '20a':('change.py', 'def hold(', 'def _digest(', 'py'),
 '19b':('versions.py', "    @app.post('/review/send", "    @app.post('/review/vote", 'py'),
 '19a':('review.py', 'def audience(', 'def run(', 'py'),
 '18c':('review.py', 'def run(', 'if __name__', 'py'),
 '18b':('review.py', 'def checked(', 'def reviewers(', 'py'),
 '18a':('review.py', 'def reviewers(', 'def audience(', 'py'),
 '17c':('edit.py', 'def verify(', 'if __name__', 'py'),
 '17b':('edit.py', 'def draft(', 'def verify(', 'py'),
 '17a':('edit.py', 'def tracks(', 'def draft(', 'py'),
 '16b':('edit.py', 'def preview(', 'def tracks(', 'py'),
 '16a':('edit.py', 'def _resolve_base(', 'def preview(', 'py'),
 '15c':('edit.py', 'def agent_find(', 'def _resolve_base(', 'py'),
 '15b':('edit.py', 'def interval(', 'def make_demo_footage(', 'py'),
 '15a':('edit.py', 'def find(', 'def interval(', 'py'),
 '14b':('edit.py', 'def _resolve_footage(', 'def find(', 'py'),
 '14a':('edit.py', 'def cues(', 'def _extract_frame(', 'py'),
 '07a':('desk.html','<article>\n','<article v-if="now.id">','html'),
 '07b':('desk.html','  computed:{','  methods:{','js'),
 '07c':('desk.html','    preset(id){','    async save','js'),
 '07d':('desk.py','class Decision','class Task','py'),
 '07e':('desk.html','    async save','    async make','js'),
 '08a':('desk.py','def inputs_for(', "@app.post('/make/",'py'),
 '08b':('desk.py','def execute(', 'def inputs_for(','py'),
 '08c':('desk.html','    async make','    async series','js'),
 '08d':('desk.html','<button class="primary"','<details>','html'),
 '09a':('produce.py','class Shot','def episode(','py'),
 '09b':('produce.py','def check(', 'def direct(', 'py'),
 '09c':('desk.py','def selected_plan(', 'def render_series(', 'py'),
 '09d':('llm.py','def chat_json(', 'def run_agent_loop(', 'py'),
 '10a':('produce.py','def visuals(', 'def cover(', 'py'),
 '10b':('cover.jsx','function Page(', 'registerRoot(', 'js'),
 '10c':('produce.py','def cover(', 'def join(', 'py'),
 '11a':('produce.py','def speaker(', 'def render_shot(', 'py'),
 '11b':('produce.py','def render_shot(', 'def run(', 'py'),
 '12a':('produce.py','def run(', 'def snapshot(', 'py'),
 '12b':('desk.py','def render_series(', "@app.post('/series')", 'py'),
 '12c':('desk.py',"@app.post('/series')", "@app.get('/cover/", 'py'),
 '12d':('desk.html','<details>', '<aside role=status>', 'html'),
 '12e':('desk.html','    async series','  }\n}).mount', 'js')
}

# Stable fragment IDs for existing kits and replay scripts. Public lesson order is V3.
V3_GROUPS = (
    '01 02 14a,16 03 '
    '04 09a,09b,09d 14b,15 10,11,12a '
    '05,06c 06a,06b 07,09c 08,12b,12c,12d,12e '
    '18 19 20 21 '
    '22a,22b,22c 23a,23b 22d,23c '
    '17 24'
).split()
LESSONS = {f'{i:02}': tuple(sorted(k for k in SECTIONS if k.startswith(tuple(group.split(',')))))
           for i, group in enumerate(V3_GROUPS, 1)}
LESSONS['22'] = ()  # Architecture review only
if sorted(k for keys in LESSONS.values() for k in keys) != sorted(SECTIONS):
    raise ValueError('每个练习片段必须恰好归属一课')


def marker(key,lang):
    return {'py':f'# STEP {key}', 'js':f'/* STEP {key} */', 'html':f'<!-- STEP {key} -->'}[lang]

def blocks():
    for key,(file,start,end,lang) in SECTIONS.items():
        src=(ROOT/file).read_text(encoding='utf8')
        i=src.index(start)
        yield key,file,lang,src[i:src.index(end,i+1) if end is not None else len(src)].rstrip()

def build():
    names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split(chr(0))
    files={n:(ROOT/n).read_bytes() for n in names if n and n != 'local.private.ps1'}
    for name in {r[0] for r in SECTIONS.values()}:
        files[name]=files[name].replace(b'\r\n',b'\n')
    for key,path,lang,code in blocks():
        assert files[path].count(code.encode())==1,key
        files[path]=files[path].replace(code.encode(),marker(key,lang).encode())
        files['answers/'+key+'.txt']=code.encode()
    for path,data in files.items():
        if path.endswith('.py'):compile(data,path,'exec')
    (ROOT/'out').mkdir(exist_ok=True)
    with zipfile.ZipFile(ROOT/'out/exercises.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,data)
def answer(n):
    if n in SECTIONS:
        file,_,_,lang=SECTIONS[n]
        p=ROOT/file
        s=p.read_text(encoding='utf-8-sig')
        tag=marker(n,lang)
        if s.count(tag)!=1 or not any(line.strip()==tag for line in s.splitlines()):
            raise SystemExit('未发现独立的原始标记，跳过')
        code=(ROOT/'answers'/(n+'.txt')).read_text(encoding='utf8')
        p.write_text(s.replace(tag,code),encoding='utf8')
        print(file,n)
        return

def restore_lesson(number):
    if not LESSONS[number]:
        print('第 22 课为架构评审，无代码片段')
        return
    if not (ROOT / 'answers').is_dir():
        raise SystemExit('请在解压后的练习包目录中操作')
    for key in LESSONS[number]:
        file, _, _, lang = SECTIONS[key]
        tag = marker(key, lang)
        lines = (ROOT / file).read_text(encoding='utf-8-sig').splitlines()
        if not any(line.strip() == tag for line in lines):
            print('跳过已修改或已恢复的片段', key)
            continue
        answer(key)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['build', 'list', 'lesson', *SECTIONS])
    parser.add_argument('number', nargs='?', choices=LESSONS)
    args = parser.parse_args()
    if (args.action == 'lesson') != (args.number is not None):
        parser.error('按课恢复请使用 python practice.py lesson 05')
    if args.action == 'list':
        for number, keys in LESSONS.items():
            print(number, ', '.join(keys) or '架构评审')
    elif args.action == 'build':
        build()
    elif args.action == 'lesson':
        restore_lesson(args.number)
    else:
        answer(args.action)
