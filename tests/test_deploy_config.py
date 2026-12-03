"""Validate commit-pinned deployment helper without using any network or credentials."""
import contextlib
import io
import os
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from deploy.request_render import hook_for_commit, main


SHA = "0123456789abcdef0123456789abcdef01234567"
WEB = "https://api.render.com/deploy/srv-web?key=synthetic-web-secret"
WORKER = "https://api.render.com/deploy/srv-worker?key=synthetic-worker-secret"
ENV = {"GITHUB_SHA": SHA, "RENDER_WEB_DEPLOY_HOOK": WEB, "RENDER_WORKER_DEPLOY_HOOK": WORKER}


class DeployTest(unittest.TestCase):
    def test_pins_full_commit_and_rejects_unsafe_hooks(self):
        self.assertEqual(parse_qs(urlsplit(hook_for_commit(WEB, SHA)).query), {
            "key": ["synthetic-web-secret"], "ref": [SHA],
        })
        for url in (WEB.replace("https:", "http:"), WEB.replace("api.render.com", "evil.test"),
                    WEB + "&ref=main", WEB + "#part", WEB.replace("key=", "token=")):
            with self.subTest(url=url), self.assertRaises(ValueError):
                hook_for_commit(url, SHA)
        with self.assertRaises(ValueError):
            hook_for_commit(WEB, "main")

    def test_requires_both_distinct_valid_hooks_before_requesting(self):
        for other in ("", WEB, WEB.replace("web-secret", "different-secret")):
            with self.subTest(other=other), patch.dict(os.environ, ENV | {
                    "RENDER_WORKER_DEPLOY_HOOK": other,
            }, clear=True), patch("deploy.request_render.build_opener") as opener, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(), 1)
                opener.assert_not_called()

    def test_submits_commit_to_both_and_does_not_claim_deployed(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.status = 202
        with patch.dict(os.environ, ENV, clear=True), \
                patch("deploy.request_render.build_opener", return_value=opener), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(), 0)
        self.assertIn("not deployments verified", out.getvalue())
        self.assertNotIn("synthetic-", out.getvalue())
        self.assertEqual(opener.open.call_count, 2)
        for call in opener.open.call_args_list:
            request = call.args[0]
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(parse_qs(urlsplit(request.full_url).query)["ref"], [SHA])

    def test_partial_failure_preserves_status_without_revealing_key(self):
        opener = MagicMock()
        accepted = MagicMock()
        accepted.__enter__.return_value.status = 200
        opener.open.side_effect = [accepted, RuntimeError(WORKER)]
        with patch.dict(os.environ, ENV, clear=True), \
                patch("deploy.request_render.build_opener", return_value=opener), \
                contextlib.redirect_stderr(io.StringIO()) as err, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(), 1)
        self.assertIn("Previously accepted: web", err.getvalue())
        self.assertNotIn("synthetic-", err.getvalue())
