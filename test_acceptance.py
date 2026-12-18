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

    def sales_setup(self):
        status, headers, _ = self.request('POST', '/setup', urlencode({
            'name': '管理员甲', 'username': 'admin', 'password': 'AdminPassword2026!',
        }))
        self.assertEqual(status, 303)
        return dict(headers)['Set-Cookie'].split(';')[0]

    def sales_read(self, path, cookie):
        status, _, body = self.request('GET', path, cookie=cookie)
        self.assertEqual(status, 200, body)
        return body

    def submit(self, path, cookie, **values):
        body = self.sales_read('/', cookie)
        csrf = body.split('name="csrf" value="', 1)[1].split('"', 1)[0]
        return self.request('POST', path, self.form(csrf, **values), cookie)

    def save(self, path, cookie, **values):
        status, headers, body = self.submit(path, cookie, **values)
        self.assertEqual(status, 303, body)
        return dict(headers)['Location']

    def test_sales_flow_and_audit(self):
        admin = self.sales_setup()
        customer = self.save('/sales/customers', admin, name='青禾制造')
        contact = self.save(customer + '/contacts', admin, name='张经理', phone='12345678')
        self.save(contact, admin, name='张经理', position='采购主管', email='buyer@example.test')
        self.assertIn('buyer@example.test', self.sales_read(customer, admin))

        opportunity = self.save(customer + '/opportunities', admin, name='数字化项目', stage='lead')
        draft = dict(name='实施报价', amount='113000.00', currency='CNY', tax_rate='13',
                     status='draft', valid_until='2027-01-15')
        quote = self.save(opportunity + '/quotes', admin, **draft)
        self.save(quote, admin, **(draft | {'status': 'sent'}))
        quote_page = self.sales_read(quote, admin)
        for value in (customer, opportunity, '青禾制造', '数字化项目', '100000.00 CNY',
                      '13000.00 CNY', '状态 草稿 → 已发送'):
            self.assertIn(value, quote_page)

        fields = dict(name='实施合同', number='HT-001', amount='113000.00', currency='CNY',
                      tax_rate='13', starts_on='2027-01-01', ends_on='2027-06-30',
                      terms='按里程碑交付\n验收后付款')
        status, _, body = self.submit(opportunity + '/contracts', admin, **fields)
        self.assertEqual(status, 400)
        self.assertIn('赢单', body)
        self.save(opportunity, admin, name='数字化项目', stage='won')

        for invalid in ({'tax_rate': '101'}, {'amount': '113000.001'}, {'ends_on': '2026-02-29'},
                        {'ends_on': '2026-12-31'}, {'currency': '人民币'}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.submit(opportunity + '/contracts', admin, **(fields | invalid))[0], 400)
        contract = self.save(opportunity + '/contracts', admin, **fields)
        first = self.save(contract + '/payment_milestones', admin,
                          name='首付款', amount='40000', due_on='2027-01-15')
        self.save(first, admin, name='首付款', amount='50000', due_on='2027-01-15')
        self.assertEqual(self.submit(contract + '/payment_milestones', admin,
                                     name='超额尾款', amount='63000.01', due_on='2027-07-15')[0], 400)
        self.save(contract + '/payment_milestones', admin, name='验收尾款', amount='63000', due_on='2027-07-15')
        self.assertEqual(self.submit(contract, admin, **(fields | {'amount': '112999.99'}))[0], 400)
        self.assertEqual(self.submit(contract, admin, **(fields | {'currency': 'USD'}))[0], 400)
        self.assertEqual(self.submit(opportunity, admin, name='数字化项目', stage='lost')[0], 400)
        page = self.sales_read(contract, admin)
        for value in (customer, opportunity, 'HT-001', '113000.00', '2027-01-01', '2027-06-30',
                      '按里程碑交付\n验收后付款', '首付款', '50000.00', '验收尾款', '63000.00', '尚未分配 0.00'):
            self.assertIn(value, page)
        for label in ('创建联系人', '更新联系人', '创建报价', '更新报价', '创建合同',
                      '阶段 线索 → 赢单', '金额 40000.00 → 50000.00', '管理员甲'):
            self.assertIn(label, self.sales_read('/audit', admin))

    def team_cookies(self, admin):
        self.save('/catalog/departments', admin, name='销售部', branch_id=1)
        self.save('/catalog/departments', admin, name='财务部', branch_id=1)
        # Use the normal login page with pre-activated test accounts.
        users = [('lead', 'manager', 2, None), ('owner', 'employee', 2, None),
                 ('report', 'employee', 3, 2), ('outside', 'employee', 3, None)]
        with store.transaction(self.db, write=True) as db:
            for username, role, department, manager in users:
                employee_id = db.execute('''INSERT INTO employees(number, name, department_id, position_id, manager_id)
                    VALUES (?, ?, ?, 1, ?)''', (username, username, department, manager)).lastrowid
                account_id = store.create_account(db, employee_id, username, role, 'TestPassword2026!', 1)
                db.execute('UPDATE accounts SET must_change=0 WHERE id=?', (account_id,))
        cookies = {}
        for username, *_ in users:
            status, headers, _ = self.request('POST', '/login', urlencode({
                'username': username, 'password': 'TestPassword2026!',
            }))
            self.assertEqual(status, 303)
            cookies[username] = dict(headers)['Set-Cookie'].split(';')[0]
        return (cookies['owner'], cookies['lead'], cookies['report'], cookies['outside'])

    def test_sales_customer_scope_protects_the_entire_record_chain(self):
        admin = self.sales_setup()
        owner, manager, report, outside = self.team_cookies(admin)
        customer = self.save('/sales/customers', owner, name='权限样例客户')
        contact = self.save(customer + '/contacts', owner, name='联系人甲')
        opportunity = self.save(customer + '/opportunities', owner, name='样例商机', stage='won')
        quote = self.save(opportunity + '/quotes', owner, name='样例报价', amount='100',
                          currency='CNY', tax_rate='0', status='draft')
        contract = self.save(opportunity + '/contracts', owner, name='样例合同', amount='100',
                             currency='CNY', tax_rate='0', starts_on='2027-01-01', ends_on='2027-01-31')
        payment = self.save(contract + '/payment_milestones', owner,
                            name='节点甲', amount='100', due_on='2027-01-31')
        self.assertIn('权限样例客户', self.sales_read('/sales', manager))
        self.assertNotIn('权限样例客户', self.sales_read('/sales', outside))
        for path in (customer, contact, opportunity, quote, contract, payment):
            self.sales_read(path, manager)
            self.assertEqual(self.request('GET', path, cookie=outside)[0], 404)
            self.assertEqual(self.submit(path, outside, name='无权修改')[0], 404)
        self.assertEqual(self.request('GET', customer, cookie=report)[0], 404)
        self.assertEqual(self.submit(customer + '/contacts', outside, name='无权添加')[0], 404)
        self.assertEqual(self.submit(customer, owner, name='越权分配', owner_id=5)[0], 400)
        self.assertEqual(self.submit(customer, manager, name='超范围转交', owner_id=5)[0], 400)
        self.assertEqual(self.request('POST', customer, urlencode({'name': '缺少令牌'}), owner)[0], 403)
        self.assertEqual(self.request('GET', '/audit', cookie=owner)[0], 404)

        self.save(customer, manager, name='权限样例客户', owner_id=4)
        self.assertEqual(self.request('GET', payment, cookie=owner)[0], 404)
        self.assertIn('节点甲', self.sales_read(payment, report))
        self.assertIn('节点甲', self.sales_read(payment, manager))
        self.assertIn('负责人 #3 → #4', self.sales_read('/audit', admin))

    def make_contract(self, cookie):
        customer = self.save('/sales/customers', cookie, name='青禾制造')
        opportunity = self.save(customer + '/opportunities', cookie, name='排产系统', stage='won')
        return self.save(opportunity + '/contracts', cookie, name='系统实施合同', terms='保密条款',
                         amount='13579.12', currency='CNY', tax_rate='6',
                         starts_on='2027-01-01', ends_on='2027-12-31')

    def test_project_templates_plan_and_upgrade(self):
        admin = self.sales_setup()
        contract = self.make_contract(admin)
        with store.transaction(self.db, write=True) as db:
            for table in ('project_milestones', 'project_stages', 'project_members', 'projects', 'project_templates'):
                db.execute(f'DROP TABLE {table}')
        store.initialize(self.db)
        self.assertIn('标准交付', self.sales_read(contract, admin))
        for stages in ('  ', '启动\n 启动'):
            self.assertEqual(self.submit('/projects/templates', admin, name='试点', stages=stages)[0], 400)
        self.save('/projects/templates', admin, name='试点', stages='调研\r\n方案评审\r\n上线')
        fields = dict(name='产线试点', planned_hours='125.25', status='active', template_id=2)
        for invalid in ({'status': 'bad'}, {'template_id': 99}, {'planned_hours': '-2'}, {'planned_hours': '1.201'}):
            self.assertEqual(self.submit(contract + '/projects', admin, **(fields | invalid))[0], 400)
        project = self.save(contract + '/projects', admin, **fields)
        self.assertIn(project, self.sales_read(contract, admin))
        self.save('/projects/templates/2', admin, name='试点二期', stages='首次访谈\n交付评审')
        store.initialize(self.db)
        page = self.sales_read(project, admin)
        for value in ('阶段 1 · 调研', '阶段 2 · 方案评审', '阶段 3 · 上线', '青禾制造', '系统实施合同', contract):
            self.assertIn(value, page)
        self.assertNotIn('首次访谈', page)
        other = self.save(contract + '/projects', admin, **(fields | {'name': '二期'}))
        self.assertIn('阶段 1 · 首次访谈', self.sales_read(other, admin))
        self.save(project, admin, name='产线试点', planned_hours='150.5', status='paused')
        self.assertIn('已暂停 · 计划 150.50 小时', self.sales_read('/projects', admin))
        stage = project + '/stages/1'
        self.assertEqual(self.submit(other + '/stages/1', admin, status='done')[0], 404)
        milestone = dict(name='需求确认', due_on='2027-02-28', status='planned')
        self.assertEqual(self.submit(stage + '/milestones', admin, **(milestone | {'due_on': '2027-02-29'}))[0], 400)
        self.save(stage + '/milestones', admin, **milestone)
        self.assertEqual(self.submit(project + '/stages/2/milestones/1', admin, status='done')[0], 404)
        self.save(stage + '/milestones/1', admin, name='需求签字', due_on='2027-03-01', status='done')
        self.assertIn('里程碑 · 需求签字 · 2027-03-01', self.sales_read(project, admin))

    def test_project_cross_department_and_handover(self):
        admin = self.sales_setup()
        sales_owner, manager, report, outside = self.team_cookies(admin)
        contract = self.make_contract(sales_owner)
        fields = dict(name='设备交付', planned_hours='80', status='active', template_id=1)
        self.assertEqual(self.submit(contract + '/projects', sales_owner, **fields)[0], 403)
        self.assertEqual(self.submit(self.make_contract(outside) + '/projects', manager, **fields)[0], 404)
        self.assertEqual(self.submit('/projects/templates', manager, name='模板', stages='开工')[0], 403)
        project = self.save(contract + '/projects', manager, **fields)
        other = self.save(contract + '/projects', manager, **(fields | {'name': '其他项目'}))
        stage = project + '/stages/1'
        self.assertNotIn('设备交付', self.sales_read('/projects', outside))
        self.assertEqual(self.request('GET', project, cookie=outside)[0], 404)
        self.assertEqual(self.submit(stage, outside, status='done')[0], 404)
        self.assertEqual(self.request('POST', project + '/members', 'number=outside', manager)[0], 403)
        self.save(project + '/members', manager, number='outside')
        self.save(project + '/members', manager, number='report')
        self.assertEqual(self.submit(project + '/members', manager, number='outside')[0], 400)
        self.assertIn('设备交付', self.sales_read('/projects', outside))
        page = self.sales_read(project, outside)
        for value in ('保密条款', '13579.12', contract, '确认变更', '保存项目'):
            self.assertNotIn(value, page)
        for path in (contract, other, '/employees/2'):
            self.assertEqual(self.request('GET', path, cookie=outside)[0], 404)
        for path in (project, stage, project + '/members', project + '/owner', stage + '/milestones'):
            self.assertEqual(self.submit(path, outside, status='done')[0], 403)
        self.assertEqual(self.submit(stage, manager, owner_id=3, status='active')[0], 400)
        self.save(stage, manager, status='done')
        for name, owner_id, status in [('已签收', 2, 'done'), ('待调试', 2, 'active'), ('待核对', 4, 'planned')]:
            self.save(stage + '/milestones', manager, name=name, owner_id=owner_id, status=status, due_on='2027-04-01')
        task = stage + '/milestones/3'
        self.assertEqual(self.submit(task, report, owner_id=2, status='done')[0], 403)
        self.save(task, report, status='active')
        self.assertEqual(self.submit(project + '/members/remove', manager, employee_id=4)[0], 400)
        self.save(project + '/owner', manager, previous_owner_id=2, owner_id=5, transfer=1)
        self.assertEqual(self.request('GET', project, cookie=manager)[0], 404)
        page = self.sales_read(project, outside)
        for value in ('已签收 · 2027-04-01 · 负责人 lead（原成员 #2） · 已完成',
                      '待调试 · 2027-04-01 · 负责人 outside · outside · 进行中',
                      '待核对 · 2027-04-01 · 负责人 report · report · 进行中',
                      '转交未完成待办 3 项', '变更项目负责人', '负责人 #2 lead · lead → #5 outside · outside'):
            self.assertIn(value, page)
        self.assertIn('变更项目负责人', self.sales_read('/audit', admin))
        self.assertEqual(self.submit(project + '/owner', admin, previous_owner_id=2, owner_id=4, transfer=1)[0], 400)
        self.save(project + '/owner', admin, previous_owner_id=5, owner_id=4, transfer=0)
        self.assertIn('原负责人作为成员继续处理 3 项待办', self.sales_read(project, outside))
        self.assertEqual(self.submit(project + '/members', outside, number='owner')[0], 403)
        self.save(stage + '/milestones/2', outside, status='done')
        for i in (2, 3):
            self.save(project + f'/stages/{i}', outside, status='done')
        self.save(project + '/members/remove', report, employee_id=5)
        self.assertEqual(self.request('GET', project, cookie=outside)[0], 404)
        self.assertIn('设备交付', self.sales_read(project, manager))

    def timesheet_setup(self):
        admin = self.sales_setup()
        owner, lead, report, outside = self.team_cookies(admin)
        contract = self.make_contract(admin)
        project = self.save(contract + '/projects', admin, name='车间实施', owner_id=3,
                            planned_hours='48', status='active', template_id=1)
        self.save(project + '/members', owner, number='report')
        return admin, owner, lead, report, outside, project

    def test_weekly_review_history_and_cost_hours(self):
        admin, owner, lead, report, outside, project = self.timesheet_setup()
        with store.transaction(self.db, write=True) as db:
            db.execute('DROP VIEW approved_project_hours')
            db.execute('DROP TABLE time_entries')
            db.execute('DROP TABLE timesheets')
        store.initialize(self.db)
        page = self.sales_read('/timesheets?week=2027-04-30', report)
        self.assertIn('2027-04-26 至 2027-05-02', page)
        self.assertIn('车间实施', page)
        fields = {'hours_2027-04-30': '8', 'description_2027-04-30': '现场培训',
                  'hours_2027-05-01': '1.25', 'description_2027-05-01': '调试'}
        sheet = self.save('/timesheets', report, project_id=1, week_start='2027-04-26', **fields)
        review = sheet + '/review'
        resubmit = sheet + '/resubmit'
        april = '/timesheets/monthly?month=2027-04'
        self.assertIn(sheet, self.sales_read('/timesheets', owner))
        self.assertIn('待我核准', self.sales_read('/timesheets', lead))
        self.assertIn('待核准 · 合计 9.25 小时', self.sales_read(sheet, owner))
        self.assertIn('已核准 0.00 小时', self.sales_read(project, owner))
        self.assertEqual(self.submit(review, owner, decision='returned', revision=1)[0], 400)
        self.save(review, owner, decision='returned', revision=1, comment='扣除午休')
        page = self.sales_read(sheet, report)
        self.assertIn('扣除午休', page)
        self.assertIn('修改后重提', page)
        self.assertIn('已核准合计 0.00 小时', self.sales_read(april, admin))
        self.assertEqual(self.submit(resubmit, owner, revision=1, **fields)[0], 403)
        fields['hours_2027-04-30'] = '7.10'
        self.assertEqual(self.save(resubmit, report, revision=1, **fields), sheet)
        self.assertEqual(self.submit(review, lead, decision='approved', revision=1)[0], 400)
        self.save(review, lead, decision='approved', revision=2, comment='核对完成')
        self.assertEqual(self.submit(review, owner, decision='returned', revision=2, comment='迟到')[0], 400)
        self.assertEqual(self.submit(resubmit, report, revision=2, **fields)[0], 400)
        store.initialize(self.db)
        page = self.sales_read(sheet, report)
        for value in ('提交周工时', '8.00 小时', '退回周工时', '扣除午休', '重提周工时',
                      '核准周工时', '核对完成', '已核准 · 合计 8.35 小时'):
            self.assertIn(value, page)
        self.assertIn('核准周工时', self.sales_read('/audit', admin))
        self.assertIn('已核准 8.35 小时', self.sales_read(project, owner))
        for cookie in (admin, report, owner, lead):
            self.assertIn('已核准合计 7.10 小时', self.sales_read(april, cookie))
        self.assertIn('已核准合计 1.25 小时', self.sales_read('/timesheets/monthly?month=2027-05', lead))
        self.assertNotIn('车间实施', self.sales_read(april, outside))

    def test_timesheet_scope_validation_and_owner_change(self):
        admin, owner, lead, report, outside, project = self.timesheet_setup()
        fields = {'project_id': 1, 'week_start': '2027-04-26',
                  'hours_2027-04-30': '8', 'description_2027-04-30': '系统联调'}
        for change in ({'week_start': '2027-02-29'}, {'week_start': '2027-05-03'},
                       {'hours_2027-05-03': '2', 'description_2027-05-03': '跨周调试'},
                       {'hours_2027-04-30': '0'}, {'hours_2027-04-30': '1.001'},
                       {'hours_2027-04-30': '24.01'}, {'description_2027-04-30': ' '}):
            self.assertEqual(self.submit('/timesheets', report, **(fields | change))[0], 400)
        self.assertEqual(self.request('GET', '/timesheets/monthly?month=2027-13', cookie=report)[0], 400)
        self.assertEqual(self.submit('/timesheets', outside, **fields)[0], 403)
        self.assertEqual(self.request('POST', '/timesheets', urlencode(fields), report)[0], 403)
        sheet = self.save('/timesheets', owner, **fields)
        self.assertEqual(self.submit('/timesheets', owner, **fields)[0], 400)
        review = sheet + '/review'
        self.assertEqual(self.request('GET', sheet, cookie=report)[0], 404)
        self.assertEqual(self.submit(review, outside, decision='approved', revision=1)[0], 404)
        for cookie in (admin, owner, lead):
            self.assertNotIn('>核准</button>', self.sales_read(sheet, cookie))
            self.assertEqual(self.submit(review, cookie, decision='approved', revision=1)[0], 403)
        second = self.save('/timesheets', report, **fields)
        self.save(project + '/members', owner, number='outside')
        self.save(project + '/owner', owner, previous_owner_id=3, owner_id=5, transfer=1)
        self.assertEqual(self.submit(second + '/review', owner, decision='approved', revision=1)[0], 404)
        self.save(second + '/review', outside, decision='approved', revision=1)
        self.assertIn('已核准 8.00 小时', self.sales_read(project, outside))
        self.save(self.make_contract(admin) + '/projects', admin, owner_id=4, name='数据项目',
                  planned_hours='10', status='active', template_id=1)
        fields['project_id'] = 2
        fields['hours_2027-04-30'] = '16.01'
        self.assertEqual(self.submit('/timesheets', report, **fields)[0], 400)
        fields['hours_2027-04-30'] = '16'
        self.save('/timesheets', report, **fields)
        self.assertIn('已核准合计 8.00 小时', self.sales_read('/timesheets/monthly?month=2027-04', admin))

    def test_upgrade_preserves_existing_accounts_and_records(self):
        old_db = Path(self.tmp.name) / 'legacy.sqlite3'
        schema = Path(store.__file__).with_name('schema.sql').read_text(encoding='utf-8')
        with closing(store.connect(old_db)) as db:
            db.executescript(schema.split('CREATE TABLE IF NOT EXISTS customers', 1)[0])
            store.bootstrap(db, 'legacy', '旧管理员', 'LegacyPassword2026!')
            db.execute("UPDATE company SET name='原企业' WHERE id=1")
            token = store.new_session(db, 1)
        store.initialize(old_db)
        self.server.database = old_db
        admin = f'wood_session={token}'
        self.assertIn('原企业', self.sales_read('/', admin))
        self.assertIn('旧管理员', self.sales_read('/', admin))
        self.assertIn('创建账号', self.sales_read('/audit', admin))
        customer = self.save('/sales/customers', admin, name='升级后新增')
        store.initialize(old_db)
        self.assertIn('升级后新增', self.sales_read(customer, admin))

if __name__=='__main__': unittest.main(verbosity=2)
