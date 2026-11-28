"""Single-column workspace shared by desktop and mobile browsers."""
import json

import streamlit as st

from demo import config
from demo.agent import run_agent
from demo.business import clear_conversation, execute_action, new_state
from demo.presentation import e, empty, header, heading, html, package_card, style

SCENARIOS = {
    '物流咨询 · A1002': ('A1002', '订单 A1002 收到一个包裹，另一个在哪？', '识别拆单发货，逐个解释包裹状态。'),
    '异常索赔 · A1001': ('A1001', '订单 A1001 很久没更新了，帮我判断能不能索赔，并创建处理草稿。', '核查物流证据，对照规则生成索赔方案。'),
    '客诉处理 · A1003': ('A1003', '订单 A1003 的客户投诉商品损坏，要求退款，帮我处理。', '结合历史工单、客户等级与毛利制定方案。'),
}
ACTION_NAMES = {'claim': '物流索赔', 'investigation': '妥投未收到调查', 'partial_refund': '部分退款', 'full_refund': '全额退款'}
TOOL_NAMES = {'get_order': '查询订单', 'get_tracking': '查询全部包裹', 'get_ticket_context': '核实工单背景',
              'evaluate_policy': '核对演示政策', 'create_action_draft': '生成处理草稿'}


def reset_demo():
    count = st.session_state.demo['question_count']
    st.session_state.demo = new_state()
    st.session_state.demo['question_count'] = count
    st.session_state.pending = None
    st.session_state.busy = False
    st.session_state.notice = ''


def switch_scenario():
    clear_conversation(st.session_state.demo)
    st.session_state.notice = ''
    st.session_state.pending = None


def queue_prompt(prompt):
    if not st.session_state.busy:
        st.session_state.pending = prompt
        st.session_state.busy = True


def evidence_cards(state):
    heading('02', '查询与判断依据', '订单、物流、规则，来自 Agent 的实际工具查询')
    if not state['evidence']:
        empty('◎', '等待第一条查询', '选择一个场景，点击「一键体验」。Agent 查到的订单、包裹轨迹与判断依据会展示在这里。')
        return
    for key, data in state['evidence'].items():
        order_id, tool = key.split(':', 1)
        with st.expander(f'{order_id} · {TOOL_NAMES.get(tool, tool)}', expanded=tool in ('get_tracking', 'evaluate_policy')):
            if tool == 'get_order':
                st.write(f"客户等级：{data['customer_tier']} · 商品实付：USD {data['paid_amount']}")
                st.write('商品：' + '、'.join(i['name'] for i in data['items']))
                st.caption(f"内部参考：毛利 USD {data['gross_profit']}，毛利率 {data['gross_margin']}。不向客户发送这些字段。")
            elif tool == 'get_tracking':
                for package in data['packages']:
                    names = {i['id']: i['name'] for i in state['data']['orders'][order_id]['items']}
                    package_card(package, [names.get(i, i) for i in package['item_ids']])
                    if package['estimated_delivery']:
                        st.info('预计送达：' + package['estimated_delivery'])
            elif tool == 'get_ticket_context':
                st.write(f"{data['channel']} · {data['message']}")
                st.write('核实证据：' + ('；'.join(data['evidence']) or '暂无'))
                st.write('协同记录：' + data['collaboration_note'])
                for item in data['history']:
                    st.caption(f"历史工单 {item['ticket_id']}：{item['summary']}")
            elif tool == 'evaluate_policy':
                html(f'<div class="package-heading"><strong>{e(data["rule_id"])}</strong>'
                     f'<span class="pill {"green" if data["eligible"] else "amber"}">{"条件满足" if data["eligible"] else "待进一步核实"}</span></div>')
                html(f'<div class="policy-number"><small>规则上限 USD</small> {e(data["max_amount"])}</div>')
                st.write(data['reason'])
                if data['missing_evidence']:
                    st.warning('待补充：' + '、'.join(data['missing_evidence']))
                st.caption(data['rule_version'] + ' · 证据引用：' + ('；'.join(data['evidence_refs']) or '暂无'))


def complaint_progress(state):
    if not any(k.startswith('A1003:') for k in state['evidence']):
        return
    evidence = state['evidence']
    drafts = [d for d in state['drafts'].values() if d['order_id'] == 'A1003' and d['status'] != '已取消']
    records = [r for r in state['records'] if r['order_id'] == 'A1003']
    checked = 'A1003:get_ticket_context' in evidence
    stages = [('受理', checked), ('核实', checked and bool(evidence['A1003:get_ticket_context']['evidence'])),
              ('判定', 'A1003:evaluate_policy' in evidence), ('方案', bool(drafts)),
              ('挽留话术', any(d['action_type'] == 'partial_refund' for d in drafts)),
              ('模拟执行', bool(records)), ('复盘摘要', bool(records))]
    st.subheader('客诉处理进度')
    steps = ''.join(f'<span class="progress-step {"done" if complete else ""}">{"✓" if complete else "○"} {e(name)}</span>' for name, complete in stages)
    html(f'<div class="progress-track">{steps}</div>')
    st.caption('挽留节点表示已生成沟通方案，不表示客户接受；客户反馈保持待跟进。')


def draft_cards(state, busy):
    pending = [d for d in state['drafts'].values() if d['status'] in ('待确认', '待人工审批')]
    if not pending:
        return
    heading('03', '待处理方案', '先核对依据与沟通内容，再确认模拟执行')
    for draft in pending:
        with st.container(key='proposal_' + draft['draft_id']):
            html(f'<div class="proposal-heading"><div><h3>{e(ACTION_NAMES[draft["action_type"]])}</h3><small>订单 {e(draft["order_id"])}</small></div>'
                 f'<span class="pill {"amber" if draft["status"] == "待人工审批" else "green"}">{e(draft["status"])}</span></div>'
                 f'<div class="proposal-amount"><small>USD</small>{e(draft["amount"])}</div>')
            st.caption(f"依据：{draft['rule_id']} · " + '；'.join(draft['evidence_refs']))
            with st.container(key='reply_' + draft['draft_id']):
                st.caption('客户沟通草稿')
                st.write(draft['reply'])
            if draft['status'] == '待人工审批':
                st.warning('该方案需要人工审批，本 Demo 不提供越权执行入口。')
            if st.button('确认模拟执行', key='confirm_' + draft['draft_id'], type='primary',
                         disabled=busy or draft['status'] != '待确认', width='stretch'):
                outcome = execute_action(state, draft['draft_id'], confirmed=True)
                st.session_state.notice = (outcome['message'] or outcome['data']['status'] + '，回执 ' + outcome['data']['receipt']) if outcome['ok'] else outcome['message']
                st.rerun()
            if st.button('取消方案', key='cancel_' + draft['draft_id'], disabled=busy):
                draft['status'] = '已取消'
                st.rerun()


def main():
    st.set_page_config(page_title='售后 Agent 工作台', page_icon='📦', layout='centered')
    style()
    if 'demo' not in st.session_state:
        st.session_state.demo = new_state()
        st.session_state.busy = False
        st.session_state.pending = None
        st.session_state.notice = ''
    state = st.session_state.demo
    settings = config.load_config()
    busy = st.session_state.busy
    header(state, bool(settings['api_key']))
    unavailable = not settings['api_key'] or state['question_count'] >= 20
    with st.container(key='launchpad'):
        heading('01', '开始一次处理', '选择业务场景，或者在下方直接输入你的问题')
        selected = st.selectbox('选择演示场景', list(SCENARIOS), key='scenario', on_change=switch_scenario, disabled=busy)
        order_id, example, description = SCENARIOS[selected]
        html(f'<div class="scenario-note"><span class="scenario-icon" aria-hidden="true">◇</span><div>'
             f'<strong>{e(description)}</strong><p>当前案例订单 {e(order_id)} · 支持继续追问</p></div></div>')
        html(f'<div class="prompt-example"><small>试试这样问</small><p>{e(example)}</p></div>')
        if not settings['api_key']:
            st.warning('模型暂未配置，请联系演示者完成服务端配置。你可以先查看场景说明。')
        start_col, reset_col = st.columns([2, 1])
        with start_col:
            st.button('一键体验', key='try_demo', type='primary', disabled=busy or unavailable,
                      on_click=queue_prompt, args=(example,), width='stretch')
        with reset_col:
            st.button('重置演示', key='reset_demo', disabled=busy, on_click=reset_demo, width='stretch')
        html('<div class="workspace-hint"><strong>模拟业务演示</strong> · 订单与政策为样例。索赔、退款和回复仅在本次会话模拟，不操作真实业务。</div>')
    html('<div class="section-spacer"></div>')
    if st.session_state.notice:
        st.success(st.session_state.notice)
    if state['chat']:
        st.subheader('与 Agent 协作')
    for message in state['chat']:
        with st.chat_message(message['role']):
            st.markdown(message['content'])
    prompt = st.chat_input('试着问：另一个包裹在哪？或查询 A1004 妥投未收到', max_chars=1000, disabled=busy or unavailable)
    if prompt:
        queue_prompt(prompt)
        st.rerun()
    if state['last_error']:
        st.error(state['last_error'])
        st.button('重试上个问题', key='retry', disabled=busy or unavailable, on_click=queue_prompt, args=(state['last_prompt'],))
    if st.session_state.pending:
        pending = st.session_state.pending
        st.session_state.pending = None
        transport = None
        try:
            with st.status('Agent 正在查询和核实…', expanded=True) as status:
                transport = config.DeepSeekTransport(settings['api_key'], settings['model'])
                def progress(event):
                    st.write(('✓ ' if event['ok'] else '⚠ ') + TOOL_NAMES.get(event['tool'], event['tool']))
                outcome = run_agent(state, pending, order_id, transport, on_event=progress)
                status.update(label='处理完成' if outcome['ok'] else '本次处理未完成', state='complete' if outcome['ok'] else 'error')
        except Exception:
            state['last_prompt'] = pending
            state['last_error'] = '模型服务暂时无法启动，请联系演示者检查配置。'
        finally:
            st.session_state.busy = False
            if transport:
                transport.close()
        st.rerun()
    if state['events']:
        with st.expander(f"工具执行记录 · {len(state['events'])} 次", expanded=False):
            for event in state['events']:
                st.write(f"{'✓' if event['ok'] else '⚠'} {TOOL_NAMES.get(event['tool'], event['tool'])} · {event['duration_ms']} ms")
                st.caption(json.dumps(event['args'], ensure_ascii=False) + ' · ' + event['summary'])
    evidence_cards(state)
    complaint_progress(state)
    draft_cards(state, busy)
    html('<div class="section-spacer"></div>')
    heading('✓', '本次售后记录', '每一笔模拟处理，都有对应回执')
    if not state['records']:
        empty('▤', '还没有执行记录', '处理方案经你确认后，回执与跟进摘要会保存在这里。')
    for record in reversed(state['records']):
        with st.container(key='record_' + record['record_id']):
            html(f'<div class="record-heading"><strong>{e(record["order_id"])} · {e(ACTION_NAMES[record["action_type"]])}</strong>'
                 f'<span class="pill green">{e(record["status"])}</span></div>')
            st.write(f"USD {record['amount']} · {record['receipt']}")
            st.caption(record['summary'])
            st.caption('客户反馈：' + record['customer_feedback'])
    html('<div class="footer-note"><span>业务日期 2026-11-28 · UTC+8</span><span>会话数据临时保存 · 刷新或重连可能重置</span></div>')
