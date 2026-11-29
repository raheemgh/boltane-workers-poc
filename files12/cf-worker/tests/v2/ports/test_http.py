"""test_http - the HTTP port: its reply type, its failure names, and that a fake can stand in for it.

Level:   L1
Stage:   V2-03A
"""

import ast
import dataclasses
import inspect
import unittest

from app.v2.ports import http
from app.v2.ports.http import FAIL_CONNECT, FAIL_NETWORK, FAIL_TIMEOUT, HttpPort, HttpReply
from v2_outbound_fakes import FakeClock, FakeHttp


class HttpPortTest(unittest.TestCase):
    def test_http__a_reply_without_an_answer_says_why(self):
        reply = HttpReply(failure=FAIL_TIMEOUT)
        self.assertEqual((reply.status, reply.body, reply.failure), (0, None, "timeout"))

    def test_http__the_failure_names_are_stable(self):
        self.assertEqual({FAIL_CONNECT, FAIL_TIMEOUT, FAIL_NETWORK}, {"connect", "timeout", "network"})

    def test_http__the_reply_is_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            HttpReply().status = 200

    def test_http__a_scripted_fake_satisfies_the_port(self):
        self.assertIsInstance(FakeHttp(FakeClock()), HttpPort)
        self.assertNotIsInstance(object(), HttpPort)

    def test_http__the_module_imports_only_the_standard_library(self):
        modules = set()
        for node in ast.walk(ast.parse(inspect.getsource(http))):
            if isinstance(node, ast.ImportFrom):
                modules.add(node.module)
            elif isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
        self.assertEqual(modules, {"collections.abc", "dataclasses", "typing"})


if __name__ == "__main__":
    unittest.main()
