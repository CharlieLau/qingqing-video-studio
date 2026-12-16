import sqlite3,unittest
import memory

class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        memory.setup(self.c)

    def test_roles(self):
        for role in ('选题','编导','口播','质检'):
            self.assertNotIn('evidence',memory.dispatch(self.c,'Harness',role))
            self.assertEqual('voice' in memory.dispatch(self.c,'Harness',role),role=='口播')
            self.assertEqual('evidence' in memory.dispatch(self.c,'绿泡泡',role),role in ('编导','质检'))
    def test_scopes(self):
        self.key = self.c.execute(
            "INSERT INTO rules VALUES(NULL,'Harness','剪辑','对听','读屏','启用')"
        ).lastrowid
        self.assertEqual(memory.dispatch(self.c,'Harness','剪辑')['rules'][0]['id'], self.key)
        for project,role in [('绿泡泡','剪辑'),('Harness','选题')]:
            self.assertFalse(memory.dispatch(self.c,project,role)['rules'])
    def test_real_job(self):
        import desk,tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td, patch.object(desk,'DATA',Path(td)),patch.object(desk.pool,'submit'):
            desk.setup()
            from contextlib import closing
            with closing(desk.db()) as c:
                memory.setup(c)
                line=desk.presets()['harness']['line']
                c.execute("INSERT INTO events VALUES('harness','Harness','已选',?)",(line,))
                key=memory.propose(c,'Harness','剪辑','对听')
                memory.approve(c,key,'读屏')
                first=desk.series()
                c.execute("UPDATE jobs SET state='完成' WHERE id=?",(first['id'],))
                memory.withdraw(c,key)
                desk.series()
                new,old=desk.jobs()
                self.assertEqual(json.loads(new['spec'])['editor'],[])
                self.assertEqual(json.loads(old['spec'])['editor'][0]['advice'],'对听')
    def test_withdraw(self):
        self.key=memory.propose(self.c,'Harness','剪辑','对听')
        def read():return memory.dispatch(self.c,'Harness','剪辑')['rules']
        self.assertFalse(read())
        with self.assertRaises(ValueError):memory.approve(self.c,self.key,' ')
        memory.approve(self.c,self.key,'读屏')
        self.assertEqual(read()[0]['id'],self.key)
        memory.withdraw(self.c,self.key)
        self.assertFalse(read())
        with self.assertRaises(ValueError):memory.approve(self.c,self.key,'读屏')
        self.assertIn('对听',self.c.execute('SELECT context FROM dispatch WHERE id=2').fetchone()[0])

    def test_register_scope_and_ab_injection(self):
        memory.register_scope(self.c, '新品评测', 'product', '只展示实测录屏')
        ctx = memory.dispatch(self.c, '新品评测', '编导')
        self.assertEqual(ctx['template'], 'product')
        self.assertEqual(ctx['evidence'], '只展示实测录屏')

        key = memory.propose(self.c, 'Harness', '编导', '每镜不超过24字')
        before = memory.ab_prompt(self.c, 'Harness', '编导', '请拆两个镜头')
        self.assertEqual(before['without_memory'], before['with_memory'])
        self.assertEqual(before['rule_ids'], [])

        memory.approve(self.c, key, '报错原话必须完整保留')
        after = memory.ab_prompt(self.c, 'Harness', '编导', '请拆两个镜头')
        self.assertEqual(after['rule_ids'], [key])
        self.assertIn('每镜不超过24字', after['with_memory'])
        self.assertIn('报错原话必须完整保留', after['with_memory'])
