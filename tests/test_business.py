import unittest
from datetime import timedelta

from demo.business import DEMO_NOW, dispatch, execute_action, new_state


class BusinessTests(unittest.TestCase):
    def setUp(self):
        self.state = new_state()

    def policy(self, order='A1001', issue='logistics_stalled'):
        return dispatch(self.state, 'evaluate_policy', {'order_id': order, 'issue_type': issue})['data']

    def draft(self, order='A1001', action='claim', amount='80.00'):
        return dispatch(self.state, 'create_action_draft', {
            'order_id': order, 'action_type': action, 'amount': amount, 'reply': '模拟处理建议'})

    def test_claim_amount_and_confirmation(self):
        self.assertEqual(self.policy()['max_amount'], '80.00')
        draft = self.draft()['data']
        self.assertFalse(execute_action(self.state, draft['draft_id'])['ok'])
        result = execute_action(self.state, draft['draft_id'], confirmed=True)
        self.assertTrue(result['ok'])
        self.assertEqual(result['data']['status'], '已模拟提交')
        self.assertEqual(result, execute_action(self.state, draft['draft_id'], confirmed=True))
        self.assertEqual(len(self.state['records']), 1)
        self.assertFalse(self.policy()['eligible'])

    def test_claim_time_boundaries(self):
        package = self.state['data']['packages']['A1001'][0]
        for shipped, stale, expected in [(15, 10, True), (14, 10, False), (15, 9, False)]:
            with self.subTest(shipped=shipped, stale=stale):
                package['shipped_at'] = (DEMO_NOW - timedelta(days=shipped)).isoformat()
                package['events'][-1]['at'] = (DEMO_NOW - timedelta(days=stale)).isoformat()
                self.assertEqual(self.policy()['eligible'], expected)

    def test_claim_cap_and_invalid_amounts(self):
        self.state['data']['orders']['A1001']['paid_amount'] = '150.00'
        self.assertEqual(self.policy()['max_amount'], '100.00')
        for amount in ['101', '-1', 'NaN', 'Infinity', '1.001', True]:
            self.assertFalse(self.draft(amount=amount)['ok'], str(amount))

    def test_claim_amount_is_exact_policy_amount(self):
        self.assertFalse(self.draft(amount='1')['ok'])
        draft = self.draft()['data']
        self.state['drafts'][draft['draft_id']]['amount'] = '1.00'
        self.assertFalse(execute_action(self.state, draft['draft_id'], confirmed=True)['ok'])

    def test_duplicate_refund_resolves_new_draft_without_extra_payment(self):
        first = self.draft('A1003', 'partial_refund', '20')['data']
        original = execute_action(self.state, first['draft_id'], confirmed=True)['data']
        second = self.draft('A1003', 'partial_refund', '10')['data']
        result = execute_action(self.state, second['draft_id'], confirmed=True)
        self.assertTrue(result['ok'])
        self.assertEqual(result['data']['record_id'], original['record_id'])
        self.assertEqual(self.state['drafts'][second['draft_id']]['status'], '已关联已有记录')
        self.assertIn('已有', result['message'])
        self.assertEqual(len(self.state['records']), 1)

    def test_delivered_not_received_requires_investigation(self):
        result = self.policy('A1004', 'delivered_not_received')
        self.assertFalse(result['eligible'])
        self.assertTrue(result['missing_evidence'])
        self.assertFalse(self.draft('A1004')['ok'])
        draft = self.draft('A1004', 'investigation', '0')['data']
        self.assertTrue(execute_action(self.state, draft['draft_id'], confirmed=True)['ok'])

    def test_split_packages(self):
        result = dispatch(self.state, 'get_tracking', {'order_id': 'A1002'})
        self.assertEqual(len(result['data']['packages']), 2)

    def test_refund_limit_and_approval(self):
        self.assertEqual(self.policy('A1003', 'damaged')['max_amount'], '20.00')
        full = self.draft('A1003', 'full_refund', '100')['data']
        self.assertEqual(full['status'], '待人工审批')
        self.assertFalse(execute_action(self.state, full['draft_id'], confirmed=True)['ok'])
        part = self.draft('A1003', 'partial_refund', '20')['data']
        result = execute_action(self.state, part['draft_id'], confirmed=True)
        self.assertTrue(result['ok'])
        self.assertEqual(result['data']['customer_feedback'], '待反馈')

    def test_no_negative_compensation_and_missing_evidence(self):
        for cost in ['100', '120']:
            self.state['data']['orders']['A1003']['cost'] = cost
            self.assertEqual(self.policy('A1003', 'damaged')['max_amount'], '0.00')
        self.state['data']['tickets']['A1003']['evidence'] = []
        self.assertFalse(self.draft('A1003', 'partial_refund', '10')['ok'])

    def test_revalidation_and_cross_session(self):
        draft = self.draft()['data']
        self.assertFalse(execute_action(new_state(), draft['draft_id'], confirmed=True)['ok'])
        self.state['data']['packages']['A1001'][0]['status'] = 'delivered'
        self.assertFalse(execute_action(self.state, draft['draft_id'], confirmed=True)['ok'])

    def test_tools_validate_and_do_not_expose_execution(self):
        for name, args in [('get_order', {'order_id': 'NOPE'}), ('execute_action', {}),
                           ('get_order', {'order_id': 2}), ('get_order', {'order_id': 'A1001', 'extra': 1}),
                           ('evaluate_policy', {'order_id': 'A1001', 'issue_type': 'invented'})]:
            self.assertFalse(dispatch(self.state, name, args)['ok'])

    def test_state_and_return_values_are_isolated(self):
        result = dispatch(self.state, 'get_order', {'order_id': 'A1001'})
        result['data']['paid_amount'] = '0'
        self.assertEqual(self.state['data']['orders']['A1001']['paid_amount'], '80.00')
        self.state['data']['orders']['A1001']['paid_amount'] = '0'
        self.assertEqual(new_state()['data']['orders']['A1001']['paid_amount'], '80.00')


if __name__ == '__main__':
    unittest.main()
