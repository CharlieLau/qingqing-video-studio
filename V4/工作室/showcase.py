from perform import direct,generate
import sys
from pathlib import Path
SHOTS={
'open':('我是庆庆的数字分身。听听这两遍，哪一遍更像在讲笑话？','邀请对比','Warm, curious, lift pitch slightly at the question.','A small welcoming nod, a curious tilt of the head and a soft smile.','',0),
'turn':('刚才我抬手的时候，没说话。这一下，你会剪掉吗？','指出一个剪辑选择','Conversational, a gentle challenge in the final question.','Briefly glance down at a raised hand, then look into the lens with eyebrows slightly raised.','没说话',320),
'end':('换成你自己的稿子试试。哪儿该停，得看你想让观众等什么。','收尾','Friendly and thoughtful, slow down slightly on the final thought.','Small nod, relaxed open hand gesture, then a calm smile.','',0)}
if __name__=='__main__':
    for name,s in SHOTS.items():
        print(name,flush=True)
        generate(Path(sys.argv[1]),name,direct(*s))
