import importlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src import briefing, state
from src.fetchers import fetch_rss


class BriefingTests(unittest.TestCase):
    first_url = "https://example.com/first"
    second_url = "https://example.com/second"
    feed_url = "https://example.com/feed"
    source = "OpenAI News"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.history = self.root / "state.json"
        self.addCleanup(importlib.reload, state)
        self.enterContext(patch.dict(os.environ, NEWS_SUMMARY_STATE=str(self.history)))
        importlib.reload(state)
        self.before = json.dumps({"seenArticles": {}, "seenTweets": {"prior": time.time()}})
        self.history.write_text(self.before, encoding="utf-8")

        self.enterContext(patch.object(briefing, "ROOT", self.root))
        self.enterContext(patch.object(briefing, "load_sources", return_value=[
            {"name": self.source, "type": "rss", "url": self.feed_url},
        ]))
        self.enterContext(patch("src.fetchers.rss.feedparser.parse", return_value=SimpleNamespace(entries=[
            {"title": "First", "link": self.first_url},
            {"title": "Second", "link": self.second_url},
        ])))
        self.enterContext(patch.object(briefing.trafilatura, "fetch_url", return_value="<html>"))
        self.enterContext(patch.object(briefing.trafilatura, "extract", return_value="Texto. " * 80))
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY="test-key"))
        self.client = self.enterContext(patch.object(briefing, "OpenAI"))
        self.codex = self.client.return_value.chat.completions.create
        self.codex.side_effect = self.generate

    @staticmethod
    def response(text="# Briefing", reason="stop"):
        message = SimpleNamespace(content=text)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=reason)])

    @staticmethod
    def model_input(call):
        return call.kwargs["messages"][-1]["content"]

    def generate(self, **kwargs):
        self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)
        return self.response()

    def run_briefing(self, *args):
        with patch.object(sys, "argv", ["briefing", *args]):
            briefing.main()

    def test_live_briefing_records_only_the_sent_article(self):
        def generate_and_update_state(**kwargs):
            historial = state.load()
            state.mark_seen(historial, "seenVideos", "during-generation")
            state.save(historial)
            return self.response()

        self.codex.side_effect = generate_and_update_state
        self.run_briefing()
        model_input = self.model_input(self.codex.call_args)
        self.assertIn(self.first_url, model_input)
        self.assertNotIn(self.second_url, model_input)
        self.assertEqual(set(state.load()["seenArticles"]), {self.first_url})
        self.assertIn("during-generation", state.load()["seenVideos"])
        self.assertEqual([item["url"] for item in briefing.recoger_noticias()], [self.second_url])
        self.assertEqual(set(state.load()["seenArticles"]), {self.first_url})

    def test_default_rss_fetch_still_records_articles(self):
        self.assertEqual(len(fetch_rss(self.feed_url, self.source)), 2)
        self.assertEqual(set(state.load()["seenArticles"]), {self.first_url, self.second_url})
        self.assertEqual(fetch_rss(self.feed_url, self.source), [])

    def test_generation_failure_preserves_history(self):
        self.codex.side_effect = RuntimeError("API failed")
        with self.assertRaises(RuntimeError):
            self.run_briefing()
        self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)

    def test_empty_or_truncated_output_preserves_history(self):
        for text, reason in ((None, "stop"), ("", "stop"), (" \n", "stop"), ("# Parcial", "length")):
            with self.subTest(text=text, reason=reason):
                self.codex.side_effect = lambda **kwargs: self.response(text, reason)
                with self.assertRaises(SystemExit):
                    self.run_briefing()
                self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)

    def test_uses_gemini_endpoint_and_configured_model(self):
        with patch.dict(os.environ, GEMINI_MODEL="gemini-test"):
            self.run_briefing()
        self.assertEqual(self.client.call_args.kwargs["base_url"], briefing.GEMINI_BASE_URL)
        self.assertEqual(self.client.call_args.kwargs["api_key"], "test-key")
        self.assertEqual(self.codex.call_args.kwargs["model"], "gemini-test")
        briefings = list(self.root.glob("runs/*/briefing.md"))
        self.assertEqual([b.read_text(encoding="utf-8") for b in briefings], ["# Briefing\n"])

    def test_saved_batch_preserves_history_without_collecting(self):
        batch = self.root / "saved.json"
        batch.write_text(json.dumps([{"url": self.first_url}]), encoding="utf-8")
        self.run_briefing("--lote", str(batch))
        self.assertIn(self.first_url, self.model_input(self.codex.call_args))
        briefing.load_sources.assert_not_called()
        self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)
