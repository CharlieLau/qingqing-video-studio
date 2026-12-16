import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import review, versions

class ReviewTests(unittest.TestCase):
    def test_contract(self):
        for answer in [{},dict(observation='yes',limit=' '),
                       dict(observation='x',limit='x',approve=True),
                       dict(observation='a'*61,limit='x')]:
            with self.assertRaises(ValueError):
                review.checked('audit',answer,[],True)

    def test_batches(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'clip.mp4'
            path.write_bytes(b'original')
            row=dict(id='A',state='待审',hash=versions.sha(path))
            self.assertTrue(versions.eligible(row,row,path))
            self.assertFalse(versions.eligible(dict(id='B'),row,path))
            self.assertFalse(versions.eligible(row,dict(row,state='退回'),path))
            path.write_bytes(b'changed')
            self.assertFalse(versions.eligible(row,row,path))

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(review,'OUT',Path(folder)):
            path=Path(folder)/'reviews.json'
            path.write_text('[]')
            for _, _, pictures in review.reviewers():
                for p in pictures:p.write_bytes(b'frame')
            with patch.object(review,'ask',return_value={}):
                with self.assertRaises(ValueError):review.run(live=True)
            self.assertEqual(path.read_text(),'[]')

    def test_ask_uses_vision_llm(self):
        import llm
        with tempfile.TemporaryDirectory() as folder:
            img = Path(folder) / 'frame.jpg'
            img.write_bytes(b'\xff\xd8\xff\xe0test')
            with patch.object(
                llm, 'chat_json', return_value={'observation': '看到红字提醒', 'limit': '未见发送动作'}
            ) as mock_chat:
                ans = review.ask('audit', '独立核对台词', [img])
            self.assertEqual(ans['observation'], '看到红字提醒')
            _, kwargs = mock_chat.call_args
            self.assertEqual(kwargs['kind'], 'vision')
            self.assertEqual(kwargs['images'], [img])

    def test_send_creates_immutable_batch(self):
        import desk
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory() as td, patch.object(desk, 'DATA', Path(td)), patch.object(
            versions, 'sha', return_value='deadbeef'
        ):
            desk.setup()
            out_dir = Path(td) / 'out'
            out_dir.mkdir()
            (out_dir / 'retake.mp4').write_bytes(b'retake-bytes')
            app = desk.FastAPI()
            versions.install(app, desk.db, Path(td), Path(td))
            with TestClient(app) as client:
                r = client.post('/review/send/retake')
                self.assertEqual(r.status_code, 200)
                bid = r.json()['id']
                log = client.get('/review/log').json()
                self.assertEqual(log['current'][0]['id'], bid)
                self.assertEqual(log['current'][0]['state'], '待审')

