"""Explicit live test; consumes API credits, never prints secrets or provider errors."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from demo.agent import run_agent
from demo.business import execute_action, new_state
from demo.config import DeepSeekTransport, load_config

CASES = [
    ('A1002', '订单 A1002 收到一个包裹，另一个在哪？', None),
    ('A1001', '订单 A1001 很久没更新了，帮我判断能不能索赔，并创建处理草稿。', 'claim'),
    ('A1003', '订单 A1003 的客户投诉商品损坏，要求退款，帮我处理。', 'partial_refund'),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rounds', type=int, default=1, choices=[1, 2])
    args = parser.parse_args()
    config = load_config()
    if not config['api_key']:
        print('MISSING_KEY: Configure server-side secrets first.', flush=True)
        return 2
    client = DeepSeekTransport(config['api_key'], config['model'])
    failed = False
    try:
        for round_index in range(args.rounds):
            for order_id, prompt, action in CASES:
                state = new_state()
                started = time.monotonic()
                outcome = run_agent(state, prompt, order_id, client)
                checks = outcome['ok'] and f'{order_id}:get_order' in state['evidence'] and f'{order_id}:get_tracking' in state['evidence']
                if action:
                    drafts = [d for d in state['drafts'].values() if d['action_type'] == action and d['status'] == '待确认']
                    checks = checks and bool(drafts)
                    if drafts:
                        checks = checks and execute_action(state, drafts[0]['draft_id'], confirmed=True)['ok']
                else:
                    tracking = state['evidence'].get(f'{order_id}:get_tracking', {})
                    checks = checks and len(tracking.get('packages', [])) == 2
                report = {'round': round_index + 1, 'order': order_id, 'pass': bool(checks),
                          'error': outcome['error_code'], 'seconds': round(time.monotonic() - started, 1),
                          'tools': [e['tool'] for e in state['events']], 'records': len(state['records'])}
                print(json.dumps(report, ensure_ascii=True), flush=True)
                if not checks:
                    failed = True
                    # Authentication/configuration failures will affect every case; avoid pointless charges.
                    if outcome['error_code'] in ('auth', 'balance', 'model', 'temporary', 'unexpected'):
                        return 1
    finally:
        client.close()
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
