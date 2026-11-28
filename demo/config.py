"""Secrets stay on the server. No secret values in errors or UI."""
import os
import tomllib
from pathlib import Path

from demo.agent import ProviderError


def load_config():
    local = {}
    path = Path(__file__).resolve().parent.parent / '.streamlit' / 'secrets.toml'
    if path.exists():
        try:
            local = tomllib.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError, tomllib.TOMLDecodeError):
            pass
    return {'api_key': os.environ.get('DEEPSEEK_API_KEY') or local.get('DEEPSEEK_API_KEY', ''),
            'model': os.environ.get('DEEPSEEK_MODEL') or local.get('DEEPSEEK_MODEL', 'deepseek-flash')}


class DeepSeekTransport:
    def __init__(self, api_key, model):
        from openai import OpenAI
        self.client = OpenAI(api_key=api_key, base_url='https://api.deepseek.com', max_retries=0)
        self.model = model

    def __call__(self, messages, tools, timeout):
        import openai
        try:
            response = self.client.chat.completions.create(
                model=self.model, messages=messages, tools=tools, max_tokens=1500,
                extra_body={'thinking': {'type': 'disabled'}}, timeout=timeout)
            choice = response.choices[0]
            if choice.finish_reason == 'length':
                raise ProviderError('unexpected')
            return choice.message.model_dump(exclude_none=True)
        except openai.AuthenticationError:
            raise ProviderError('auth') from None
        except openai.APIStatusError as exc:
            if exc.status_code == 402:
                raise ProviderError('balance') from None
            if exc.status_code == 429 or exc.status_code >= 500:
                raise ProviderError('temporary', retryable=True) from None
            raise ProviderError('model') from None
        except (openai.APIConnectionError, openai.APITimeoutError):
            raise ProviderError('temporary', retryable=True) from None

    def close(self):
        self.client.close()
