import copy
import json
import unittest

from demo.agent import ProviderError, TOOLS, run_agent
from demo.business import new_state


def call(name='get_order', args=None, ident='c1'):
    return {'id': ident, 'type': 'function', 'function': {'name': name,
            'arguments': json.dumps(args if args is not None else {'order_id': 'A1001'})}}


class ScriptedTransport:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []

    def __call__(self, messages, tools, timeout):
        self.requests.append(copy.deepcopy(messages))
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


class AgentTests(unittest.TestCase):
    def test_tool_pairing_and_evidence(self):
        state = new_state()
        transport = ScriptedTransport([
            {'role': 'assistant', 'content': None, 'tool_calls': [call(), call('get_tracking', ident='c2')]},
            {'role': 'assistant', 'content': '已查询订单。'}])
        outcome = run_agent(state, '查物流', 'A1001', transport)
        self.assertTrue(outcome['ok'])
        messages = transport.requests[1]
        self.assertEqual([m['tool_call_id'] for m in messages if m['role'] == 'tool'], ['c1', 'c2'])
        self.assertEqual(len(state['events']), 2)
        self.assertIn('包裹', state['events'][1]['summary'])
        self.assertIn('A1001:get_tracking', state['evidence'])

    def test_bad_arguments_and_unknown_tool_are_returned_to_model(self):
        broken = call()
        broken['function']['arguments'] = '{'
        transport = ScriptedTransport([
            {'role': 'assistant', 'content': None, 'tool_calls': [broken, call('execute_action', {}, 'c2')]},
            {'role': 'assistant', 'content': '请重新查询。'}])
        state = new_state()
        self.assertTrue(run_agent(state, '查物流', 'A1001', transport)['ok'])
        results = [json.loads(m['content']) for m in transport.requests[1] if m['role'] == 'tool']
        self.assertTrue(all(not r['ok'] for r in results))
        self.assertEqual(state['records'], [])

    def test_request_budget(self):
        transport = ScriptedTransport([{'role': 'assistant', 'content': None, 'tool_calls': [call()]}] * 10)
        state = new_state()
        outcome = run_agent(state, '查物流', 'A1001', transport)
        self.assertFalse(outcome['ok'])
        self.assertEqual(len(transport.requests), 8)
        self.assertEqual(state['turns'], [])

    def test_transient_retry_and_error_sanitization(self):
        transport = ScriptedTransport([ProviderError('temporary', retryable=True),
                                      {'role': 'assistant', 'content': '已恢复。'}])
        self.assertTrue(run_agent(new_state(), '查物流', 'A1001', transport)['ok'])
        transport = ScriptedTransport([RuntimeError('private credential must not escape')])
        outcome = run_agent(new_state(), '查物流', 'A1001', transport)
        self.assertFalse(outcome['ok'])
        self.assertNotIn('private', str(outcome))

    def test_input_and_session_limits(self):
        state = new_state()
        transport = ScriptedTransport([])
        self.assertFalse(run_agent(state, 'a' * 1001, 'A1001', transport)['ok'])
        state['question_count'] = 20
        self.assertFalse(run_agent(state, '你好', 'A1001', transport)['ok'])
        self.assertEqual(transport.requests, [])

    def test_history_retains_complete_two_turns(self):
        state = new_state()
        for i in range(4):
            transport = ScriptedTransport([
                {'role': 'assistant', 'content': None, 'tool_calls': [call(ident=str(i))]},
                {'role': 'assistant', 'content': '查询完成'}])
            self.assertTrue(run_agent(state, f'问题{i}', 'A1001', transport)['ok'])
        self.assertEqual(len(state['turns']), 2)
        self.assertEqual(state['turns'][0][0]['content'], '问题2')
        self.assertEqual(state['turns'][0][2]['role'], 'tool')

    def test_execution_is_not_in_model_tools(self):
        self.assertEqual(len(TOOLS), 5)
        self.assertNotIn('execute_action', [t['function']['name'] for t in TOOLS])


if __name__ == '__main__':
    unittest.main()
