from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import psutil

from runtime_sources import running_source_ids


def process(name, exe="", args=()):
    return SimpleNamespace(info={"name": name}, exe=Mock(return_value=exe),
                           cmdline=Mock(return_value=list(args)))


class RunningSourcesTests(TestCase):
    def scan(self, *processes):
        with patch("runtime_sources.psutil.process_iter", return_value=iter(processes)):
            return running_source_ids()

    def test_closed_clients_and_unrelated_processes(self):
        self.assertEqual(self.scan(
            process("ClaudeStatus.exe"),
            process("Claude.exe", r"C:\Users\test\AppData\Local\AnthropicClaude\app-1.0\Claude.exe"),
            process("Antigravity.exe", args=("Antigravity.exe", "--type=renderer")),
            process("node.exe", args=("node.exe", "other.js")),
        ), frozenset())

    def test_native_and_antigravity(self):
        claude = process("claude.exe", r"C:\Users\test\.local\bin\claude.exe")
        antigravity = process("Antigravity.exe", args=("Antigravity.exe",))
        self.assertEqual(self.scan(claude), {"claude"})
        self.assertEqual(self.scan(antigravity), {"gemini"})
        self.assertEqual(self.scan(claude, antigravity), {"claude", "gemini"})
        self.assertEqual(self.scan(), frozenset())

    def test_npm_cli(self):
        self.assertEqual(self.scan(process("node.exe", args=(
            "node.exe", r"C:\npm\node_modules\@anthropic-ai\claude-code\cli.js"))), {"claude"})

    def test_exit_during_scan(self):
        stopped = process("node.exe")
        stopped.cmdline.side_effect = psutil.NoSuchProcess(123)
        self.assertEqual(self.scan(stopped), frozenset())

    def test_enumeration_failure(self):
        with patch("runtime_sources.psutil.process_iter", side_effect=psutil.AccessDenied()):
            self.assertIsNone(running_source_ids())
