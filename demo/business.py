"""Session-local business tools. All money and eligibility are server computed."""
import copy
import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
DEMO_NOW = datetime(2026, 11, 28, 12, tzinfo=timezone(timedelta(hours=8)))
ACTIONS = {'claim': 'logistics_stalled', 'investigation': 'delivered_not_received',
           'partial_refund': 'damaged', 'full_refund': 'damaged'}
TOOL_FIELDS = {
    'get_order': {'order_id'}, 'get_tracking': {'order_id'}, 'get_ticket_context': {'order_id'},
    'evaluate_policy': {'order_id', 'issue_type'},
    'create_action_draft': {'order_id', 'action_type', 'amount', 'reply'},
}


def new_state():
    return {'data': json.loads((ROOT / 'data/seed.json').read_text(encoding='utf-8')),
            'policies': json.loads((ROOT / 'data/policies.json').read_text(encoding='utf-8')),
            'drafts': {}, 'records': [], 'evidence': {}, 'turns': [], 'chat': [],
            'events': [], 'question_count': 0, 'last_error': '', 'last_prompt': ''}


def result(data=None, error='', message=''):
    return {'ok': not error, 'data': copy.deepcopy(data), 'error_code': error, 'message': message}


def money(value):
    if isinstance(value, bool):
        raise ValueError('金额必须为非负数，最多两位小数')
    try:
        value = Decimal(str(value))
        if not value.is_finite() or value < 0 or value > Decimal('1000000'):
            raise ValueError('金额超出范围')
        rounded = value.quantize(Decimal('0.01'))
        if rounded != value:
            raise ValueError('金额最多两位小数')
        return rounded
    except (InvalidOperation, TypeError):
        raise ValueError('金额格式错误') from None


def evaluate(state, order_id, issue):
    data = state['data']
    order = data['orders'][order_id]
    ticket = data['tickets'][order_id]
    packages = data['packages'][order_id]
    policy = state['policies'][issue]
    eligible, cap, missing, refs, reason = False, Decimal('0'), [], [], ''
    if issue == 'logistics_stalled':
        for package in packages:
            if not package['events']:
                continue
            shipped = datetime.fromisoformat(package['shipped_at'])
            latest = max(datetime.fromisoformat(e['at']) for e in package['events'])
            if (package['status'] == 'in_transit'
                    and DEMO_NOW - shipped >= timedelta(days=policy['min_shipped_days'])
                    and DEMO_NOW - latest >= timedelta(days=policy['min_stale_days'])):
                eligible = True
                refs.append(package['tracking_no'])
        if any(r['order_id'] == order_id and r['action_type'] == 'claim' for r in state['records']):
            eligible = False
            reason = '已有模拟索赔记录，不重复提交'
        else:
            reason = '满足发货与停滞时长门槛' if eligible else '未满足运输状态或时长门槛'
        cap = min(money(order['paid_amount']), money(policy['cap'])) if eligible else Decimal('0')
    elif issue == 'delivered_not_received':
        missing = ['承运商签收凭证', '收货地址与代收情况核实']
        refs = [p['tracking_no'] for p in packages]
        reason = '妥投未收到需先调查，不直接认定可赔'
    elif issue == 'damaged':
        eligible = ticket['issue_type'] == 'damaged' and bool(ticket['evidence'])
        refs = [ticket['ticket_id']] + ticket['evidence']
        profit = max(Decimal('0'), money(order['paid_amount']) - money(order['cost']))
        if eligible:
            cap = min(money(order['paid_amount']) * Decimal(policy['paid_fraction']),
                      profit * Decimal(policy['profit_fraction']))
            reason = '补偿上限按实付与毛利计算；超限需人工审批'
        else:
            missing = ['商品损坏核实证据']
            reason = '证据不足，不生成退款操作'
    return {'order_id': order_id, 'issue_type': issue, 'rule_id': policy['rule_id'],
            'rule_version': state['policies']['version'], 'eligible': eligible,
            'evidence_refs': refs, 'missing_evidence': missing, 'max_amount': f'{cap:.2f}',
            'approval_required': False, 'reason': reason, 'currency': order['currency']}


def validate_action(state, order_id, action, amount):
    policy = evaluate(state, order_id, ACTIONS[action])
    paid = money(state['data']['orders'][order_id]['paid_amount'])
    if action == 'investigation':
        if amount != 0 or state['data']['tickets'][order_id]['issue_type'] != 'delivered_not_received':
            raise ValueError('调查草稿仅用于妥投未收到，金额须为零')
        return policy, False
    if not policy['eligible']:
        raise ValueError(policy['reason'])
    if amount <= 0 or amount > paid:
        raise ValueError('金额必须大于零且不超过商品实付')
    if action == 'claim' and amount != money(policy['max_amount']):
        raise ValueError('索赔金额须等于规则计算金额')
    if action == 'full_refund' and amount != paid:
        raise ValueError('全额退款金额须等于商品实付')
    approval = action == 'full_refund' or amount > money(policy['max_amount'])
    return policy, approval


def dispatch(state, name, arguments):
    if name not in TOOL_FIELDS:
        return result(error='UNKNOWN_TOOL', message='该工具不可用')
    if not isinstance(arguments, dict) or set(arguments) != TOOL_FIELDS[name]:
        return result(error='INVALID_ARGUMENT', message='工具参数不完整或含未知字段')
    order_id = arguments['order_id']
    if not isinstance(order_id, str):
        return result(error='INVALID_ARGUMENT', message='订单号须为字符串')
    if order_id not in state['data']['orders']:
        return result(error='NOT_FOUND', message='订单不存在，请核对订单号')
    try:
        if name == 'get_order':
            data = copy.deepcopy(state['data']['orders'][order_id])
            profit = money(data['paid_amount']) - money(data['cost'])
            data['gross_profit'] = f'{profit:.2f}'
            data['gross_margin'] = f'{profit / money(data["paid_amount"]):.1%}' if money(data['paid_amount']) else '0.0%'
        elif name == 'get_tracking':
            data = {'order_id': order_id, 'packages': state['data']['packages'][order_id]}
        elif name == 'get_ticket_context':
            data = state['data']['tickets'][order_id]
        elif name == 'evaluate_policy':
            issue = arguments['issue_type']
            if not isinstance(issue, str) or issue not in ACTIONS.values():
                raise ValueError('问题类型无效')
            data = evaluate(state, order_id, issue)
        else:
            action = arguments['action_type']
            if not isinstance(action, str) or action not in ACTIONS:
                raise ValueError('操作类型无效')
            reply = arguments['reply']
            if not isinstance(reply, str) or not reply.strip() or len(reply) > 2000:
                raise ValueError('客户回复须为 1 到 2000 字符')
            amount = money(arguments['amount'])
            policy, approval = validate_action(state, order_id, action, amount)
            for draft in state['drafts'].values():
                if (draft['order_id'], draft['action_type'], draft['amount'], draft['status']) == (
                        order_id, action, f'{amount:.2f}', '待人工审批' if approval else '待确认'):
                    return result(draft)
            data = {'draft_id': uuid4().hex, 'order_id': order_id, 'action_type': action,
                    'amount': f'{amount:.2f}', 'currency': 'USD', 'rule_id': policy['rule_id'],
                    'evidence_refs': policy['evidence_refs'], 'reply': reply,
                    'status': '待人工审批' if approval else '待确认', 'approval_required': approval}
            state['drafts'][data['draft_id']] = copy.deepcopy(data)
            state['evidence'][f'{order_id}:evaluate_policy'] = policy
        if name != 'create_action_draft':
            state['evidence'][f'{order_id}:{name}'] = copy.deepcopy(data)
        return result(data)
    except (ValueError, TypeError, InvalidOperation):
        return result(error='INVALID_ACTION', message='参数或业务条件不满足；请核对证据、操作类型及规则金额上限')


def execute_action(state, draft_id, confirmed=False):
    if not confirmed:
        return result(error='CONFIRMATION_REQUIRED', message='请先点击确认模拟执行')
    draft = state['drafts'].get(draft_id)
    if not draft:
        return result(error='NOT_FOUND', message='当前会话中不存在该草稿')
    for record in state['records']:
        if record['draft_id'] == draft_id:
            return result(record)
    if draft['status'] != '待确认':
        return result(error='NOT_EXECUTABLE', message='草稿已取消或需要人工审批')
    for record in state['records']:
        same_refund = draft['action_type'] in ('partial_refund', 'full_refund') and record['action_type'] in ('partial_refund', 'full_refund')
        if record['order_id'] == draft['order_id'] and (record['action_type'] == draft['action_type'] or same_refund):
            draft['status'] = '已关联已有记录'
            draft['existing_record_id'] = record['record_id']
            return result(record, message=f"已有同类处理 USD {record['amount']}，未重复执行；回执 {record['receipt']}")
    try:
        policy, approval = validate_action(state, draft['order_id'], draft['action_type'], money(draft['amount']))
        if approval:
            return result(error='APPROVAL_REQUIRED', message='金额超出免审批上限，需人工审批')
    except (ValueError, KeyError):
        return result(error='POLICY_CHANGED', message='执行前校验未通过，请重新生成方案')
    record = copy.deepcopy(draft)
    record.update(record_id=uuid4().hex, status='已模拟提交' if draft['action_type'] == 'claim' else '已模拟执行',
                  receipt=f'SIM-{uuid4().hex[:8].upper()}', created_at=datetime.now(timezone.utc).isoformat(),
                  customer_feedback='待反馈', summary=f"{draft['order_id']}：依据 {policy['rule_id']}，模拟处理 USD {draft['amount']}；客户反馈待跟进。")
    state['records'].append(record)
    draft['status'] = record['status']
    return result(record)


def clear_conversation(state):
    state['turns'] = []
    state['chat'] = []
    state['events'] = []
    state['evidence'] = {}
    state['drafts'] = {k: d for k, d in state['drafts'].items() if d['status'].startswith('已')}
    state['last_error'] = ''
    state['last_prompt'] = ''
