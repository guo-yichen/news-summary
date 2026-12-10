import importlib
import json
import os
import subprocess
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
        self.codex = self.enterContext(patch.object(briefing.subprocess, "run", side_effect=self.generate))

    def generate(self, command, **kwargs):
        self.assertTrue(kwargs["check"])
        self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)
        output = Path(command[command.index("-o") + 1])
        output.write_text("# Briefing\n", encoding="utf-8")
        return output

    def run_briefing(self, *args):
        with patch.object(sys, "argv", ["briefing", *args]):
            briefing.main()

    def test_live_briefing_records_only_the_sent_article(self):
        def generate_and_update_state(command, **kwargs):
            self.generate(command, **kwargs)
            historial = state.load()
            state.mark_seen(historial, "seenVideos", "during-generation")
            state.save(historial)

        self.codex.side_effect = generate_and_update_state
        self.run_briefing()
        model_input = self.codex.call_args.kwargs["input"]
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
        def fail_after_writing(command, **kwargs):
            self.generate(command, **kwargs)
            raise subprocess.CalledProcessError(1, command)

        self.codex.side_effect = fail_after_writing
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_briefing()
        self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)

    def test_missing_or_blank_output_preserves_history(self):
        for content in (None, "", " \n"):
            with self.subTest(content=content):
                def generate_incomplete(command, **kwargs):
                    if content is not None:
                        output = Path(command[command.index("-o") + 1])
                        output.write_text(content, encoding="utf-8")

                self.codex.side_effect = generate_incomplete
                with self.assertRaises(SystemExit):
                    self.run_briefing()
                self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)

    def test_saved_batch_preserves_history_without_collecting(self):
        batch = self.root / "saved.json"
        batch.write_text(json.dumps([{"url": self.first_url}]), encoding="utf-8")
        self.run_briefing("--lote", str(batch))
        self.assertIn(self.first_url, self.codex.call_args.kwargs["input"])
        briefing.load_sources.assert_not_called()
        self.assertEqual(self.history.read_text(encoding="utf-8"), self.before)
