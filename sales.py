"""Customer records and the commercial workflow, using the ERP employee scope."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

import store


STAGES = {'lead': '线索', 'following': '跟进中', 'negotiating': '洽谈中', 'won': '赢单', 'lost': '输单'}
QUOTE_STATUSES = {'draft': '草稿', 'sent': '已发送', 'accepted': '已接受', 'rejected': '已拒绝'}
LABELS = {'customers': '客户', 'contacts': '联系人', 'opportunities': '商机',
          'quotes': '报价', 'contracts': '合同', 'payment_milestones': '付款节点'}
PARENTS = {
    'contacts': ('customers', 'customer_id'),
    'opportunities': ('customers', 'customer_id'),
    'quotes': ('opportunities', 'opportunity_id'),
    'contracts': ('opportunities', 'opportunity_id'),
    'payment_milestones': ('contracts', 'contract_id'),
}
FIELD_LABELS = {
    'name': '名称', 'owner_id': '负责人', 'notes': '备注', 'position': '职务',
    'phone': '电话', 'email': '邮箱', 'stage': '阶段', 'status': '状态',
    'amount_cents': '金额', 'currency': '币种', 'tax_bps': '税率', 'valid_until': '有效期至',
    'number': '合同编号', 'starts_on': '生效日期', 'ends_on': '到期日期', 'terms': '合同条款',
    'due_on': '应付日期', 'customer_id': '客户', 'opportunity_id': '商机', 'contract_id': '合同',
}


class RecordNotFound(Exception):
    pass


def customers_visible(db, scope):
    return [row for row in db.execute('SELECT * FROM customers ORDER BY name, id')
            if row['owner_id'] in scope]


def get_visible(db, scope, table, record_id):
    """Every child inherits its customer owner's access scope."""
    row = db.execute(f'SELECT * FROM {table} WHERE id=?', (record_id,)).fetchone()
    if not row:
        raise RecordNotFound
    if table == 'customers':
        if row['owner_id'] not in scope:
            raise RecordNotFound
    else:
        parent_table, parent_key = PARENTS[table]
        get_visible(db, scope, parent_table, row[parent_key])
    return row


def children(db, table, parent_id):
    """List children of a parent the caller has already authorized."""
    parent_key = PARENTS[table][1]
    order = 'due_on, id' if table == 'payment_milestones' else 'id DESC'
    return db.execute(f'SELECT * FROM {table} WHERE {parent_key}=? ORDER BY {order}', (parent_id,)).fetchall()


def decimal_value(raw, label, maximum=999_999_999_999):
    raw = raw.strip()
    if not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?', raw) or Decimal(raw) > maximum:
        raise store.InputError(f'{label}须为 0 至 {maximum} 的数字，最多两位小数。')
    return int(Decimal(raw) * 100)


def date_value(raw, label, optional=False):
    if not raw and optional:
        return ''
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        raise store.InputError(f'请输入有效的{label}。') from None


def money(amount):
    return f'{Decimal(amount).scaleb(-2):.2f}'


def tax_amounts(amount, tax):
    net = int((Decimal(amount) * 10000 / (10000 + tax)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    return net, amount - net


def display_value(key, value):
    if key in ('owner_id', 'customer_id', 'opportunity_id', 'contract_id'):
        return f'#{value}'
    if key == 'stage':
        return STAGES[value]
    if key == 'status':
        return QUOTE_STATUSES[value]
    if key == 'amount_cents':
        return money(value)
    if key == 'tax_bps':
        return f'{money(value)}%'
    return value or '—'


def record_values(table, data):
    def get(key):
        return data.get(key, '')

    def optional(key, limit):
        value = get(key).strip()
        return store.required_text(value, FIELD_LABELS[key], limit) if value else ''

    def narrative(key, limit):
        value = get(key).replace('\r\n', '\n').strip()
        if len(value) > limit or any(ord(char) < 32 and char not in '\n\t' for char in value):
            raise store.InputError(f'{FIELD_LABELS[key]}最多 {limit} 个有效字符。')
        return value

    values = {'name': store.required_text(get('name'), f'{LABELS[table]}名称')}
    if table in ('customers', 'opportunities'):
        values['notes'] = narrative('notes', 1000)
    if table == 'contacts':
        values.update(position=optional('position', 80), phone=optional('phone', 40), email=optional('email', 120))
    if table == 'opportunities':
        if get('stage') not in STAGES:
            raise store.InputError('请选择有效的商机阶段。')
        values['stage'] = get('stage')
    if table in ('quotes', 'contracts', 'payment_milestones'):
        amount = decimal_value(get('amount'), '金额')
        if table != 'quotes' and not amount:
            raise store.InputError('金额须大于零。')
        values['amount_cents'] = amount
    if table in ('quotes', 'contracts'):
        currency = get('currency').strip().upper()
        if not re.fullmatch(r'[A-Z]{3}', currency):
            raise store.InputError('币种须为三个英文字母，例如 CNY。')
        values.update(currency=currency, tax_bps=decimal_value(get('tax_rate'), '税率', 100))
    if table == 'quotes':
        if get('status') not in QUOTE_STATUSES:
            raise store.InputError('请选择有效的报价状态。')
        values.update(status=get('status'), valid_until=date_value(get('valid_until'), '有效期', optional=True))
    elif table == 'contracts':
        start = date_value(get('starts_on'), '生效日期')
        end = date_value(get('ends_on'), '到期日期')
        if start > end:
            raise store.InputError('到期日期须等于或晚于生效日期。')
        values.update(number=optional('number', 80), starts_on=start, ends_on=end, terms=narrative('terms', 1500))
    elif table == 'payment_milestones':
        values['due_on'] = date_value(get('due_on'), '应付日期')
    return values


def validate_links(db, table, before, parent, values):
    if table == 'opportunities' and before and values['stage'] != 'won':
        if children(db, 'contracts', before['id']):
            raise store.InputError('已有合同的商机须保持赢单状态。')
    if table == 'contracts':
        if parent['stage'] != 'won':
            raise store.InputError('请先将商机标记为赢单，再维护合同。')
        if before:
            milestones = children(db, 'payment_milestones', before['id'])
            if sum(row['amount_cents'] for row in milestones) > values['amount_cents']:
                raise store.InputError('合同金额不能低于已登记的付款节点合计。')
            if milestones and before['currency'] != values['currency']:
                raise store.InputError('已有付款节点的合同须保留原币种。')
    if table == 'payment_milestones':
        siblings = children(db, table, parent['id'])
        total = sum(row['amount_cents'] for row in siblings if not before or row['id'] != before['id'])
        if total + values['amount_cents'] > parent['amount_cents']:
            raise store.InputError('付款节点合计不能超过合同金额。')


def save(db, account, scope, table, data, *, record_id=None, parent_id=None):
    before = get_visible(db, scope, table, record_id) if record_id is not None else None
    parent = None
    values = record_values(table, data)
    if table == 'customers':
        owner_id = int(data['owner_id']) if data.get('owner_id') else (
            before['owner_id'] if before else account['employee_id'])
        if owner_id not in scope:
            raise store.InputError('请选择权限范围内的客户负责人。')
        values['owner_id'] = owner_id
    else:
        parent_table, parent_key = PARENTS[table]
        parent = get_visible(db, scope, parent_table, before[parent_key] if before else parent_id)
        if not before:
            values[parent_key] = parent['id']
            if table in ('quotes', 'contracts'):
                values['customer_id'] = parent['customer_id']
    validate_links(db, table, before, parent, values)

    if before:
        changes = {key: value for key, value in values.items() if before[key] != value}
        if changes:
            assignments = ', '.join(f'{key}=?' for key in changes)
            db.execute(f'UPDATE {table} SET {assignments} WHERE id=?', (*changes.values(), record_id))
            detail = '，'.join(f'{FIELD_LABELS[key]} {display_value(key, before[key])} → {display_value(key, value)}'
                              for key, value in changes.items())
            store.audit(db, account['id'], f'更新{LABELS[table]}', table, record_id, detail)
    else:
        columns = ', '.join(values)
        placeholders = ', '.join('?' for _ in values)
        record_id = db.execute(f'INSERT INTO {table} ({columns}) VALUES ({placeholders})', tuple(values.values())).lastrowid
        detail = '，'.join(f'{FIELD_LABELS[key]} {display_value(key, value)}' for key, value in values.items() if value != '')
        store.audit(db, account['id'], f'创建{LABELS[table]}', table, record_id, detail)
    return record_id
