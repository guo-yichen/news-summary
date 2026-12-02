import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
import httpx
from openai import RateLimitError
from src.fetchers.base import RawItem
from src.summarize import summarize

ITEMS = [RawItem('Example', 'rss', 'Test', 'Content', 'https://example.com')]

def response(text='A real digest', reason='stop'):
    stream = MagicMock()
    stream.__iter__.return_value = iter([
        SimpleNamespace(choices=[]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text), finish_reason=None)]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None), finish_reason=reason)]),
    ])
    return stream

class SummarizeTests(unittest.TestCase):
    def setUp(self):
        self.patcher = patch('src.summarize.OpenAI')
        self.factory = self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.call = self.factory.return_value.chat.completions.create
        self.call.side_effect = lambda **kwargs: response()

    @patch.dict('os.environ', {}, clear=True)
    def test_migrated_default(self):
        self.assertEqual(summarize(ITEMS, api_key='test'), 'A real digest')
        args = self.call.call_args.kwargs
        self.assertEqual(args['model'], 'kimi-k3')
        self.assertTrue(args['stream'])
        self.assertEqual(args['max_tokens'], 32768)
        self.assertEqual(args['extra_body'], {'thinking': {'type': 'disabled'}})

    @patch.dict('os.environ', {'KIMI_MODEL': 'custom-model'})
    def test_configurable_model(self):
        summarize(ITEMS, api_key='test')
        self.assertEqual(self.call.call_args.kwargs['model'], 'custom-model')
        summarize(ITEMS, api_key='test', model='explicit-model')
        self.assertEqual(self.call.call_args.kwargs['model'], 'explicit-model')

    @patch('src.summarize.time.sleep')
    def test_rate_limit_must_fail(self, sleep):
        self.call.side_effect = RateLimitError('rate limited', response=httpx.Response(429,request=httpx.Request('POST','https://example.com')), body={'error':{'code':'rate_limit_reached'}})
        with self.assertRaises(RuntimeError):
            summarize(ITEMS, api_key='test')
        self.assertEqual(self.call.call_count, 3)

    def test_empty_and_truncated_responses_fail(self):
        for text, reason in [('', 'stop'), (None, 'stop'), ('partial', 'length'), ('partial', None)]:
            with self.subTest(text=text, reason=reason):
                self.call.side_effect = lambda **kwargs: response(text, reason)
                with self.assertRaises(RuntimeError):
                    summarize(ITEMS, api_key='test')

    @patch('src.runner.fetch_all', return_value=ITEMS)
    @patch('src.runner.summarize', side_effect=RuntimeError('API failed'))
    @patch('src.runner.load_config', return_value={'sources': []})
    def test_runner_writes_nothing_when_generation_fails(self, *_):
        from src.runner import run
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                run(output_dir=tmp, api_key='test')
            self.assertEqual(list(Path(tmp).iterdir()), [])

if __name__ == '__main__':
    unittest.main()
