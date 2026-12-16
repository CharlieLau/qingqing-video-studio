"""Compare actual boundary frames to both source tracks. No image files written."""
from edit import P,OUT,subprocess,json

def frames(f):
    buf=subprocess.check_output(['ffmpeg','-loglevel','error','-i',str(f),'-vf','fps=24,scale=36:64','-pix_fmt','gray','-f','rawvideo','-'])
    return [buf[n:n+2304] for n in range(0,len(buf),2304)]
def diff(a,b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)
for scene in ('window','discount'):
    j=json.loads((OUT/(scene+'.json')).read_text())
    a=frames(P/j['base'])
    b=frames(P/j['insert'])
    c=frames(OUT/(scene+'-cut.mp4'))
    assert len(c)==j['total']
    for offset in (-1,0,47,48):
        n=j['start']+offset
        da=diff(c[n],a[n])
        db=diff(c[n],b[j['src']*24+offset])
        print(scene,n,round(da,1),round(db,1))
        assert (db<da)==(0<=offset<48)


