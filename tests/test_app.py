import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from demo.business import dispatch, new_state

APP = str(Path(__file__).resolve().parent.parent / 'app.py')


class AppTests(unittest.TestCase):
    def start(self):
        with patch('demo.config.load_config', return_value={'api_key': '', 'model': 'deepseek-flash'}):
            app = AppTest.from_file(APP, default_timeout=20).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def test_missing_key_is_safe_and_page_has_three_scenarios(self):
        app = self.start()
        self.assertEqual(len(app.selectbox[0].options), 3)
        self.assertTrue(app.button(key='try_demo').disabled)
        self.assertTrue(app.warning)

    def test_confirmation_updates_records(self):
        app = self.start()
        state = app.session_state['demo']
        draft = dispatch(state, 'create_action_draft', {
            'order_id': 'A1001', 'action_type': 'claim', 'amount': '80', 'reply': '模拟回复'})['data']
        app.run()
        app.button(key='confirm_' + draft['draft_id']).click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.session_state['demo']['records']), 1)
        self.assertTrue(app.success)

    def test_reset_preserves_cost_count_and_isolation(self):
        app = self.start()
        app.session_state['demo']['question_count'] = 5
        app.session_state['demo']['data']['orders']['A1001']['paid_amount'] = '1'
        app.button(key='reset_demo').click().run()
        self.assertEqual(app.session_state['demo']['question_count'], 5)
        self.assertEqual(app.session_state['demo']['data']['orders']['A1001']['paid_amount'], '80.00')
        self.assertEqual(self.start().session_state['demo']['question_count'], 0)

    def test_switch_clears_pending_context(self):
        app = self.start()
        app.session_state['demo']['chat'] = [{'role': 'user', 'content': '旧问题'}]
        app.selectbox[0].select_index(1).run()
        self.assertEqual(app.session_state['demo']['chat'], [])
        self.assertEqual(len(app.exception), 0)


if __name__ == '__main__':
    unittest.main()
