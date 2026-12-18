"""Contract delivery, scoped project membership and responsibility changes."""
import sales
import store


STATUSES = {'planned': '未开始', 'active': '进行中', 'paused': '已暂停', 'done': '已完成'}


class ProjectNotFound(Exception):
    pass


def save_template(db, account, data, template_id=None):
    if account['role'] != 'admin':
        raise PermissionError('仅管理员可配置阶段模板。')
    name = store.required_text(data.get('name', ''), '模板名称')
    stages = [store.required_text(line, '阶段名称') for line in data.get('stages', '').splitlines() if line.strip()]
    if not stages or len(set(stages)) != len(stages):
        raise store.InputError('请至少填写一个阶段，阶段名称不能重复。')
    lines = '\n'.join(stages)
    detail = f'{name}（{"、".join(stages)}）'
    if template_id is None:
        template_id = db.execute('INSERT INTO project_templates(name, stages) VALUES (?, ?)',
                                 (name, lines)).lastrowid
    else:
        old = db.execute('SELECT * FROM project_templates WHERE id=?', (template_id,)).fetchone()
        if not old:
            raise ProjectNotFound
        if old['name'] == name and old['stages'] == lines:
            return
        detail = f'{old["name"]}（{"、".join(old["stages"].splitlines())}） → {detail}'
        db.execute('UPDATE project_templates SET name=?, stages=? WHERE id=?', (name, lines, template_id))
    store.audit(db, account['id'], '保存阶段模板', 'project_templates', template_id, detail)


def visible(db, account, *, project_id=None, contract_id=None):
    scope = {e['id'] for e in store.employees_visible_to(db, account)}
    rows = db.execute('''SELECT p.*, c.name AS contract, cu.name AS customer, cu.owner_id AS sales_owner,
        e.name AS owner, m.employee_id AS member
        FROM projects p JOIN contracts c ON c.id=p.contract_id JOIN customers cu ON cu.id=c.customer_id
        JOIN employees e ON e.id=p.owner_id LEFT JOIN project_members m
        ON m.project_id=p.id AND m.employee_id=?
        WHERE (? IS NULL OR p.id=?) AND (? IS NULL OR p.contract_id=?) ORDER BY p.id DESC''',
        (account['employee_id'], project_id, project_id, contract_id, contract_id))
    return [dict(row, can_manage=row['owner_id'] in scope, can_view_contract=row['sales_owner'] in scope)
            for row in rows if row['owner_id'] in scope or row['member'] is not None]


def get_visible(db, account, project_id):
    rows = visible(db, account, project_id=project_id)
    if not rows:
        raise ProjectNotFound
    return rows[0]


def team(db, project):
    rows = db.execute('''SELECT id, name, number FROM employees WHERE id=? OR id IN
        (SELECT employee_id FROM project_members WHERE project_id=?) ORDER BY number''',
        (project['owner_id'], project['id']))
    return {r['id']: f'{r["number"]} · {r["name"]}' for r in rows}


def status_value(data):
    if data.get('status') not in STATUSES:
        raise store.InputError('请选择有效的交付状态。')
    return data['status']


def plan(data):
    name = store.required_text(data.get('name', ''), '项目名称')
    hours = sales.decimal_value(data.get('planned_hours', ''), '计划工时')
    return name, hours, status_value(data)


def create(db, account, contract_id, data):
    if account['role'] not in ('admin', 'manager'):
        raise PermissionError('仅管理员和经理可从合同创建项目。')
    scope = {e['id'] for e in store.employees_visible_to(db, account)}
    contract = sales.get_visible(db, scope, 'contracts', contract_id)
    template = db.execute('SELECT * FROM project_templates WHERE id=?', (data.get('template_id'),)).fetchone()
    if not template:
        raise store.InputError('请选择有效的阶段模板。')
    owner = int(data.get('owner_id', account['employee_id']))
    if owner not in scope:
        raise store.InputError('请选择权限范围内的项目负责人。')
    name, hours, status = plan(data)
    project_id = db.execute('''INSERT INTO projects(contract_id, name, owner_id, planned_hundredths, status)
        VALUES (?, ?, ?, ?, ?)''', (contract_id, name, owner, hours, status)).lastrowid
    db.executemany('INSERT INTO project_stages(project_id, sequence, name, owner_id) VALUES (?, ?, ?, ?)',
                   [(project_id, i, stage, owner) for i, stage in enumerate(template['stages'].splitlines(), 1)])
    store.audit(db, account['id'], '创建项目', 'projects', project_id,
                f'{name}，合同 #{contract["id"]}，模板 {template["name"]}，负责人 #{owner}，'
                f'计划 {sales.money(hours)} 小时，{STATUSES[status]}')
    return project_id


def update_plan(db, project, data):
    name, hours, status = plan(data)
    old_hours = project['planned_hundredths']
    if (name, hours, status) == (project['name'], old_hours, project['status']):
        return ''
    db.execute('UPDATE projects SET name=?, planned_hundredths=?, status=? WHERE id=?',
               (name, hours, status, project['id']))
    return (f'{project["name"]} → {name}，计划工时 {sales.money(old_hours)} → {sales.money(hours)}，'
            f'{STATUSES[project["status"]]} → {STATUSES[status]}')


def add_member(db, project, data):
    number = store.required_text(data.get('number', ''), '员工编号', 40)
    employee = db.execute('SELECT * FROM employees WHERE number=?', (number,)).fetchone()
    if not employee or employee['id'] in team(db, project):
        raise store.InputError('请检查员工编号，该员工须为项目以外的在册员工。')
    db.execute('INSERT INTO project_members VALUES (?, ?)', (project['id'], employee['id']))
    return f'#{employee["id"]} · {employee["name"]}'


def pending(db, project_id, owner_id):
    return db.execute('''SELECT 'project_stages' AS kind, id, name FROM project_stages
        WHERE project_id=? AND owner_id=? AND status!='done'
        UNION ALL SELECT 'project_milestones', m.id, m.name FROM project_milestones m
        JOIN project_stages s ON s.id=m.stage_id WHERE s.project_id=? AND m.owner_id=? AND m.status!='done' ''',
        (project_id, owner_id, project_id, owner_id)).fetchall()


def remove_member(db, project, data):
    employee = int(data.get('employee_id', ''))
    members = team(db, project)
    if employee == project['owner_id'] or employee not in members:
        raise store.InputError('请选择可移除的项目成员。')
    if pending(db, project['id'], employee):
        raise store.InputError('请先转交或完成该成员的阶段和里程碑。')
    db.execute('DELETE FROM project_members WHERE project_id=? AND employee_id=?', (project['id'], employee))
    return f'#{employee} · {members[employee]}'


def change_owner(db, project, data):
    old, new = project['owner_id'], int(data.get('owner_id', ''))
    if int(data.get('previous_owner_id', '')) != old:
        raise store.InputError('负责人已变更，请刷新项目后再操作。')
    members = team(db, project)
    if new == old or new not in members:
        raise store.InputError('请从项目成员中选择新负责人。')
    transfer = data.get('transfer', '0')
    if transfer not in ('0', '1'):
        raise store.InputError('请选择待办转交方式。')
    project_id = project['id']
    tasks = pending(db, project_id, old)
    db.execute('UPDATE projects SET owner_id=? WHERE id=?', (new, project_id))
    db.execute('DELETE FROM project_members WHERE project_id=? AND employee_id=?', (project_id, new))
    detail = f'负责人 #{old} {members[old]} → #{new} {members[new]}'
    if transfer == '1':
        for task in tasks:
            db.execute(f'UPDATE {task["kind"]} SET owner_id=? WHERE id=?', (new, task['id']))
        detail += f'，转交未完成待办 {len(tasks)} 项'
        if tasks:
            detail += '（' + '、'.join(t['name'] for t in tasks) + '）'
    elif tasks:
        db.execute('INSERT INTO project_members VALUES (?, ?)', (project_id, old))
        detail += f'，原负责人作为成员继续处理 {len(tasks)} 项待办'
    return detail


def save_task(db, account, project, data, stage_id, milestone_id=None, *, milestone=False):
    stage = db.execute('SELECT * FROM project_stages WHERE id=? AND project_id=?',
                       (stage_id, project['id'])).fetchone()
    if not stage:
        raise ProjectNotFound
    before = stage
    if milestone:
        before = None
        if milestone_id is not None:
            before = db.execute('SELECT * FROM project_milestones WHERE id=? AND stage_id=?',
                                (milestone_id, stage_id)).fetchone()
            if not before:
                raise ProjectNotFound
    if not project['can_manage']:
        if not before or before['owner_id'] != account['employee_id'] or set(data) - {'csrf', 'status'}:
            raise PermissionError('成员仅可更新本人负责事项的状态。')
    status = status_value(data)
    owner = int(data.get('owner_id', before['owner_id'] if before else project['owner_id']))
    if owner not in team(db, project) and not (
            before and owner == before['owner_id'] and status == before['status'] == 'done'):
        raise store.InputError('请选择当前项目负责人或成员。')
    name = store.required_text(data.get('name', before['name'] if before else ''), '事项名称')
    due = ''
    if milestone:
        due = sales.date_value(data.get('due_on', before['due_on'] if before else ''), '里程碑日期')
    detail = f'{name} {due} · 负责人 #{owner} · {STATUSES[status]}'
    if not before:
        db.execute('''INSERT INTO project_milestones(stage_id, name, due_on, owner_id, status)
            VALUES (?, ?, ?, ?, ?)''', (stage_id, name, due, owner, status))
        return f'{stage["name"]} / 新增里程碑 {detail}'
    old_due = before['due_on'] if milestone else ''
    if (name, due, owner, status) == (before['name'], old_due, before['owner_id'], before['status']):
        return ''
    if milestone:
        db.execute('UPDATE project_milestones SET name=?, due_on=?, owner_id=?, status=? WHERE id=?',
                   (name, due, owner, status, milestone_id))
    else:
        db.execute('UPDATE project_stages SET name=?, owner_id=?, status=? WHERE id=?',
                   (name, owner, status, stage_id))
    return (f'{before["name"]} {old_due} · 负责人 #{before["owner_id"]} · '
            f'{STATUSES[before["status"]]} → {detail}')
