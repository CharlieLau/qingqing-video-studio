from perform import direct,generate
from pathlib import Path
import sys
generate(Path(sys.argv[1]),'fix',direct('字幕把两天写成了两年。改一个字，再导出就行。','指出改字的具体动作','Sound amused at the mismatch, then give the instruction clearly and slowly.','A small smile, then one precise nod.','两年',300))
