"""Runs inside the separately installed Chinese ASR runtime."""
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from engine import Engine
data=Engine('cpu').transcribe(Path(sys.argv[2]))
Path(sys.argv[3]).write_text(json.dumps(data['words'],ensure_ascii=False),'utf8')
