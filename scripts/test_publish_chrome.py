"""Проверки публикации расширения без сети, секретов и готового dist/."""

import io
import json
import unittest
import zipfile
from contextlib import ExitStack
from unittest.mock import patch

import publish_chrome as chrome

VERSION = "1.10.0"
TOKEN = "test-token-never-print"
STATUS = {"itemId": chrome.ITEM}
UPLOADED = {"uploadState": "SUCCEEDED", "crxVersion": VERSION}


def package(version=VERSION, path="manifest.json"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(path, json.dumps({"version": version}))
    return buf.getvalue()


def revision(state, *versions):
    key = "published" if state.startswith("PUBLISHED") else "submitted"
    return {**STATUS, f"{key}ItemRevisionStatus": {
        "state": state, "distributionChannels": [{"crxVersion": v} for v in versions]}}


class PublishTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.https = stack.enter_context(patch("http.client.HTTPSConnection"))
        self.conn = self.https.return_value
        self.out = stack.enter_context(patch("sys.stdout", new_callable=io.StringIO))
        stack.enter_context(patch("time.sleep"))
        self.store = chrome.Store("publisher", TOKEN)
        self.data = package()

    def replies(self, *payloads, code=200):
        self.conn.reset_mock()
        responses = []
        for payload in payloads:
            response = io.BytesIO(json.dumps(payload).encode())
            response.status = code
            responses.append(response)
        self.conn.getresponse.side_effect = responses

    def check_publish(self, *payloads, expected=None):
        self.replies(*payloads)
        if expected is None:
            with self.assertRaises(RuntimeError):
                chrome.publish(self.store, self.data, VERSION)
        else:
            self.assertEqual(chrome.publish(self.store, self.data, VERSION), expected)
        self.assertEqual(self.conn.request.call_count, len(payloads))
        return [call.args for call in self.conn.request.call_args_list]

    def test_zip_and_tag(self):
        self.assertEqual(chrome.check_zip(self.data, "v1.10.0"), VERSION)
        for version, tag in [(VERSION, "1.10.0"), (VERSION, "v1.9.0"), ("1.2", "v1.2"),
                             ("1.02.3", "v1.02.3"), ("0.0.0", "v0.0.0"), ("65536.0.0", "v65536.0.0")]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                chrome.check_zip(package(version), tag)
        with self.assertRaises(ValueError):
            chrome.check_zip(package(path="ext/manifest.json"), "v1.10.0")
        with self.assertRaises(zipfile.BadZipFile):
            chrome.check_zip(b"broken", "v1.10.0")

    def test_preview_is_local(self):
        with patch.object(chrome, "PACKAGE") as package_path, patch("sys.argv", ["script", "preview", "v1.10.0"]):
            package_path.read_bytes.return_value = self.data
            chrome.main()
        self.https.assert_not_called()

    def test_duplicate_only_reads_status(self):
        for state in ("PENDING_REVIEW", "STAGED", "PUBLISHED_TO_TESTERS", "PUBLISHED"):
            with self.subTest(state=state):
                status, = self.check_publish(revision(state, "1.10.0.0"), expected="SKIPPED")
                self.assertEqual(status[0], "GET")

    def test_never_replace_active_submission_or_downgrade(self):
        for status in [
            revision("PENDING_REVIEW", "1.9"), revision("STAGED", "1.11"),
            revision("PUBLISHED", "1.9", "1.10.0.1"), revision("PUBLISHED"),
            revision("REJECTED", VERSION), revision("CANCELLED", VERSION), revision("UNKNOWN", "1.9"),
            {**STATUS, "takenDown": True}, {**STATUS, "lastAsyncUploadState": "IN_PROGRESS"},
        ]:
            with self.subTest(status=status):
                request, = self.check_publish(status)
                self.assertEqual(request[0], "GET")

    def test_upload_and_submit_for_review(self):
        status, upload, submit = self.check_publish(
            revision("PUBLISHED", "1.9.9"), UPLOADED,
            {"state": "PENDING_REVIEW", "warningInfo": {"warnings": [TOKEN]}}, expected="PENDING_REVIEW")
        resource = f"/v2/publishers/publisher/items/{chrome.ITEM}"
        self.assertEqual(status[:3], ("GET", resource + ":fetchStatus", None))
        self.assertEqual(upload[:3], ("POST", "/upload" + resource + ":upload", self.data))
        self.assertEqual(upload[3]["Content-Type"], "application/zip")
        self.assertEqual(submit[:2], ("POST", resource + ":publish"))
        self.assertEqual(submit[3]["Content-Type"], "application/json")
        options = json.loads(submit[2])
        self.assertEqual(options["publishType"], "DEFAULT_PUBLISH")
        self.assertIs(options["skipReview"], False)
        for call in self.https.call_args_list:
            self.assertEqual(call.args[0], "chromewebstore.googleapis.com")
        for request in (status, upload, submit):
            self.assertEqual(request[3]["Authorization"], "Bearer " + TOKEN)
        self.assertIn("::warning::", self.out.getvalue())
        self.assertNotIn(TOKEN, self.out.getvalue())

    def test_unconfirmed_upload_stops_before_publish(self):
        for result in [{"uploadState": "FAILED"}, {"uploadState": "SUCCEEDED"},
                       {**UPLOADED, "crxVersion": "1.9.9"}, {}]:
            with self.subTest(result=result):
                self.check_publish(STATUS, result)

    def test_async_upload(self):
        started = (STATUS, {"uploadState": "IN_PROGRESS"})
        waiting = {**STATUS, "lastAsyncUploadState": "IN_PROGRESS"}
        calls = self.check_publish(*started, waiting, {**STATUS, "lastAsyncUploadState": "SUCCEEDED"},
                                   {"state": "PUBLISHED"}, expected="PUBLISHED")
        self.assertEqual([c[0] for c in calls], ["GET", "POST", "GET", "GET", "POST"])
        for state in ("FAILED", "NOT_FOUND"):
            with self.subTest(state=state):
                self.check_publish(*started, waiting, {**STATUS, "lastAsyncUploadState": state})
        self.check_publish(*started, *([waiting] * 30))

    def test_publish_requires_confirmation(self):
        for result in [{}, {"state": "REJECTED"}, {"state": "CANCELLED"}]:
            with self.subTest(result=result):
                self.check_publish(STATUS, UPLOADED, result)

    def test_item_and_publisher_identity(self):
        for status in [{}, {**STATUS, "name": "publishers/other/items/" + chrome.ITEM},
                       {"name": self.store.resource, "itemId": "another"}]:
            with self.subTest(status=status):
                self.replies(status)
                with self.assertRaises(RuntimeError):
                    self.store.request("fetchStatus")
        self.replies({"name": self.store.resource})
        self.assertEqual(self.store.request("fetchStatus")["name"], self.store.resource)

    def test_http_error_never_echoes_body_or_retries(self):
        for code in (302, 401, 403, 404, 429, 500):
            with self.subTest(code=code):
                self.replies({"error": TOKEN}, code=code)
                with self.assertRaisesRegex(RuntimeError, str(code)) as error:
                    self.store.request("upload", self.data)
                self.assertNotIn(TOKEN, str(error.exception) + self.out.getvalue())
                self.conn.request.assert_called_once()
                self.conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
