"""Wood ERP organization, commercial and project delivery web application."""
import argparse
from datetime import datetime
import html
import logging
import re
import secrets
import sqlite3
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import projects
import sales
import store
import timesheets

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger(__name__)
DUMMY_HASH = '00' * 16 + ':' + '00' * 32
CATALOGS = {'branches': '分支机构', 'departments': '部门', 'positions': '岗位'}
SALES_RECORD = re.compile(r'/sales/(' + '|'.join(sales.LABELS) + r')/([0-9]{1,18})')
SALES_CREATE = re.compile(SALES_RECORD.pattern + r'/(' + '|'.join(sales.PARENTS) + r')')
PROJECT = re.compile(r'/projects/([0-9]{1,18})')
TIMESHEET = re.compile(r'/timesheets/([0-9]{1,18})')
PROJECT_TASK = re.compile(PROJECT.pattern + r'/stages/([0-9]{1,18})(/milestones(?:/([0-9]{1,18}))?)?')


def esc(value):
    return html.escape(str(value), quote=True)


def field(label, key, value='', kind='text', required=True, limit=80):
    requirement = ' required' if required else ''
    autofill = ' autocomplete="off"' if kind == 'password' else ''
    return (f'<label>{esc(label)}<input name="{esc(key)}" type="{kind}" '
            f'value="{esc(value)}" maxlength="{limit}"{requirement}{autofill}></label>')


def select(label, key, options, value=None, blank=None):
    items = [('', blank)] if blank is not None else []
    items.extend(options)
    choices = ''.join(f'<option value="{esc(k)}" {"selected" if k == value else ""}>{esc(v)}</option>'
                      for k, v in items)
    return f'<label>{esc(label)}<select name="{esc(key)}">{choices}</select></label>'


def form(path, content, button, account=None):
    csrf = f'<input type="hidden" name="csrf" value="{esc(account["csrf"])}">' if account else ''
    submit = f'<button>{esc(button)}</button>' if button else ''
    return f'<form method="post" action="{esc(path)}">{csrf}{content}{submit}</form>'


def panel(title, content):
    return f'<section class="panel"><h2>{esc(title)}</h2>{content}</section>'


def layout(title, content, account=None):
    nav = ''
    if account:
        audit_link = '<a href="/audit">操作审计</a>' if account['role'] == 'admin' else ''
        nav = (f'<nav><a href="/">人员目录</a><a href="/sales">客户与商机</a>'
               f'<a href="/projects">项目交付</a><a href="/timesheets">周工时</a>'
               f'{audit_link}<a href="/password">修改密码</a>'
               f'{form("/logout", "", "退出", account)}'
               f'<span>{esc(account["name"])} · {store.ROLES[account["role"]]}</span></nav>')
    return (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<link rel="stylesheet" href="/app.css"><title>{esc(title)} · 伍德智营 ERP</title></head>'
            f'<body><header><a class="brand" href="/">伍德智营 ERP</a>{nav}</header>'
            f'<main><h1>{esc(title)}</h1>{content}</main></body></html>')


class ERPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, database, allow_setup=True):
        super().__init__(address, Handler)
        self.database = database
        self.allow_setup = allow_setup


class Handler(BaseHTTPRequestHandler):
    server: ERPServer
    timeout = 15

    def log_message(self, fmt, *args):
        LOG.info('%s - %s', self.address_string(), fmt % args)

    def send(self, code, content=b'', content_type='text/html; charset=utf-8', **headers):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        for key, value in headers.items():
            self.send_header(key.replace('_', '-'), value)
        self.end_headers()
        if content:
            self.wfile.write(content)

    def render(self, title, content, account=None, code=200):
        self.send(code, layout(title, content, account).encode())

    def redirect(self, path, token=None):
        headers = {'Location': path}
        if token is not None:
            age = store.SESSION_LIFETIME if token else 0
            headers['Set_Cookie'] = f'wood_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'
        self.send(HTTPStatus.SEE_OTHER, **headers)

    def token(self):
        try:
            morsel = SimpleCookie(self.headers.get('Cookie', '')).get('wood_session')
        except CookieError:
            return ''
        return morsel.value if morsel else ''

    def read_form(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise store.InputError('表单长度无效。') from None
        if not 0 < size <= 32768 or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            raise store.InputError('表单格式或长度无效。')
        return {k: values[-1] for k, values in parse_qs(
            self.rfile.read(size).decode('utf-8'), keep_blank_values=True, max_num_fields=32,
        ).items()}

    def setup_available(self, db):
        return self.server.allow_setup and not db.execute('SELECT 1 FROM accounts LIMIT 1').fetchone()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/health':
            self.send(200, b'ok', 'text/plain; charset=utf-8')
            return
        if path == '/app.css':
            self.send(200, (ROOT / 'static' / 'app.css').read_bytes(), 'text/css; charset=utf-8')
            return
        with store.transaction(self.server.database) as db:
            account = store.current_account(db, self.token())
            if not account:
                if path in ('/', '/login'):
                    self.login_page(db)
                else:
                    self.redirect('/login')
                return
            if account['must_change'] and path != '/password':
                self.redirect('/password')
                return
            if path == '/password':
                title = '设置个人密码' if account['must_change'] else '修改密码'
                inputs = (field('当前密码', 'current', kind='password', limit=128)
                          + field('新密码（至少 12 个字符）', 'password', kind='password', limit=128)
                          + field('确认密码', 'confirm', kind='password', limit=128))
                self.render(title, panel(title, form('/password', inputs, '保存密码', account)), account)
            elif path == '/':
                self.home(db, account)
            elif path == '/audit' and account['role'] == 'admin':
                self.audit_page(db, account)
            elif path == '/sales' or SALES_RECORD.fullmatch(path):
                self.sales_page(db, account, path)
            elif path == '/projects':
                self.projects_page(db, account)
            elif path in ('/timesheets', '/timesheets/monthly'):
                query = parse_qs(urlsplit(self.path).query)
                today = datetime.now().date().isoformat()
                try:
                    if path == '/timesheets':
                        dates = timesheets.week_dates(query.get('week', [today])[0])
                        self.timesheets_page(db, account, dates)
                    else:
                        self.monthly_page(db, account, query.get('month', [today[:7]])[0])
                except store.InputError as error:
                    self.failure(400, str(error))
            elif match := TIMESHEET.fullmatch(path):
                try:
                    self.timesheet_page(db, account, timesheets.get_visible(db, account, int(match[1])))
                except timesheets.SheetNotFound:
                    self.failure(404, '找不到该工时表。')
            elif match := PROJECT.fullmatch(path):
                try:
                    self.project_page(db, account, projects.get_visible(db, account, int(match[1])))
                except projects.ProjectNotFound:
                    self.failure(404, '找不到该项目。')
            elif match := re.fullmatch(r'/employees/([0-9]{1,18})', path):
                self.employee_page(db, account, int(match[1]))
            else:
                self.failure(404, '找不到该页面。')

    def login_page(self, db):
        if self.setup_available(db):
            title = '建立管理员账号'
            inputs = field('管理员姓名', 'name') + field('登录名', 'username', limit=40)
            inputs += field('密码（至少 12 个字符）', 'password', kind='password', limit=128)
            content = form('/setup', inputs, '建立账号')
        else:
            title = '登录'
            inputs = field('登录名', 'username', limit=40) + field('密码', 'password', kind='password', limit=128)
            content = form('/login', inputs, '登录')
        self.render(title, panel('个人账号', content))

    def home(self, db, account):
        company = db.execute('SELECT name FROM company WHERE id=1').fetchone()[0]
        rows = store.employees_visible_to(db, account)
        people = ''.join(f'<li><a href="/employees/{e["id"]}">{esc(e["name"])}</a>'
                         f'<span>{esc(e["number"])} · {esc(e["branch"])} / {esc(e["department"])} · {esc(e["position"])}</span></li>'
                         for e in rows)
        content = panel('人员目录', f'<ul class="people">{people}</ul>')
        if account['role'] == 'admin':
            company_form = form('/company', field('企业名称', 'name', company), '保存企业', account)
            content += panel('企业', company_form)
            catalogs = ''
            for table, label in CATALOGS.items():
                editors = form(f'/catalog/{table}', self.catalog_fields(db, table), f'新增{label}', account)
                for row in db.execute(f'SELECT * FROM {table} ORDER BY id'):
                    edit_path = f'/catalog/{table}/{row["id"]}'
                    editors += (f'<details><summary>{esc(row["name"])}</summary>'
                                f'{form(edit_path, self.catalog_fields(db, table, row), "保存", account)}</details>')
                catalogs += panel(label, editors)
            content += f'<div class="grid">{catalogs}</div>'
            content += panel('新增员工', form('/employees', self.employee_fields(db), '新增员工', account))
        self.render(company, content, account)

    def audit_page(self, db, account):
        rows = db.execute("""SELECT a.at,a.event,a.entity,a.entity_id,a.detail,
            COALESCE(e.name, '系统') AS actor_name, ac.username AS actor_username
            FROM audit a LEFT JOIN accounts ac ON ac.id=a.actor_id
            LEFT JOIN employees e ON e.id=ac.employee_id ORDER BY a.id DESC LIMIT 500""").fetchall()
        labels = {'accounts': '账号', 'employees': '员工', 'branches': '分支机构',
                  'departments': '部门', 'positions': '岗位', 'company': '企业', **sales.LABELS,
                  'projects': '项目', 'project_templates': '阶段模板', 'timesheets': '周工时'}
        records = ''.join(
            '<tr><td>' + esc(datetime.fromtimestamp(row['at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')) + '</td>'
            + '<td>' + esc(row['actor_name'] + (f"（{row['actor_username']}）" if row['actor_username'] else '')) + '</td>'
            + '<td>' + esc(row['event']) + '</td>'
            + '<td>' + esc(labels.get(row['entity'], row['entity']) + (f" #{row['entity_id']}" if row['entity_id'] is not None else '')) + '</td>'
            + '<td>' + esc(row['detail'] or '—') + '</td></tr>' for row in rows)
        table = ('<div class="table-wrap"><table><thead><tr><th>时间</th><th>操作人</th>'
                 '<th>操作</th><th>对象</th><th>变更摘要</th></tr></thead><tbody>'
                 + (records or '<tr><td colspan="5">暂无审计记录</td></tr>') + '</tbody></table></div>')
        self.render('操作审计', panel('最近 500 条操作记录', table), account)

    def sales_page(self, db, account, path):
        scope = {row['id']: f'{row["number"]} · {row["name"]}' for row in store.employees_visible_to(db, account)}
        if path == '/sales':
            entries = [(row, scope[row['owner_id']]) for row in sales.customers_visible(db, scope)]
            content = panel('客户列表', self.sales_links('customers', entries))
            inputs = self.sales_fields('customers', scope, account['employee_id'])
            content += panel('新增客户', form('/sales/customers', inputs, '新增客户', account))
            self.render('客户与商机', content, account)
            return

        table, record_id = SALES_RECORD.fullmatch(path).groups()
        try:
            row = sales.get_visible(db, scope, table, int(record_id))
        except sales.RecordNotFound:
            self.failure(404, '找不到该商务记录。')
            return
        crumbs = ['<a href="/sales">客户与商机</a>']
        parent_table, child = table, row
        parents = []
        while parent_table in sales.PARENTS:
            parent_table, key = sales.PARENTS[parent_table]
            child = sales.get_visible(db, scope, parent_table, child[key])
            parents.append(f'<a href="/sales/{parent_table}/{child["id"]}">{esc(child["name"])}</a>')
        crumbs.extend(reversed(parents))
        content = '<p class="breadcrumbs">' + ' / '.join(crumbs) + '</p>'
        label = sales.LABELS[table]
        if table in ('quotes', 'contracts'):
            net, tax = sales.tax_amounts(row['amount_cents'], row['tax_bps'])
            content += (f'<p>未税金额 {sales.money(net)} {esc(row["currency"])} · '
                        f'税额 {sales.money(tax)} {esc(row["currency"])}</p>')
        inputs = self.sales_fields(table, scope, account['employee_id'], row)
        content += panel(f'{label}资料', form(path, inputs, '保存', account))
        for child_table, (parent_table, _) in sales.PARENTS.items():
            if parent_table == table:
                content += self.sales_children(db, account, table, row, child_table)
        if table == 'contracts':
            content += self.contract_projects(db, account, row, scope)
        content += self.history(db, table, row['id'])
        self.render(f'{label} · {row["name"]}', content, account)

    def history(self, db, table, record_id):
        history = db.execute('''SELECT a.at, a.event, a.detail, COALESCE(e.name, '系统') AS actor
            FROM audit a LEFT JOIN accounts ac ON ac.id=a.actor_id
            LEFT JOIN employees e ON e.id=ac.employee_id
            WHERE a.entity=? AND a.entity_id=? ORDER BY a.id DESC''', (table, record_id))
        entries = ''.join(f'<li><strong>{esc(item["event"])}</strong> · {esc(item["actor"])} · '
                          f'<time>{datetime.fromtimestamp(item["at"]):%Y-%m-%d %H:%M:%S}</time>'
                          f'<p>{esc(item["detail"])}</p></li>' for item in history)
        return panel('变更历史', f'<ul class="sales-history">{entries}</ul>' if entries else '<p>暂无变更。</p>')

    def sales_links(self, table, entries):
        items = ''.join(f'<li><a href="/sales/{table}/{row["id"]}">{esc(row["name"])}</a>'
                        f'<span>{esc(summary)}</span></li>' for row, summary in entries)
        return f'<ul class="people">{items}</ul>' if items else '<p>暂无记录。</p>'

    def sales_children(self, db, account, table, row, child_table):
        records = sales.children(db, child_table, row['id'])
        if child_table == 'contacts':
            entries = [(child, ' · '.join(filter(None, (child['position'], child['phone'], child['email']))))
                       for child in records]
        elif child_table == 'opportunities':
            entries = [(child, sales.STAGES[child['stage']]) for child in records]
        elif child_table == 'payment_milestones':
            entries = [(child, f'{child["due_on"]} · {sales.money(child["amount_cents"])} {row["currency"]}')
                       for child in records]
        else:
            entries = [(child, f'{sales.money(child["amount_cents"])} {child["currency"]} · '
                       + (sales.QUOTE_STATUSES[child['status']] if child_table == 'quotes' else child['ends_on']))
                       for child in records]
        content = self.sales_links(child_table, entries)
        label = sales.LABELS[child_table]
        can_create = True
        if child_table == 'payment_milestones':
            remaining = row['amount_cents'] - sum(child['amount_cents'] for child in records)
            content += f'<p>尚未分配 {sales.money(remaining)} {esc(row["currency"])}</p>'
            can_create = remaining > 0
        if child_table == 'contracts' and row['stage'] != 'won':
            content += '<p>商机标记为赢单后可新增合同。</p>'
            can_create = False
        if can_create:
            inputs = self.sales_fields(child_table)
            path = f'/sales/{table}/{row["id"]}/{child_table}'
            content += f'<details><summary>新增{label}</summary>{form(path, inputs, "新增" + label, account)}</details>'
        return panel(label, content)

    def sales_fields(self, table, scope=None, viewer_id=None, row=None):
        def get(key, default=''):
            return row[key] if row else default

        def input_field(key, label=None, **options):
            return field(label or sales.FIELD_LABELS[key], key, get(key), **options)

        def textarea(key, limit):
            return (f'<label class="wide-field">{sales.FIELD_LABELS[key]}<textarea name="{key}" '
                    f'maxlength="{limit}" rows="3">{esc(get(key))}</textarea></label>')

        inputs = input_field('name', f'{sales.LABELS[table]}名称')
        if table == 'customers' and len(scope) > 1:
            inputs += select('负责人', 'owner_id', list(scope.items()), get('owner_id', viewer_id))
        if table in ('customers', 'opportunities'):
            inputs += textarea('notes', 1000)
        if table == 'contacts':
            inputs += input_field('position', required=False)
            inputs += input_field('phone', kind='tel', required=False, limit=40)
            inputs += input_field('email', kind='email', required=False, limit=120)
        if table == 'opportunities':
            inputs += select('商机阶段', 'stage', list(sales.STAGES.items()), get('stage', 'lead'))
        if table in ('quotes', 'contracts', 'payment_milestones'):
            amount = sales.money(row['amount_cents']) if row else ''
            label = '金额' if table == 'payment_milestones' else '含税金额'
            inputs += field(label, 'amount', amount, limit=15)
        if table in ('quotes', 'contracts'):
            inputs += field('币种', 'currency', get('currency', 'CNY'), limit=3)
            inputs += field('税率（%）', 'tax_rate', sales.money(get('tax_bps', 0)), limit=6)
        if table == 'quotes':
            inputs += select('报价状态', 'status', list(sales.QUOTE_STATUSES.items()), get('status', 'draft'))
            inputs += input_field('valid_until', kind='date', required=False)
        elif table == 'contracts':
            inputs += input_field('number', required=False)
            inputs += input_field('starts_on', kind='date') + input_field('ends_on', kind='date')
            inputs += textarea('terms', 1500)
        elif table == 'payment_milestones':
            inputs += input_field('due_on', kind='date')
        return inputs

    def project_links(self, records):
        items = ''.join(
            f'<li><a href="/projects/{p["id"]}">{esc(p["name"])}</a>'
            f'<span>{esc(p["customer"])} · {esc(p["owner"])} · {projects.STATUSES[p["status"]]} · '
            f'计划 {sales.money(p["planned_hundredths"])} 小时</span></li>' for p in records)
        return f'<ul class="people">{items}</ul>' if items else '<p>暂无项目。</p>'

    def plan_fields(self, project=None):
        name = project['name'] if project else ''
        hours = sales.money(project['planned_hundredths']) if project else '0.00'
        status = project['status'] if project else 'planned'
        return (field('项目名称', 'name', name) + field('计划工时（小时）', 'planned_hours', hours, limit=15)
                + select('交付状态', 'status', projects.STATUSES.items(), status))

    def contract_projects(self, db, account, contract, scope):
        content = self.project_links(projects.visible(db, account, contract_id=contract['id']))
        if account['role'] in ('manager', 'admin'):
            inputs = self.plan_fields()
            inputs += select('阶段模板', 'template_id', self.options(db, 'project_templates'))
            inputs += select('项目负责人', 'owner_id', scope.items(), account['employee_id'])
            path = f'/sales/contracts/{contract["id"]}/projects'
            content += '<details><summary>从合同创建项目</summary>' + form(path, inputs, '创建项目', account) + '</details>'
        return panel('关联项目', content)

    def projects_page(self, db, account):
        content = self.project_links(projects.visible(db, account))
        if account['role'] in ('admin', 'manager'):
            content += '<p class="breadcrumbs">新建项目请进入<a href="/sales">客户与商机</a>，打开对应合同。</p>'
        content = panel('项目列表', content)
        if account['role'] == 'admin':
            templates = ''
            for row in db.execute('SELECT * FROM project_templates ORDER BY name'):
                templates += self.template_editor(account, row)
            content += panel('阶段模板', templates + self.template_editor(account))
        self.render('项目交付', content, account)

    def template_editor(self, account, row=None):
        name = row['name'] if row else ''
        stages = row['stages'] if row else ''
        path = '/projects/templates' + (f'/{row["id"]}' if row else '')
        title = esc(name) + ' · ' + esc(' → '.join(stages.splitlines())) if row else '新增模板'
        inputs = field('模板名称', 'name', name)
        inputs += ('<label class="wide-field">按顺序填写阶段，每行一个。修改仅用于新项目。'
                   f'<textarea name="stages" rows="4" required>{esc(stages)}</textarea></label>')
        return f'<details><summary>{title}</summary>{form(path, inputs, "保存模板", account)}</details>'

    def project_page(self, db, account, project):
        path = f'/projects/{project["id"]}'
        contract = esc(project['contract'])
        if project['can_view_contract']:
            contract = f'<a href="/sales/contracts/{project["contract_id"]}">{contract}</a>'
        content = (f'<p class="breadcrumbs"><a href="/projects">项目交付</a> / '
                   f'{esc(project["customer"])} / {contract}</p>')
        members = projects.team(db, project)
        owner = members[project['owner_id']]
        info = (f'<p>负责人 {esc(owner)} · {projects.STATUSES[project["status"]]} · '
                f'计划 {sales.money(project["planned_hundredths"])} 小时 · '
                f'已核准 {sales.money(timesheets.project_actual(db, project["id"]))} 小时</p>')
        if project['can_manage']:
            info += form(path, self.plan_fields(project), '保存项目', account)
        content += panel('交付计划', info)
        content += self.project_team(db, path, account, project, members)
        stages = db.execute('''SELECT s.*, e.name AS owner_name FROM project_stages s
            JOIN employees e ON e.id=s.owner_id WHERE s.project_id=? ORDER BY s.sequence''', (project['id'],))
        for stage in stages:
            stage_path = f'{path}/stages/{stage["id"]}'
            body = self.task_editor(account, project, members, stage_path, stage)
            milestones = db.execute('''SELECT m.*, e.name AS owner_name FROM project_milestones m
                JOIN employees e ON e.id=m.owner_id WHERE m.stage_id=? ORDER BY m.due_on, m.id''', (stage['id'],))
            milestone_path = stage_path + '/milestones'
            for item in milestones:
                body += self.task_editor(account, project, members, f'{milestone_path}/{item["id"]}', item, True)
            if project['can_manage']:
                body += self.task_editor(account, project, members, milestone_path, None, True)
            content += panel(f'阶段 {stage["sequence"]} · {stage["name"]}', body)
        content += self.history(db, 'projects', project['id'])
        self.render(project['name'], content, account)

    def project_team(self, db, path, account, project, members):
        owner = project['owner_id']
        others = [(key, name) for key, name in members.items() if key != owner]
        content = '<p>' + ('、'.join(esc(name) for _, name in others) or '暂无其他成员。') + '</p>'
        if project['can_manage']:
            inputs = field('员工编号（支持跨部门）', 'number', limit=40)
            content += form(path + '/members', inputs, '添加成员', account)
            if others:
                remove = select('移除成员', 'employee_id', others, blank='请选择成员')
                content += '<details><summary>管理成员</summary>'
                content += form(path + '/members/remove', remove, '移除成员', account) + '</details>'
                count = len(projects.pending(db, project['id'], owner))
                inputs = f'<input type="hidden" name="previous_owner_id" value="{owner}">'
                inputs += select('新负责人', 'owner_id', others, blank='请选择成员')
                inputs += select(f'原负责人未完成待办（{count} 项）', 'transfer',
                                 [('1', '转交给新负责人'), ('0', '由原负责人继续处理')])
                content += '<details><summary>变更项目负责人</summary>'
                content += form(path + '/owner', inputs, '确认变更', account) + '</details>'
        return panel('项目成员', content)

    def task_editor(self, account, project, members, path, item, milestone=False):
        label = '里程碑' if milestone else '阶段'
        title = '新增里程碑'
        options = dict(members)
        if item:
            owner = item['owner_id']
            options.setdefault(owner, f'{item["owner_name"]}（原成员 #{owner}）')
            title = f'负责人 {esc(options[owner])} · {projects.STATUSES[item["status"]]}'
            if milestone:
                title = f'里程碑 · {esc(item["name"])} · {item["due_on"]} · {title}'
            if not project['can_manage'] and owner != account['employee_id']:
                return f'<p>{title}</p>'
        inputs = ''
        if project['can_manage']:
            inputs = field(label + '名称', 'name', item['name'] if item else '')
            if milestone:
                inputs += field('计划日期', 'due_on', item['due_on'] if item else '', kind='date')
            inputs += select('负责人', 'owner_id', options.items(), item['owner_id'] if item else project['owner_id'])
        inputs += select(label + '状态', 'status', projects.STATUSES.items(), item['status'] if item else 'planned')
        button = '保存' + label if project['can_manage'] else '更新状态'
        return f'<details><summary>{title}</summary>{form(path, inputs, button, account)}</details>'

    def timesheets_page(self, db, account, dates):
        content = '<p class="breadcrumbs"><a href="/timesheets/monthly">月度工时汇总</a></p>'
        mine, pending, others = [], [], []
        for sheet in timesheets.visible(db, account):
            link = (f'<li><a href="/timesheets/{sheet["id"]}">{sheet["week_start"]} · '
                    f'{esc(sheet["project"])} · {esc(sheet["employee"])}</a>'
                    f'<span>{sales.money(sheet["total"])} 小时 · {timesheets.STATUSES[sheet["status"]]}</span></li>')
            if sheet['mine']:
                mine.append(link)
            elif sheet['can_review'] and sheet['status'] == 'submitted':
                pending.append(link)
            else:
                others.append(link)
        if pending:
            content += panel('待我核准', '<ul class="people">' + ''.join(pending) + '</ul>')
        choices = timesheets.assignments(db, account['employee_id'])
        if choices:
            picker = ('<form method="get" action="/timesheets">'
                      + field('选择周内任意一天', 'week', dates[0], 'date') + '<button>切换周</button></form>')
            inputs = select('项目', 'project_id', [(k, f'#{k} · {v}') for k, v in choices.items()])
            inputs += f'<input type="hidden" name="week_start" value="{dates[0]}">'
            inputs += self.time_fields(dates, {})
            content += panel(f'填报工时 · {dates[0]} 至 {dates[-1]}',
                             picker + form('/timesheets', inputs, '提交周工时', account))
        else:
            content += panel('填报工时', '<p>加入项目或成为项目负责人后可填报工时。</p>')
        content += panel('我的工时表', '<ul class="people">' + ''.join(mine) + '</ul>' if mine else '<p>暂无填报。</p>')
        if others:
            content += panel('团队工时表', '<ul class="people">' + ''.join(others) + '</ul>')
        self.render('周工时', content, account)

    def time_fields(self, dates, entries):
        fields = '<p class="wide-field">每天汇总填写一次，未工作日留空。小时数最多两位小数。</p>'
        for day, weekday in zip(dates, '一二三四五六日'):
            entry = entries.get(day)
            hours = sales.money(entry['hundredths']) if entry else ''
            description = entry['description'] if entry else ''
            fields += (f'<div class="time-day"><strong>{day} 周{weekday}</strong>'
                       f'<label>小时<input type="number" name="hours_{day}" value="{hours}" '
                       'min="0.01" max="24" step="0.01" inputmode="decimal"></label>'
                       + field('工作说明', 'description_' + day, description, required=False, limit=300) + '</div>')
        return fields

    def timesheet_page(self, db, account, sheet):
        sheet_id = sheet['id']
        path = f'/timesheets/{sheet_id}'
        dates = timesheets.week_dates(sheet['week_start'])
        entries = {r['work_date']: r for r in db.execute(
            'SELECT * FROM time_entries WHERE sheet_id=? ORDER BY work_date', (sheet_id,))}
        revision = f'<input type="hidden" name="revision" value="{sheet["revision"]}">'
        content = ('<p class="breadcrumbs"><a href="/timesheets">周工时</a> / '
                   f'{esc(sheet["number"])} · {esc(sheet["employee"])} · {dates[0]} 至 {dates[-1]}</p>')
        summary = f'{timesheets.STATUSES[sheet["status"]]} · 合计 {sales.money(sheet["total"])} 小时'
        if sheet['mine'] and sheet['status'] == 'returned' and sheet['project_id'] in timesheets.assignments(
                db, account['employee_id']):
            content += self.history(db, 'timesheets', sheet_id)
            content += panel(summary, form(path + '/resubmit', revision + self.time_fields(dates, entries),
                                           '修改后重提', account))
        else:
            lines = ''.join(f'<li><strong>{day} · {sales.money(r["hundredths"])} 小时</strong>'
                            f'<span>{esc(r["description"])}</span></li>' for day, r in entries.items())
            content += panel(summary, f'<ul class="people">{lines}</ul>')
            if sheet['can_review'] and sheet['status'] == 'submitted':
                inputs = revision + field('审批意见（退回必填）', 'comment', required=False, limit=300)
                inputs += ('<button name="decision" value="approved">核准</button>'
                           '<button class="return-sheet" name="decision" value="returned">退回修改</button>')
                content += panel('审批', form(path + '/review', inputs, None, account))
            content += self.history(db, 'timesheets', sheet_id)
        self.render(f'周工时 · {sheet["project"]}', content, account)

    def monthly_page(self, db, account, month):
        rows = timesheets.monthly(db, account, month)
        total = sales.money(sum(r['total'] for r in rows))
        content = '<p class="breadcrumbs"><a href="/timesheets">周工时</a></p>'
        picker = ('<form method="get" action="/timesheets/monthly">'
                  + field('工作月份', 'month', month, 'month') + '<button>查询</button></form>')
        lines = ''.join(f'<li><strong>{esc(r["number"])} · {esc(r["employee"])}</strong>'
                        f'<span>#{r["project_id"]} · {esc(r["project"])}</span>'
                        f'<strong>{sales.money(r["total"])} 小时</strong></li>' for r in rows)
        content += panel(f'{month} · 已核准合计 {total} 小时', picker + (
            f'<ul class="people">{lines}</ul>' if lines else '<p>该月暂无已核准工时。</p>'))
        self.render('月度工时汇总', content, account)

    def options(self, db, table):
        if table == 'departments':
            query = 'SELECT d.id, b.name || \' / \' || d.name AS name FROM departments d JOIN branches b ON b.id=d.branch_id ORDER BY b.name,d.name'
        else:
            query = f'SELECT id,name FROM {table} ORDER BY name'
        return [(row['id'], row['name']) for row in db.execute(query)]

    def catalog_fields(self, db, table, row=None):
        fields = field('名称', 'name', row['name'] if row else '')
        if table == 'departments':
            fields += select('所属分支机构', 'branch_id', self.options(db, 'branches'), row['branch_id'] if row else None)
        return fields

    def employee_fields(self, db, row=None):
        inputs = field('员工编号', 'number', row['number'] if row else '', limit=40)
        inputs += field('姓名', 'name', row['name'] if row else '')
        inputs += select('部门', 'department_id', self.options(db, 'departments'), row['department_id'] if row else None)
        inputs += select('岗位', 'position_id', self.options(db, 'positions'), row['position_id'] if row else None)
        managers = [(r['id'], f'{r["number"]} · {r["name"]}') for r in db.execute('SELECT id,number,name FROM employees ORDER BY number')
                    if not row or r['id'] != row['id']]
        inputs += select('直属上级', 'manager_id', managers, row['manager_id'] if row else None, '无')
        return inputs

    def employee_page(self, db, account, employee_id):
        visible = store.employees_visible_to(db, account, employee_id)
        if not visible:
            self.failure(404, '无法查看此员工。')
            return
        person = visible[0]
        labels = {'number': '员工编号', 'branch': '分支机构', 'department': '部门', 'position': '岗位'}
        facts = ''.join(f'<dt>{label}</dt><dd>{esc(person[key])}</dd>' for key, label in labels.items())
        content = panel('员工档案', f'<dl>{facts}</dl>')
        if account['role'] == 'admin':
            row = db.execute('SELECT * FROM employees WHERE id=?', (employee_id,)).fetchone()
            content += panel('编辑员工资料', form(f'/employees/{employee_id}', self.employee_fields(db, row), '保存员工资料', account))
            target = db.execute('SELECT * FROM accounts WHERE employee_id=?', (employee_id,)).fetchone()
            roles = list(store.ROLES.items())
            if target:
                inputs = field('登录名', 'username', target['username'], limit=40)
                inputs += select('角色', 'role', roles, target['role'])
                inputs += select('状态', 'enabled', [(1, '启用'), (0, '停用')], target['enabled'])
                content += panel('登录账号', form(f'/accounts/{employee_id}', inputs, '保存账号', account))
                reset = field('临时密码（至少 12 个字符）', 'password', kind='password', limit=128)
                content += panel('重置密码', form(f'/accounts/{employee_id}/reset', reset, '重置密码', account))
            else:
                inputs = field('登录名', 'username', limit=40) + select('角色', 'role', roles)
                inputs += field('临时密码（至少 12 个字符）', 'password', kind='password', limit=128)
                content += panel('创建登录账号', form(f'/accounts/{employee_id}', inputs, '创建账号', account))
        self.render(person['name'], content, account)

    def failure(self, code, message):
        self.render('无法完成操作', f'<p role="alert">{esc(message)}</p><a href="/">返回首页</a>', code=code)

    def do_POST(self):
        path = urlsplit(self.path).path
        origin = self.headers.get('Origin')
        if (origin is not None and origin != 'http://' + self.headers.get('Host', '')) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            self.failure(403, '请求来源无效。')
            return
        try:
            data = self.read_form()
            with store.transaction(self.server.database, write=True) as db:
                result = self.apply_post(db, path, data)
        except PermissionError as error:
            self.failure(403, str(error))
        except store.InputError as error:
            self.failure(400, str(error))
        except sales.RecordNotFound:
            self.failure(404, '找不到该商务记录。')
        except projects.ProjectNotFound:
            self.failure(404, '找不到该项目或交付事项。')
        except timesheets.SheetNotFound:
            self.failure(404, '找不到该工时表。')
        except (ValueError, OverflowError):
            self.failure(400, '表单字段无效。')
        except sqlite3.IntegrityError:
            self.failure(400, '记录已存在或关联记录无效，请检查后重试。')
        else:
            if result is None:
                self.failure(401, '登录名或密码无效，或账号已停用。')
            else:
                self.redirect(*result)

    def apply_post(self, db, path, data):
        get = lambda key: data.get(key, '')
        if path == '/setup':
            if not self.setup_available(db):
                raise PermissionError('请在本机完成管理员初始化。')
            store.bootstrap(db, get('username'), get('name'), get('password'))
            target = db.execute('SELECT id FROM accounts LIMIT 1').fetchone()
            return '/', store.new_session(db, target['id'])
        if path == '/login':
            target = db.execute('SELECT * FROM accounts WHERE username=?', (get('username').strip(),)).fetchone()
            valid = store.verify_password(get('password'), target['password_hash'] if target else DUMMY_HASH)
            accepted = bool(target and target['enabled'] and valid)
            actor = target['id'] if target else None
            store.audit(db, actor, '登录成功' if accepted else '登录失败', 'accounts', actor)
            return ('/', store.new_session(db, actor)) if accepted else None
        account = store.current_account(db, self.token())
        if not account:
            raise PermissionError('请先登录。')
        if not secrets.compare_digest(get('csrf').encode(), account['csrf'].encode()):
            raise PermissionError('表单已过期，请刷新后重试。')
        actor = account['id']
        if path == '/logout':
            db.execute('DELETE FROM sessions WHERE token_hash=?', (store.token_hash(self.token()),))
            store.audit(db, actor, '退出登录', 'accounts', actor)
            return '/login', ''
        if path == '/password':
            encoded = db.execute('SELECT password_hash FROM accounts WHERE id=?', (actor,)).fetchone()[0]
            if not account['must_change'] and not store.verify_password(get('current'), encoded):
                raise store.InputError('当前密码不正确。')
            if get('password') != get('confirm') or get('password') == get('current'):
                raise store.InputError('确认密码须与新密码一致，新密码须不同于当前密码。')
            store.change_password(db, actor, get('password'), 0, actor)
            return '/login', ''
        if account['must_change']:
            return '/password', None
        if path == '/timesheets':
            sheet_id = timesheets.submit(db, account, data)
            return f'/timesheets/{sheet_id}', None
        if match := re.fullmatch(TIMESHEET.pattern + r'/(resubmit|review)', path):
            sheet = timesheets.get_visible(db, account, int(match[1]))
            if match[2] == 'resubmit':
                timesheets.submit(db, account, data, sheet)
            else:
                timesheets.review(db, account, sheet, data)
            return f'/timesheets/{sheet["id"]}', None
        if match := re.fullmatch(r'/sales/contracts/([0-9]{1,18})/projects', path):
            project_id = projects.create(db, account, int(match[1]), data)
            return f'/projects/{project_id}', None
        if path.startswith('/projects/'):
            return self.save_project(db, account, path, data), None
        if path.startswith('/sales/'):
            return self.save_sales(db, account, path, data)
        if account['role'] != 'admin':
            raise PermissionError('只有管理员可以执行此操作。')
        if path == '/company':
            before = db.execute('SELECT name FROM company WHERE id=1').fetchone()['name']
            name = store.required_text(get('name'), '企业名称')
            db.execute('UPDATE company SET name=? WHERE id=1', (name,))
            store.audit(db, actor, '更新企业', 'company', 1, f'名称 {before} → {name}')
            return '/', None
        if match := re.fullmatch(r'/catalog/(branches|departments|positions)(?:/([0-9]{1,18}))?', path):
            self.save_catalog(db, match[1], int(match[2]) if match[2] else None, data, actor)
            return '/', None
        if match := re.fullmatch(r'/employees(?:/([0-9]{1,18}))?', path):
            employee_id = self.save_employee(db, int(match[1]) if match[1] else None, data, actor)
            return f'/employees/{employee_id}', None
        if match := re.fullmatch(r'/accounts/([0-9]{1,18})(/reset)?', path):
            employee_id = int(match[1])
            self.save_account(db, employee_id, bool(match[2]), data, actor)
            return f'/employees/{employee_id}', None
        raise store.InputError('无效操作。')

    def save_project(self, db, account, path, data):
        if match := re.fullmatch(r'/projects/templates(?:/([0-9]{1,18}))?', path):
            projects.save_template(db, account, data, int(match[1]) if match[1] else None)
            return '/projects'
        task = PROJECT_TASK.fullmatch(path)
        match = task or re.fullmatch(PROJECT.pattern + r'(/members|/members/remove|/owner)?', path)
        if not match:
            raise projects.ProjectNotFound
        project_id = int(match[1])
        project = projects.get_visible(db, account, project_id)
        if task:
            event = '维护里程碑' if task[3] else '更新项目阶段'
            detail = projects.save_task(db, account, project, data, int(task[2]),
                                        int(task[4]) if task[4] else None, milestone=bool(task[3]))
        else:
            if not project['can_manage']:
                raise PermissionError('需要项目管理权限。')
            event, save = {
                None: ('更新项目', projects.update_plan),
                '/members': ('添加项目成员', projects.add_member),
                '/members/remove': ('移除项目成员', projects.remove_member),
                '/owner': ('变更项目负责人', projects.change_owner),
            }[match[2]]
            detail = save(db, project, data)
        if detail:
            store.audit(db, account['id'], event, 'projects', project_id, detail)
        if not task and match[2] == '/owner' and not projects.visible(db, account, project_id=project_id):
            return '/projects'
        return f'/projects/{project_id}'

    def save_sales(self, db, account, path, data):
        scope = {row['id'] for row in store.employees_visible_to(db, account)}
        if path == '/sales/customers':
            table = 'customers'
            record_id = sales.save(db, account, scope, table, data)
        elif match := SALES_RECORD.fullmatch(path):
            table = match[1]
            record_id = sales.save(db, account, scope, table, data, record_id=int(match[2]))
        elif (match := SALES_CREATE.fullmatch(path)) and sales.PARENTS[match[3]][0] == match[1]:
            table = match[3]
            record_id = sales.save(db, account, scope, table, data, parent_id=int(match[2]))
        else:
            raise sales.RecordNotFound
        # A manager can only transfer within the current visible employee scope.
        return f'/sales/{table}/{record_id}', None

    def save_catalog(self, db, table, target, data, actor):
        name = store.required_text(data.get('name', ''), '名称')
        values = (name, int(data.get('branch_id', ''))) if table == 'departments' else (name,)
        if target is None:
            suffix = '(name,branch_id) VALUES(?,?)' if table == 'departments' else '(name) VALUES(?)'
            target = db.execute(f'INSERT INTO {table}{suffix}', values).lastrowid
            detail = f'新增名称：{name}'
        else:
            before = db.execute(f'SELECT * FROM {table} WHERE id=?', (target,)).fetchone()
            if not before:
                raise store.InputError('记录不存在。')
            assignments = 'name=?,branch_id=?' if table == 'departments' else 'name=?'
            if not db.execute(f'UPDATE {table} SET {assignments} WHERE id=?', (*values, target)).rowcount:
                raise store.InputError('记录不存在。')
            detail = f'名称 {before["name"]} → {name}'
            if table == 'departments' and before['branch_id'] != values[1]:
                old_branch = db.execute('SELECT name FROM branches WHERE id=?', (before['branch_id'],)).fetchone()['name']
                new_branch = db.execute('SELECT name FROM branches WHERE id=?', (values[1],)).fetchone()['name']
                detail += f'，所属分支机构 {old_branch} → {new_branch}'
        store.audit(db, actor, '保存组织资料', table, target, detail)

    def save_employee(self, db, employee_id, data, actor):
        number = store.required_text(data.get('number', ''), '员工编号', 40)
        name = store.required_text(data.get('name', ''), '姓名')
        manager = int(data['manager_id']) if data.get('manager_id') else None
        dept = int(data.get('department_id', ''))
        position = int(data.get('position_id', ''))
        store.validate_manager(db, employee_id, manager)
        if employee_id is None:
            employee_id = db.execute('INSERT INTO employees(number,name,department_id,position_id,manager_id) VALUES(?,?,?,?,?)',
                                     (number, name, dept, position, manager)).lastrowid
            store.audit(db, actor, '创建员工', 'employees', employee_id, f'员工编号 {number}，姓名 {name}，部门 #{dept}，直属上级 {manager or "无"}')
        else:
            before = db.execute('SELECT number,name,department_id,manager_id FROM employees WHERE id=?', (employee_id,)).fetchone()
            if not before:
                raise store.InputError('员工不存在。')
            db.execute('UPDATE employees SET number=?,name=?,department_id=?,position_id=?,manager_id=? WHERE id=?',
                       (number, name, dept, position, manager, employee_id))
            detail = (f'员工编号 {before["number"]} → {number}，姓名 {before["name"]} → {name}，'
                      f'部门 #{before["department_id"]} → #{dept}，直属上级 {before["manager_id"] or "无"} → {manager or "无"}')
            store.audit(db, actor, '更新员工', 'employees', employee_id, detail)
        return employee_id

    def save_account(self, db, employee_id, reset, data, actor):
        if not db.execute('SELECT 1 FROM employees WHERE id=?', (employee_id,)).fetchone():
            raise store.InputError('员工不存在。')
        account = db.execute('SELECT * FROM accounts WHERE employee_id=?', (employee_id,)).fetchone()
        if reset:
            if not account:
                raise store.InputError('账号不存在。')
            store.change_password(db, account['id'], data.get('password', ''), 1, actor)
            return
        username, role = data.get('username', ''), data.get('role', '')
        if role not in store.ROLES:
            raise store.InputError('角色无效。')
        if account:
            enabled = data.get('enabled')
            if enabled not in ('0', '1'):
                raise store.InputError('账号状态无效。')
            store.update_account(db, account, username, role, int(enabled), actor)
        else:
            store.create_account(db, employee_id, username, role, data.get('password', ''), actor)


def main():
    parser = argparse.ArgumentParser(description='伍德智营 ERP')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8000, type=int)
    parser.add_argument('--data-dir', default=ROOT / 'data', type=Path)
    parser.add_argument('--insecure-http-on-lan', action='store_true', help='在可信内网启用 HTTP 试用')
    args = parser.parse_args()
    local = args.host in ('127.0.0.1', 'localhost')
    if not local and not args.insecure_http_on_lan:
        parser.error('局域网 HTTP 试用须显式指定 --insecure-http-on-lan。')
    logging.basicConfig(level=logging.INFO)
    database = args.data_dir.resolve() / 'erp.sqlite3'
    store.initialize(database)
    if not local:
        with store.transaction(database) as db:
            if not db.execute('SELECT 1 FROM accounts LIMIT 1').fetchone():
                parser.error('先使用本机地址创建管理员，再启动局域网服务。')
    with ERPServer((args.host, args.port), database, allow_setup=local) as server:
        LOG.info('http://%s:%s', args.host, server.server_port)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
