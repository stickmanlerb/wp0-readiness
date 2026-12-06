"""Guards for the WP-0 boundary: offline code and synthetic-only fixtures."""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "telnetlib", "xmlrpc", "asyncio",
    "subprocess", "multiprocessing", "ctypes", "requests", "httpx", "aiohttp", "paramiko", "scapy",
}
IPV4 = re.compile(rb"\b(?:\d{1,3}\.){3}\d{1,3}\b")
MAC = re.compile(rb"\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b")


class Safeguards(unittest.TestCase):
    def test_no_network_or_process_imports(self):
        files = list((ROOT / "mediacheck_ref").glob("*.py")) + list((ROOT / "tests").glob("*.py"))
        self._assert_imports(files, FORBIDDEN_MODULES)

    def test_tools_have_no_network_imports(self):
        """tools/ may start local Python subprocesses (mutation runner) but never touch the network."""
        self._assert_imports(list((ROOT / "tools").glob("*.py")), FORBIDDEN_MODULES - {"subprocess"})

    def _assert_imports(self, files, forbidden):
        self.assertTrue(files)
        for path in files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module]
                for name in names:
                    with self.subTest(file=path.name, module=name):
                        self.assertNotIn(name.split(".")[0], forbidden)

    def test_fixtures_contain_no_addresses(self):
        for path in (ROOT / "fixtures").rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                with self.subTest(file=str(path.relative_to(ROOT))):
                    self.assertIsNone(IPV4.search(data), "IPv4-like value in fixture")
                    self.assertIsNone(MAC.search(data), "MAC-like value in fixture")

    def test_fixture_identifiers_are_marked_synthetic(self):
        import json

        config = json.loads((ROOT / "fixtures" / "config.json").read_text(encoding="utf-8"))
        self.assertTrue(config["synthetic"])
        for group in ("devices", "observers"):
            for ident in config[group]:
                self.assertTrue(ident.startswith("synthetic-"), ident)
        for ident in config["services"]:
            self.assertTrue(ident.startswith("svc-synthetic-"), ident)


if __name__ == "__main__":
    unittest.main()
