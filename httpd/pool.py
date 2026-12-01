from __future__ import annotations

import logging
import queue
import socket
import threading
from collections.abc import Callable


class BoundedWorkerPool:
    def __init__(self, workers: int, handler: Callable[[socket.socket, tuple], None],
                 rejected: Callable[[socket.socket, tuple], None]):
        self.queue: queue.Queue[tuple[socket.socket, tuple] | None] = queue.Queue(maxsize=2 * workers)
        self.handler = handler
        self.rejected = rejected
        self.threads = [threading.Thread(target=self._worker, name=f"httpd-worker-{i+1}", daemon=True)
                        for i in range(workers)]
        for thread in self.threads:
            thread.start()

    def submit(self, conn: socket.socket, address: tuple) -> bool:
        try:
            self.queue.put_nowait((conn, address))
            return True
        except queue.Full:
            self.rejected(conn, address)
            return False

    def _worker(self) -> None:
        while True:
            item = self.queue.get()
            try:
                if item is None:
                    return
                conn, address = item
                try:
                    self.handler(conn, address)
                except Exception:
                    logging.exception("Unhandled worker failure")
                    conn.close()
            finally:
                self.queue.task_done()

    def shutdown(self) -> None:
        self.queue.join()
        for _ in self.threads:
            self.queue.put(None)
        for thread in self.threads:
            thread.join()
