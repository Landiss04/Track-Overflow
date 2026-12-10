"""Every module that connects is served, however often sockets come and
go.
"""

from __future__ import annotations

import time
import unittest

from PySide6.QtCore import QCoreApplication
from PySide6.QtNetwork import QLocalSocket

from common.harness.supervisor import ModuleSupervisor

ROUNDS = 60
CLIENTS = 7
WAIT_S = 5.0


class ConnectionTest(unittest.TestCase):
    """Clients say nonsense; each one must be heard, and so refused."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_every_client_is_heard(self) -> None:
        """Check every client is heard."""
        supervisor = ModuleSupervisor([])
        refused: list[str] = []
        supervisor.protocolError.connect(
            lambda _who, text: refused.append(text)
        )
        supervisor.start()
        try:
            for number in range(1, ROUNDS + 1):
                clients = [QLocalSocket() for _ in range(CLIENTS)]
                for client in clients:
                    client.connectToServer(supervisor.server_name)
                    self.assertTrue(client.waitForConnected(2000))
                    client.write(b"not a message\n")
                    client.flush()
                deadline_s = time.monotonic() + WAIT_S
                while (len(refused) < number * CLIENTS
                       and time.monotonic() < deadline_s):
                    self.app.processEvents()
                self.assertEqual(len(refused), number * CLIENTS)
                for client in clients:
                    client.abort()
                self.app.processEvents()
        finally:
            supervisor.stop(0)


if __name__ == "__main__":
    unittest.main()
