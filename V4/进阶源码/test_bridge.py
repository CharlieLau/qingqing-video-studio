from test_desk import Desk as _Base
import desk,unittest
class Bridge(unittest.TestCase):
    setUp=_Base.setUp
    def test_selected_plan(self):
        from contextlib import closing
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):desk.selected_plan()
        with closing(desk.db()) as c:
            c.execute("INSERT INTO events(id,title) VALUES('harness','Harness')")
        for status,draft in [('待选',''),('已选','不相同')]:
            desk.choose('harness',desk.Decision(status=status,draft=draft))
            with self.assertRaises(HTTPException):desk.selected_plan()
        line=desk.presets()['harness']['line']
        desk.choose('harness',desk.Decision(status='已选',draft=line))
        self.assertEqual(desk.selected_plan().shots[0].line,line)
del _Base
