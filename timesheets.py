"""Weekly project hours, review decisions and approved labor inputs."""
from datetime import date, timedelta

import sales
import store


STATUSES = {'submitted': '待核准', 'returned': '已退回', 'approved': '已核准'}


class SheetNotFound(Exception):
    pass


def week_dates(raw):
    day = date.fromisoformat(sales.date_value(raw, '工作日期'))
    monday = day - timedelta(days=day.weekday())
    if monday > date.max - timedelta(days=6):
        raise store.InputError('请选择完整的工作周。')
    return [(monday + timedelta(days=i)).isoformat() for i in range(7)]


def assignments(db, employee_id):
    return dict(db.execute('''SELECT id, name FROM projects WHERE owner_id=? OR id IN
        (SELECT project_id FROM project_members WHERE employee_id=?) ORDER BY id DESC''',
        (employee_id, employee_id)))


def visible(db, account, sheet_id=None):
    scope = {e['id'] for e in store.employees_visible_to(db, account)}
    viewer = account['employee_id']
    rows = db.execute('''SELECT s.*, e.name AS employee, e.number, e.manager_id,
        p.name AS project, p.owner_id, SUM(t.hundredths) AS total
        FROM timesheets s JOIN employees e ON e.id=s.employee_id
        JOIN projects p ON p.id=s.project_id JOIN time_entries t ON t.sheet_id=s.id
        WHERE (? IS NULL OR s.id=?) GROUP BY s.id ORDER BY s.week_start DESC, s.id DESC''',
        (sheet_id, sheet_id))
    for row in rows:
        owner = viewer == row['owner_id']
        if not owner and row['employee_id'] not in scope:
            continue
        manager = account['role'] in ('manager', 'admin') and row['manager_id'] == viewer
        mine = viewer == row['employee_id']
        yield dict(row, mine=mine, can_review=not mine and (owner or manager))


def get_visible(db, account, sheet_id):
    sheet = next(visible(db, account, sheet_id), None)
    if sheet is None:
        raise SheetNotFound
    return sheet


def monthly(db, account, month):
    first = sales.date_value(month + '-01', '汇总月份')
    scope = {e['id'] for e in store.employees_visible_to(db, account)}
    rows = db.execute('''SELECT h.employee_id, e.number, e.name AS employee, h.project_id,
        p.name AS project, p.owner_id, SUM(h.hundredths) AS total
        FROM approved_project_hours h JOIN employees e ON e.id=h.employee_id
        JOIN projects p ON p.id=h.project_id WHERE h.work_date BETWEEN ? AND ?
        GROUP BY h.employee_id, h.project_id ORDER BY e.number, p.name''', (first, month + '-31'))
    return [r for r in rows if r['employee_id'] in scope or r['owner_id'] == account['employee_id']]


def project_actual(db, project_id):
    return db.execute('''SELECT COALESCE(SUM(hundredths), 0) FROM approved_project_hours
        WHERE project_id=?''', (project_id,)).fetchone()[0]


def entries(db, employee_id, dates, data):
    for key in data:
        if key.startswith(('hours_', 'description_')) and key.split('_', 1)[1] not in dates:
            raise store.InputError('工时明细须在所选工作周内。')
    # Returned sheets release their hours until the employee resubmits them.
    booked = dict(db.execute('''SELECT t.work_date, SUM(t.hundredths) FROM time_entries t
        JOIN timesheets s ON s.id=t.sheet_id WHERE s.employee_id=? AND s.week_start=?
        AND s.status<>'returned' GROUP BY t.work_date''', (employee_id, dates[0])))
    result = []
    for day in dates:
        raw = data.get('hours_' + day, '').strip()
        description = data.get('description_' + day, '').strip()
        if not raw and not description:
            continue
        description = store.required_text(description, day + ' 工作说明', 300)
        hours = sales.decimal_value(raw, day + ' 工时', 24)
        if not hours or booked.get(day, 0) + hours > 2400:
            raise store.InputError(f'{day} 工时须大于零，所有项目合计每天最多 24 小时。')
        result.append((day, description, hours))
    if not result:
        raise store.InputError('请至少填写一天的工作说明和小时数。')
    return result


def check_revision(sheet, data):
    if data.get('revision') != str(sheet['revision']):
        raise store.InputError('工时表已更新，请刷新后重新核对。')


def submit(db, account, data, sheet=None):
    employee_id = account['employee_id']
    if sheet:
        if not sheet['mine']:
            raise PermissionError('只能修改自己的工时表。')
        if sheet['status'] != 'returned':
            raise store.InputError('仅已退回的工时表可以重提。')
        check_revision(sheet, data)
        project_id = sheet['project_id']
        dates = week_dates(sheet['week_start'])
    else:
        project_id = int(data.get('project_id', ''))
        dates = week_dates(data.get('week_start', ''))
    if project_id not in assignments(db, employee_id):
        raise PermissionError('只能填报本人负责或参与的项目。')
    if not sheet and db.execute('''SELECT 1 FROM timesheets WHERE employee_id=?
            AND project_id=? AND week_start=?''', (employee_id, project_id, dates[0])).fetchone():
        raise store.InputError('该项目本周已填报，请在「我的工时表」查看。')
    lines = entries(db, employee_id, dates, data)
    if sheet:
        sheet_id = sheet['id']
        db.execute("UPDATE timesheets SET status='submitted', revision=revision+1 WHERE id=?", (sheet_id,))
        db.execute('DELETE FROM time_entries WHERE sheet_id=?', (sheet_id,))
    else:
        sheet_id = db.execute('''INSERT INTO timesheets(employee_id, project_id, week_start, status)
            VALUES (?, ?, ?, 'submitted')''', (employee_id, project_id, dates[0])).lastrowid
    db.executemany('INSERT INTO time_entries(sheet_id, work_date, description, hundredths) VALUES (?, ?, ?, ?)',
                   [(sheet_id, *line) for line in lines])
    snapshot = [f'项目 #{project_id} · {dates[0]} 至 {dates[-1]}']
    snapshot.extend(f'{day} · {sales.money(hours)} 小时 · {desc}' for day, desc, hours in lines)
    store.audit(db, account['id'], '重提周工时' if sheet else '提交周工时',
                'timesheets', sheet_id, '\n'.join(snapshot))
    return sheet_id


def review(db, account, sheet, data):
    if not sheet['can_review']:
        raise PermissionError('仅项目负责人或直属经理可审批他人工时。')
    if sheet['status'] != 'submitted':
        raise store.InputError('该工时表已处理。')
    check_revision(sheet, data)
    decision = data.get('decision')
    if decision not in ('approved', 'returned'):
        raise store.InputError('请选择核准或退回。')
    comment = data.get('comment', '').strip()
    if decision == 'returned' or comment:
        comment = store.required_text(comment, '审批意见', 300)
    db.execute('UPDATE timesheets SET status=? WHERE id=?', (decision, sheet['id']))
    event = '核准周工时' if decision == 'approved' else '退回周工时'
    store.audit(db, account['id'], event, 'timesheets', sheet['id'],
                f'{sheet["employee"]} · {sheet["project"]} · {sales.money(sheet["total"])} 小时 · {comment or "无意见"}')
