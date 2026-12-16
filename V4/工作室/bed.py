"""An original quiet eight-bar instrumental loop. No sound library required."""
import math, wave, array
from pathlib import Path
def create(dest):
    sr=24000; bar=2;buf=[0.]*(sr*bar*8)
    def pluck(t,note,amp,length):
        f=440*2**((note-69)/12)
        for j in range(int(length*sr)):
            x=j/sr; a=2*math.pi*f*x
            env=min(1,x*90)*math.exp(-3*x/length)*min(1,(length-x)*18)
            buf[(int(t*sr)+j)%len(buf)]+=amp*env*(math.sin(a)+.21*math.sin(2*a)+.05*math.sin(3*a))
    for i,chord in enumerate([(50,57,61,64),(47,54,57,62),(43,50,59,62),(45,52,59,61)]*2):
        t=i*bar
        pluck(t,chord[0]-12,.17,1.75)
        for j in range(1,4):pluck(t+.04*j,chord[j],.073,1.7)
        for a,b in [(.75,3),(1.25,2),(1.75,1)]:pluck(t+a,chord[b]+12,.071,.52)
    with wave.open(str(dest),'wb') as w:
        w.setparams((1,2,sr,0,'NONE','NONE'))
        w.writeframes(array.array('h',[round(32767*x) for x in buf]).tobytes())
if __name__=='__main__':create(Path(__file__).resolve().parent/'media/bed.wav')
