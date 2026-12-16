"""制作一份独立的错版工作室，或核对新导出的版本。"""
import json, shutil, sys, secrets
from pathlib import Path
import render as r

def prepare(parent):
    dst=parent/('试做-'+secrets.token_hex(3))
    dst.mkdir()
    (dst/'media').mkdir()
    for name in ('app.py','render.py','studio.html','开始制作.cmd','launch.ps1','media/A.mp4','media/B.mp4','media/C.mp4','media/takes.json','media/bed.wav'):
        shutil.copyfile(r.BASE/name,dst/name)
    source=json.loads((dst/'media/takes.json').read_text(encoding='utf8'))['C']
    project=dict(source,key='C',frames=r.probe(dst/'media/C.mp4'),sourceHash=r.sha(dst/'media/C.mp4'),style='mint',music='none')
    project.update(title='开发周记 '+secrets.token_hex(2),subs=source['subs'].replace('两天','两年').replace('3.25 4.5','3.2917 4.5'))
    old=r.MEDIA,r.OUT
    try:
        r.MEDIA,r.OUT=dst/'media',dst/'作品'
        result=r.render(project)
    finally:r.MEDIA,r.OUT=old
    (dst/'起始编号.txt').write_text(result['version'],encoding='utf8')
    return dst

def verify(dst,version):
    root=dst/'作品'
    start=(dst/'起始编号.txt').read_text(encoding='utf8').strip()
    r.need(version!=start and Path(version).name==version and version not in ('','.','..'),'请给出新导出的版本号')
    def read(v):
        folder=root/v
        record=json.loads((folder/'制作单.json').read_text(encoding='utf8'))
        r.need(record['version']==v,'目录与版本号不同')
        for name,field in [('字幕.srt','srt_sha256'),('成片.mp4','video_sha256')]:
            r.need(r.sha(folder/name)==record[field],name+' 与制作单不符')
        return record
    a,b=read(start),read(version)
    r.need(a['hashes']==b['hashes'] and b['hashes']['key']==r.sha(dst/'media/C.mp4'),'原片不一致')
    for key in ['title','style','music','cut','keep','over']:
        r.need(a['project'].get(key)==b['project'].get(key),'请保留错版设置 '+key)
    correct=(root/start/'字幕.srt').read_text(encoding='utf8').replace('两年','两天')
    r.need('两天' in correct and correct==(root/version/'字幕.srt').read_text(encoding='utf8'),'只改错字，保留其他台词与时间')
    r.need(a['video_sha256']!=b['video_sha256'],'成片未变化')

if __name__=='__main__':
    if len(sys.argv)==1:
        d=prepare(r.BASE.parent)
        print('新建独立练习目录',d)
        print('从这里启动工作台，记下新版本号。回到原工作室核对时运行')
        print('python 试做.py '+d.name+' 新版本号')
    elif len(sys.argv)==3:
        verify(r.BASE.parent/sys.argv[1],sys.argv[2])
        print('文件检查通过。请回放新片，核对声音和画面，并记录试做者如何操作。')
    else:sys.exit('用法：python 试做.py [试做目录名 新版本号]')
