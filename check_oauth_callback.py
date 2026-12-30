"""Offline connector 4.8.0 checks. No browser, OAuth requests or Snowflake session."""

import socket
import unittest
from unittest.mock import MagicMock, patch

import snowflake.connector as connector
from snowflake.connector.auth._http_server import AuthHttpServer
from snowflake.connector.auth.oauth_code import AuthByOauthCode
from snowflake.connector.connection import DEFAULT_CONFIGURATION
from snowflake.connector.errorcode import ER_OAUTH_SERVER_TIMEOUT

from verify_loader_oauth import CALLBACK_TIMEOUT_SECONDS, LOOPBACK, rehearse


class CallbackTests(unittest.TestCase):
    def listener(self):
        self.assertEqual(LOOPBACK, "http://127.0.0.1")
        return AuthHttpServer(uri=LOOPBACK, redirect_uri=LOOPBACK)

    def test_pinned_connector(self):
        self.assertEqual(connector.__version__, "4.8.0")
        self.assertEqual(DEFAULT_CONFIGURATION["external_browser_timeout"][0], 120)
        self.assertEqual(CALLBACK_TIMEOUT_SECONDS, 300)
        self.assertEqual(ER_OAUTH_SERVER_TIMEOUT, 251016)
        with patch("webbrowser.open", side_effect=AssertionError("Browser prohibited")), \
                patch.object(connector, "connect", side_effect=AssertionError("Login prohibited")):
            rehearse()

    def test_loopback_delivery(self):
        with self.listener() as server:
            self.assertGreater(server.port, 0)
            self.assertEqual(server.redirect_uri, f"{LOOPBACK}:{server.port}")
            with socket.create_connection(("127.0.0.1", server.port), timeout=2) as client:
                client.sendall(b"GET /offline HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                data, peer = server.receive_block(timeout=2)
                with peer:
                    self.assertEqual(data[0], "GET /offline HTTP/1.1")
        self.assertIsNone(server._socket)

    def expect_callback_error(self, server):
        auth = MagicMock()
        auth._external_browser_timeout = CALLBACK_TIMEOUT_SECONDS
        auth._handle_failure.side_effect = RuntimeError("offline sentinel")
        with self.assertRaisesRegex(RuntimeError, "offline sentinel"):
            AuthByOauthCode._receive_authorization_callback(auth, server, MagicMock())
        self.assertEqual(auth._handle_failure.call_args.kwargs["ret"]["code"], 251016)

    def test_no_arrival_and_cleanup(self):
        with self.listener() as server:
            with patch("snowflake.connector.auth._http_server.select.select",
                       return_value=([], [], [])) as wait:
                self.expect_callback_error(server)
                self.assertEqual(wait.call_count, 15)
                self.assertEqual(sum(c.args[3] for c in wait.call_args_list), 300)
        self.assertIsNone(server._socket)

    def test_empty_first_connection(self):
        with self.listener() as server:
            with socket.create_connection(("127.0.0.1", server.port), timeout=2) as client:
                client.shutdown(socket.SHUT_WR)
                self.expect_callback_error(server)

    def test_simulated_late_browser(self):
        # Eight simulated empty 20s polling intervals, then local data arrives.
        with self.listener() as server:
            with socket.create_connection(("127.0.0.1", server.port), timeout=2) as client:
                client.sendall(b"GET /offline HTTP/1.1\r\n\r\n")
                events = [([], [], [])] * 8 + [([server._socket], [], [])]
                with patch("snowflake.connector.auth._http_server.select.select",
                           side_effect=events) as wait:
                    data, peer = server.receive_block(timeout=CALLBACK_TIMEOUT_SECONDS)
                    with peer:
                        self.assertEqual(sum(c.args[3] for c in wait.call_args_list[:-1]), 160)
                        self.assertEqual(data[0], "GET /offline HTTP/1.1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
