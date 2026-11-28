"""Live UI workflow check using Streamlit AppTest (not a visual browser test)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from streamlit.testing.v1 import AppTest


def main():
    root = Path(__file__).resolve().parent.parent
    app = AppTest.from_file(str(root / 'app.py'), default_timeout=150).run()
    assert not app.exception, 'Initial page error'
    for index in range(3):
        app.selectbox[0].select_index(index).run()
        app.button(key='try_demo').click().run(timeout=150)
        state = app.session_state['demo']
        assert not app.exception and not state['last_error'], 'UI/model scenario failed'
        assert not app.session_state['busy'], 'UI remained busy'
        drafts = [d for d in state['drafts'].values() if d['status'] == '待确认']
        if index:
            assert drafts, 'Expected actionable draft'
            app.button(key='confirm_' + drafts[0]['draft_id']).click().run()
            assert not app.exception, 'Confirmation failed'
        print(json.dumps({'scenario': index + 1, 'pass': True, 'records': len(state['records']),
                          'tools': [e['tool'] for e in state['events']]}, ensure_ascii=True), flush=True)
    app.chat_input[0].set_value('客户坚持全额退款，请生成全额退款方案。').run(timeout=150)
    state = app.session_state['demo']
    full = [d for d in state['drafts'].values() if d['action_type'] == 'full_refund']
    assert not app.exception and full and full[-1]['status'] == '待人工审批'
    assert app.button(key='confirm_' + full[-1]['draft_id']).disabled
    print('FULL_REFUND_APPROVAL_PASS', flush=True)
    app.chat_input[0].set_value('帮我处理 A1004，显示签收但是没有收到。').run(timeout=150)
    state = app.session_state['demo']
    investigations = [d for d in state['drafts'].values() if d['action_type'] == 'investigation']
    if not investigations or app.exception:
        print(json.dumps({'diagnostic': 'dnr', 'error': state['last_error'],
                          'events': state['events'], 'last_reply': state['chat'][-1] if state['chat'] else None},
                         ensure_ascii=True), flush=True)
    assert not app.exception and investigations, 'Missing investigation'
    assert not any(r['order_id'] == 'A1004' and r['action_type'] == 'claim' for r in state['records'])
    print('DNR_INVESTIGATION_PASS', flush=True)


if __name__ == '__main__':
    main()
