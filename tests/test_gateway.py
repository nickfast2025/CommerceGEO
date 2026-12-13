import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import URLError

from commercegeo.gateway import StopCapture, ask


PRODUCT = {"sku": "P1", "name": "轻薄本", "price": 4999, "stock": True, "description": "16 GB 内存"}
ANSWER = {"action": "recommend", "items": [{"sku": "P1", "facts": {"ram_gb": 16}}], "reason": "符合内存要求。"}


class LocalModel(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers.get("Authorization"), body))
        if self.path.startswith(("/redirect-same/", "/redirect-cross/")):
            self.send_response(307)
            host = "localhost" if self.path.startswith("/redirect-cross/") else "127.0.0.1"
            self.send_header("Location", f"http://{host}:{self.server.server_port}/target")
            self.end_headers()
            return
        if self.path.startswith("/denied/") or self.path.startswith("/status/"):
            status = 401 if self.path.startswith("/denied/") else int(self.path.split("/")[2])
            self.send_response(status)
            self.end_headers()
            self.wfile.write(b'secret-from-body')
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        content = getattr(self.server, "model_reply", json.dumps(ANSWER, ensure_ascii=False))
        if self.path.startswith("/fenced/"):
            content = "```json\n" + content + "\n```"
        if self.path.startswith("/invalid/"):
            content = "provider-private-text"
        if self.path.startswith("/array/"):
            content = "[]"
        default_envelope = {"choices": [{"message": {"content": content}}]}
        envelope = getattr(self.server, "envelope", default_envelope)
        self.wfile.write(json.dumps(envelope).encode())


class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), LocalModel)
        cls.server.requests = []
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        self.server.requests.clear()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def call(self, path="", **overrides):
        args = dict(base_url=self.base + path, model="local-test", api_key="",
                    question="找内存 16 GB 的电脑", products=[PRODUCT])
        args.update(overrides)
        return ask(**args)

    def test_request_and_response(self):
        result = self.call(products=[dict(PRODUCT, internal_answer="hidden")], api_key="test-key")
        self.assertEqual(result, ANSWER)
        path, auth, body = self.server.requests[0]
        self.assertEqual((path, auth), ("/v1/chat/completions", "Bearer test-key"))
        self.assertEqual(body["model"], "local-test")
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        self.assertEqual(json.loads(body["messages"][1]["content"]),
                         {"question": "找内存 16 GB 的电脑", "products": [PRODUCT]})
        self.assertIn("四款", body["messages"][0]["content"])

    def test_base_url_forms_and_fenced_output(self):
        for path, expected in [("/v1/", "/v1/chat/completions"),
                               ("/v1/chat/completions", "/v1/chat/completions"),
                               ("/fenced/api", "/fenced/api/chat/completions")]:
            with self.subTest(path=path), patch("os.environ", {"OPENAI_API_KEY": "private-env-key"}):
                self.assertEqual(self.call(path), ANSWER)
                self.assertEqual(self.server.requests[-1][:2], (expected, None))

    def test_same_origin_redirect_keeps_post_and_cross_origin_stops(self):
        self.assertEqual(self.call("/redirect-same", api_key="test-key"), ANSWER)
        self.assertEqual(self.server.requests[-1][:2], ("/target", "Bearer test-key"))
        self.server.requests.clear()
        with self.assertRaisesRegex(RuntimeError, "重定向"):
            self.call("/redirect-cross", api_key="test-key")
        self.assertEqual(len(self.server.requests), 1)

    def test_errors_do_not_echo_response_or_key(self):
        for path, marker in [("/denied", "401"), ("/array", "JSON"), ("/invalid", "JSON")]:
            with self.subTest(path=path), self.assertRaisesRegex(RuntimeError, marker) as caught:
                self.call(path, api_key="private-key")
            message = str(caught.exception)
            for private in ["private-key", "secret-from-body", "provider-private-text"]:
                self.assertNotIn(private, message)

    def test_invalid_settings_fail_before_sending(self):
        for settings in [{"base_url": "http://service.example.invalid"},
                         {"base_url": "https://user:pw@service.example.invalid"},
                         {"base_url": "https://service.example.invalid?secret=query"},
                         {"base_url": "https://service.example.invalid", "api_key": ""},
                         {"base_url": "http://localhost:invalid"},
                         {"api_key": "not\na-key"}, {"timeout": 0}, {"timeout": float("nan")}]:
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                self.call(**settings)
        self.assertFalse(self.server.requests)

    def test_reply_must_be_serializable_as_standard_utf8_json(self):
        for token in ("NaN", "Infinity", "-Infinity", "1e999", r'"\ud800"', r'{"\udfff":1}'):
            reply = '{"private-reply":[' + token + ']}'
            with self.subTest(token=token), patch.object(self.server, "model_reply", reply, create=True):
                with self.assertRaisesRegex(RuntimeError, "JSON") as caught:
                    self.call(api_key="private-key")
                self.assertNotIn("private-reply", str(caught.exception))
                self.assertNotIn("private-key", str(caught.exception))
        reply = r'{"reason":"\ud83d\uded2","weight":1e-2}'
        with patch.object(self.server, "model_reply", reply, create=True):
            self.assertEqual(self.call(), {"reason": "🛒", "weight": 0.01})

    def test_measurement_is_separate_and_survives_invalid_answer(self):
        fields = {"model": "provider/model-v1.2:stable", "finish_reason": "length",
                  "prompt_tokens": 8, "completion_tokens": 0, "total_tokens": 8}
        for content in [json.dumps(ANSWER), "incomplete reply"]:
            envelope = {
                "model": fields["model"], "provider_extra": "ignored",
                "choices": [{"finish_reason": "length", "message": {"content": content}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 0, "total_tokens": 8,
                          "extra_counts": {"other": 7}},
            }
            measurement = {}
            with self.subTest(content=content), patch.object(self.server, "envelope", envelope, create=True):
                if content.startswith("{"):
                    self.assertEqual(self.call(measurement=measurement), ANSWER)
                else:
                    with self.assertRaisesRegex(RuntimeError, "JSON"):
                        self.call(measurement=measurement)
                self.assertEqual(measurement, fields)

    def test_measurement_omits_untrusted_fields_and_invalid_counts(self):
        for model in ["not an id", "model?token=value", "A" * 129, "非英文", {"name": "wrapped"}]:
            envelope = {
                "model": model, "unexpected": "extra",
                "choices": [{"finish_reason": "private free text", "message": {"content": "{}"}}],
                "usage": {"prompt_tokens": True, "completion_tokens": -1, "total_tokens": "7"},
            }
            measurement = {}
            with self.subTest(model=model), patch.object(self.server, "envelope", envelope, create=True):
                self.assertEqual(self.call(measurement=measurement), {})
                self.assertEqual(measurement, {})

    def test_echo_anywhere_in_response_stops_without_recording_measurement(self):
        sentinel = "fake-sentinel-123"
        nested_escape = r"\u0066ake-sentinel-123"
        for content, outer_fields in [
            (json.dumps({"reason": "Echo " + sentinel}), {}),
            ('{"items":[{"' + nested_escape + '":1}]}', {}),
            ('{"items":[{"reason":"echo ' + nested_escape + '"}]}', {}),
            ("{}", {"unused": [{sentinel: 1}]}),
            ("{}", {"model": "provider/" + sentinel}),
            ("broken " + sentinel, {}),
        ]:
            envelope = {
                "model": "safe-model", "usage": {"total_tokens": 17},
                "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                **outer_fields,
            }
            measurement = {}
            with self.subTest(content=content), patch.object(self.server, "envelope", envelope, create=True):
                with self.assertRaises(StopCapture) as caught:
                    self.call(measurement=measurement, api_key=sentinel)
                self.assertEqual(measurement, {})
                self.assertNotIn(sentinel, str(caught.exception))
                self.assertNotIn(content, str(caught.exception))

    def test_definite_request_errors_stop_and_transient_errors_remain_retryable(self):
        for status in (400, 401, 403, 404, 422, 429, 408, 409, 500, 503):
            with self.subTest(status=status), self.assertRaisesRegex(RuntimeError, str(status)) as caught:
                self.call(f"/status/{status}")
            self.assertEqual(isinstance(caught.exception, StopCapture), status in (400, 401, 403, 404, 422, 429))
            self.assertNotIn("secret-from-body", str(caught.exception))

    def test_transport_failure_is_sanitized_and_timeout_forwarded(self):
        with patch("commercegeo.gateway.build_opener") as builder:
            builder.return_value.open.side_effect = URLError("private-diagnostic-data")
            with self.assertRaisesRegex(RuntimeError, "连接") as caught:
                self.call(timeout=3.25)
            self.assertEqual(builder.return_value.open.call_args.kwargs["timeout"], 3.25)
            self.assertNotIn("private-diagnostic-data", str(caught.exception))
