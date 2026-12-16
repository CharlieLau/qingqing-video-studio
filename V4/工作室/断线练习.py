from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "进阶源码"))
from providers import Provider, run

orders = []

class Lost(Provider):
    name = "lost"
    def submit(self, cid, request):
        orders.append(cid)
        raise TimeoutError("回执丢失")

with TemporaryDirectory() as folder:
    for _ in range(2):
        try:
            run(Lost(), {"name": "take3", "line": "我修了两天。"}, Path(folder))
        except (TimeoutError, RuntimeError) as exc:
            print(exc)
    print(orders)
    assert len(orders) == 1
