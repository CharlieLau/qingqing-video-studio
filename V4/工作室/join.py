"""Join authorized portrait clips into a new source at constant 24 fps."""
from render import run,probe,need
from pathlib import Path
def join(out,clips):
    need(len(clips)>0 and not out.exists(),'请给新文件名和至少一条输入')
    graph=[];args=['ffmpeg','-v','error','-nostdin','-n'];pairs=''
    for i,f in enumerate(clips):
        n=probe(f)
        args+=['-i',str(f)]
        graph += [f'[{i}:v:0]setpts=PTS-STARTPTS,fps=24,scale=576:1024,setsar=1,tpad=stop_duration=1:stop_mode=clone,trim=end_frame={n}[v{i}]',
                  f'[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=end_sample={n*2000},asetpts=N/SR/TB[a{i}]']
        pairs+=f'[v{i}][a{i}]'
    graph.append(pairs+f'concat=n={len(clips)}:v=1:a=1[v][a]')
    run(args+['-filter_complex',';'.join(graph),'-map','[v]','-map','[a]','-r','24','-fps_mode','cfr','-c:v','libx264','-crf','16','-preset','veryfast','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',str(out)])
if __name__=='__main__':
    import sys
    if len(sys.argv)<4:sys.exit('python join.py 新片.mp4 第一段.mp4 第二段.mp4')
    join(Path(sys.argv[1]),[Path(f) for f in sys.argv[2:]])
