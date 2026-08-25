import importlib.util
import json
from pathlib import Path
import unittest
from unittest import mock
import urllib.error


SCRIPT = Path(__file__).parents[1] / "scripts" / "atlas_chat.py"
SPEC = importlib.util.spec_from_file_location("atlas_chat", SCRIPT)
atlas_chat = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(atlas_chat)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, *_args):
        return json.dumps(self.payload).encode()


class AtlasChatTests(unittest.TestCase):
    @mock.patch.object(atlas_chat.urllib.request, "urlopen")
    def test_lists_only_console_text_models(self, urlopen):
        urlopen.return_value = FakeResponse(
            {
                "data": [
                    {"model": "text/model", "displayName": "Text", "type": "Text", "display_console": True},
                    {"model": "hidden/model", "displayName": "Hidden", "type": "Text", "display_console": False},
                    {"model": "image/model", "displayName": "Image", "type": "Image", "display_console": True},
                ]
            }
        )

        self.assertEqual(
            atlas_chat.list_text_models(),
            [{"model": "text/model", "name": "Text"}],
        )

    @mock.patch.object(atlas_chat.urllib.request, "urlopen")
    def test_chat_posts_once_and_returns_content(self, urlopen):
        urlopen.return_value = FakeResponse(
            {"choices": [{"message": {"content": "atlas-ok"}}]}
        )

        result = atlas_chat.chat(
            api_key="secret",
            model="text/model",
            prompt="test prompt",
        )

        self.assertEqual(result, "atlas-ok")
        self.assertEqual(urlopen.call_count, 1)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.atlascloud.ai/v1/chat/completions")
        self.assertEqual(request.get_method(), "POST")
        payload = json.loads(request.data)
        self.assertEqual(payload["max_tokens"], 512)

    @mock.patch.object(atlas_chat.urllib.request, "urlopen")
    def test_http_error_is_not_retried(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError(
            "https://api.atlascloud.ai/v1/chat/completions",
            429,
            "Too Many Requests",
            {},
            None,
        )

        with self.assertRaisesRegex(atlas_chat.AtlasError, "HTTP 429"):
            atlas_chat.chat(api_key="secret", model="text/model", prompt="test")

        self.assertEqual(urlopen.call_count, 1)

    def test_base_url_accepts_origin_or_v1_prefix(self):
        self.assertEqual(
            atlas_chat._chat_url("https://api.atlascloud.ai"),
            "https://api.atlascloud.ai/v1/chat/completions",
        )
        self.assertEqual(
            atlas_chat._chat_url("https://api.atlascloud.ai/v1"),
            "https://api.atlascloud.ai/v1/chat/completions",
        )
        self.assertEqual(
            atlas_chat._origin_url("https://api.atlascloud.ai/v1"),
            "https://api.atlascloud.ai",
        )

    def test_base_url_rejects_other_hosts(self):
        with self.assertRaisesRegex(atlas_chat.AtlasError, "api.atlascloud.ai"):
            atlas_chat._chat_url("https://example.invalid/v1")


if __name__ == "__main__":
    unittest.main()
