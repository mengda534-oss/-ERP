import http.client
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode

import app
import store

class Acceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'erp.sqlite3'
        store.initialize(self.db)
        self.server = app.ERPServer(('127.0.0.1', 0), self.db)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
    def tearDown(self):
        self.client.close(); self.server.shutdown(); self.server.server_close(); self.thread.join(); self.tmp.cleanup()
    def request(self, method, path, data=None, cookie=None):
        headers = {}
        if data is not None:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
            headers['Content-Length'] = str(len(data.encode()))
        if cookie: headers['Cookie'] = cookie
        self.client.request(method,path,data,headers)
        response=self.client.getresponse(); return response.status,response.getheaders(),response.read().decode()
    def form(self, csrf, **values): return urlencode({'csrf':csrf,**values})
    def test_setup_login_scope_disable_audit(self):
        status,_,body=self.request('GET','/')
        self.assertEqual(status,200); self.assertIn('建立管理员账号',body)
        status,headers,_=self.request('POST','/setup','name=Admin&username=admin&password=StartPassword2026%21')
        self.assertEqual(status,303); admin=next(v for k,v in headers if k=='Set-Cookie').split(';')[0]
        _,_,body=self.request('GET','/',cookie=admin); csrf=body.split('name="csrf" value="')[1].split('"')[0]
        self.assertEqual(self.request('POST','/catalog/departments',self.form(csrf,name='交付部',branch_id='1'),admin)[0],303)
        self.assertEqual(self.request('POST','/catalog/positions',self.form(csrf,name='项目经理'),admin)[0],303)
        self.assertEqual(self.request('POST','/employees',self.form(csrf,number='E-001',name='经理甲',department_id=1,position_id=1),admin)[0],303)
        self.assertEqual(self.request('POST','/catalog/departments',self.form(csrf,name='财务部',branch_id='1'),admin)[0],303)
        self.assertEqual(self.request('POST','/employees',self.form(csrf,number='E-002',name='员工乙',department_id=1,position_id=1,manager_id=2),admin)[0],303)
        self.assertEqual(self.request('POST','/employees',self.form(csrf,number='E-003',name='财务丙',department_id=2,position_id=1),admin)[0],303)
        self.assertEqual(self.request('POST','/catalog/branches',self.form(csrf,name='杭州分部'),admin)[0],303)
        self.assertEqual(self.request('POST','/catalog/departments',self.form(csrf,name='杭州部',branch_id='2'),admin)[0],303)
        self.assertEqual(self.request('POST','/employees',self.form(csrf,number='E-004',name='杭州丁',department_id=3,position_id=1),admin)[0],303)
        self.assertEqual(self.request('POST','/accounts/2',self.form(csrf,username='manager1',role='manager',password='ManagerPassword2026!'),admin)[0],303)
        status,headers,_=self.request('POST','/login','username=manager1&password=ManagerPassword2026%21'); self.assertEqual(status,303)
        manager=next(v for k,v in headers if k=='Set-Cookie').split(';')[0]
        self.assertEqual(self.request('GET','/',cookie=manager)[0],303)
        _,_,body=self.request('GET','/password',cookie=manager); csrf=body.split('name="csrf" value="')[1].split('"')[0]
        self.assertEqual(self.request('POST','/password',self.form(csrf,current='',password='PersonalPassword2026!',confirm='PersonalPassword2026!'),manager)[0],303)
        status,headers,_=self.request('POST','/login','username=manager1&password=PersonalPassword2026%21'); self.assertEqual(status,303)
        manager=next(v for k,v in headers if k=='Set-Cookie').split(';')[0]
        _,_,body=self.request('GET','/',cookie=manager); self.assertIn('经理甲',body); self.assertIn('员工乙',body); self.assertNotIn('财务丙',body)
        self.assertEqual(self.request('GET','/audit',cookie=manager)[0],404)
        status,_,body=self.request('GET','/employees/4',cookie=manager); self.assertEqual(status,404); self.assertIn('无法查看此员工',body)
        _,_,body=self.request('GET','/',cookie=admin); csrf=body.split('name="csrf" value="')[1].split('"')[0]
        self.assertEqual(self.request('POST','/accounts/2',self.form(csrf,username='manager1',role='manager',enabled=0),admin)[0],303)
        status,_,body=self.request('GET','/',cookie=manager)
        self.assertEqual(status,200)
        self.assertIn('个人账号',body)
        with closing(store.connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT enabled FROM accounts WHERE id=2').fetchone()[0],0)
            self.assertGreater(db.execute('SELECT COUNT(*) FROM audit').fetchone()[0],5)
        status,_,body=self.request('GET','/audit',cookie=admin)
        self.assertEqual(status,200)
        self.assertIn('操作人',body); self.assertIn('变更摘要',body)
        self.assertIn('登录名',body); self.assertIn('员工编号',body)
    def test_account_scope_and_last_admin(self):
        _,headers,_=self.request('POST','/setup','name=Admin&username=admin&password=StartPassword2026%21')
        token=next(v for k,v in headers if k=='Set-Cookie').split('=')[1].split(';')[0]
        with closing(store.connect(self.db)) as db:
            admin=store.current_account(db,token); self.assertEqual(len(store.employees_visible_to(db,admin)),1)
            with self.assertRaises(store.InputError):
                store.update_account(db,db.execute('SELECT * FROM accounts WHERE id=1').fetchone(),'admin','employee',0,1)
            self.assertFalse(store.verify_password('short','00'*16+':'+'00'*32))

if __name__=='__main__': unittest.main(verbosity=2)
