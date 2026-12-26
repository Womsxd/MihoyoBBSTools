from threading import Event
from unittest import TestCase
from unittest.mock import patch

import index
import server


class MultiEntrypointTests(TestCase):
    def test_server_commands(self):
        handler = server.CommandHandler(server.ServerConfig(), Event(), Event())
        for command in ("multi", "mulit"):
            with self.subTest(command=command), patch("main_multi.main_multi") as run:
                handler.handle_command(command)
                run.assert_called_once_with(True)

    def test_cloud_handlers(self):
        for name in ("main_handler_multi", "main_handler_mulit"):
            with self.subTest(handler=name), patch("config.serverless", False):
                with patch("main_multi.main_multi", return_value=(0, "")) as run:
                    self.assertEqual(getattr(index, name)({}, {}), 0)
                    self.assertTrue(index.config.serverless)
                    run.assert_called_once_with(True)
