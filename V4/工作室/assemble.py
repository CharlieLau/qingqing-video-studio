"""Recreate the course opening from five supplied shots without inference."""
from render import *
from join import join
def assemble(out):
    directory=out.resolve().parent
    with tempfile.TemporaryDirectory(dir=directory) as td:
        d=Path(td); paths=[]; srt=[];position=0
        sheet=json.loads((MEDIA/'opening.json').read_text(encoding='utf8'))
        for i,rec in enumerate(sheet):
            src=MEDIA/(rec['key']+'.mp4')
            need(sha(src)==rec['hash'],'素材变化，请先核对开场配方')
            texts=rec['subs'].splitlines()
            filters=['drawbox=x=0:y=0:w=iw:h=116:color=0x0b1f29@0.88:t=fill']
            shutil.copyfile('C:/Windows/Fonts/msyhbd.ttc',d/'font.ttc')
            def label(key,s,y,sz,ink):
                (d/(key+'.txt')).write_text(s,encoding='utf8')
                return f'drawtext=fontfile=font.ttc:textfile={key}.txt:expansion=none:fontcolor={ink}:fontsize={sz}:x=(w-text_w)/2:y={y}:borderw=3:bordercolor=black@0.55'
            filters.append(label('title',rec['title'],35,36,'0xffe3aa' if i!=2 else '0xaff4dc'))
            for j,line in enumerate(texts):
                a,b,t=line.split(maxsplit=2);a,b=pair([a,b],158)
                filters.append(label(f's{j}',t,784,36,'white')+f":enable='gte(n,{a})*lt(n,{b})'")
                srt.append(f'{len(srt)+1}\n{stamp(position+a)} --> {stamp(position+b)}\n{t}\n\n')
            shot=d/f'{i}.mp4'
            args=['ffmpeg','-v','error','-i',str(src)]
            if rec['key']=='turn':
                # Replay 14 frames from C under the new question, at five frames per source frame.
                filters[1]+=":enable='lt(n,70)'"
                filters.append(label('decision','剪辑选择　/　留还是剪',35,36,'0xffe3aa')+":enable='gte(n,70)'")
                graph=('[1:v]trim=start_frame=110:end_frame=124,setpts=5*(PTS-STARTPTS),'
                       'tpad=stop_mode=clone:stop_duration=1,fps=24,trim=end_frame=70[slow];'
                       "[0:v][slow]overlay=enable='lt(n,70)':eof_action=pass,"+','.join(filters)+'[v]')
                args+=['-i',str(MEDIA/'C.mp4'),'-filter_complex',graph,'-map','[v]','-map','0:a']
            else:
                args+=['-vf',','.join(filters)]
            run(args+['-c:v','libx264','-preset','veryfast','-crf','15','-c:a','copy',str(shot)],d)
            paths.append(shot);position+=158
        join(out,paths)
        out.with_suffix('.srt').write_text(''.join(srt),encoding='utf8')
if __name__=='__main__':
    import sys
    assemble(Path(sys.argv[1]) if len(sys.argv)>1 else BASE/'开场复刻.mp4')
