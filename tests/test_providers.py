"""Unit tests for read-only provider metadata loading."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from plumbgate.providers import ProviderInfo, load_provider_metadata


class TestProviders(unittest.TestCase):
    def test_missing_file_returns_empty_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does_not_exist.json"
            self.assertEqual(load_provider_metadata(missing), [])

    def test_malformed_json_returns_empty_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "providers.json"
            bad.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(load_provider_metadata(bad), [])

    def test_list_format_and_secret_stripping(self) -> None:
        payload = {
            "providers": [
                {
                    "id": "openai",
                    "name": "OpenAI",
                    "type": "openai",
                    "enabled": True,
                    "default_model": "gpt-4o-mini",
                    "base_url": "https://api.openai.com/v1",
                    "api_key": "sk-SUPER-SECRET-123",
                    "token": "tok-secret",
                    "secret": "my-secret",
                    "password": "pw",
                    "credential": "cred",
                    "unknown_extra": 42,
                },
                {
                    "id": "local",
                    "name": "Ollama Local",
                    "type": "ollama",
                    "enabled": False,
                    "model": "llama3",
                    "url": "http://localhost:11434",
                },
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "providers.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            items = load_provider_metadata(p)
            self.assertEqual(len(items), 2)

            first = items[0]
            self.assertIsInstance(first, ProviderInfo)
            self.assertEqual(first.id, "openai")
            self.assertEqual(first.name, "OpenAI")
            self.assertEqual(first.type, "openai")
            self.assertTrue(first.enabled)
            self.assertEqual(first.default_model, "gpt-4o-mini")
            self.assertEqual(first.base_url, "https://api.openai.com/v1")

            serialized = json.dumps([i.to_dict() for i in items])
            for secret_val in ("sk-SUPER-SECRET-123", "tok-secret", "my-secret", "pw", "cred"):
                self.assertNotIn(secret_val, serialized)

            second = items[1]
            self.assertEqual(second.id, "local")
            self.assertFalse(second.enabled)
            self.assertEqual(second.default_model, "llama3")
            self.assertEqual(second.base_url, "http://localhost:11434")

    def test_dict_map_format(self) -> None:
        payload = {
            "anthropic": {
                "name": "Anthropic",
                "type": "anthropic",
                "default_model": "claude-3-5-sonnet",
                "api_key": "sk-ant-secret",
            },
            "api_keys": {"should_be_ignored": "secret"},
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "providers.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            items = load_provider_metadata(p)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].id, "anthropic")
            self.assertEqual(items[0].default_model, "claude-3-5-sonnet")


    def test_base_url_credentials_and_query_are_never_displayed(self):
        # PG-33
        payload = {"providers": [{"id": "x", "base_url": "https://user:pass@host.example:8443/v1?api_key=s3cret#frag"}]}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "providers.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            (item,) = load_provider_metadata(p)
        self.assertEqual(item.base_url, "https://host.example:8443/v1")


    def test_schemeless_base_url_credentials_are_never_displayed(self):
        from plumbgate.providers import _display_url
        self.assertEqual(_display_url("user:secret@api.example.com/v1?k=s"), "api.example.com/v1")
        self.assertEqual(_display_url("api.example.com/v1"), "api.example.com/v1")


if __name__ == "__main__":
    unittest.main()
