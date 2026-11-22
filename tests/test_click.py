"""click.py against a pretend compositor: run with `python3 -m unittest discover tests`.

The helper speaks the Wayland wire protocol by hand, so these check the bytes
it puts on the socket, and what it reports when the compositor can't help.
"""

import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

CLICK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "click.py")
MANAGER = b"zwlr_virtual_pointer_manager_v1"
BTN_LEFT = 0x110


def message(target, opcode, payload=b""):
    return struct.pack("=II", target, (8 + len(payload)) << 16 | opcode) + payload


def string(text):
    data = text + b"\0"
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


class Compositor(threading.Thread):
    """Answers the registry and sync requests, and writes down everything it is sent."""

    def __init__(self, directory, globals_=(b"wl_seat", MANAGER), refuse_at_sync=None):
        super().__init__(daemon=True)
        self.path = os.path.join(directory, "wayland-test")
        self.globals = globals_
        self.refuse_at_sync = refuse_at_sync
        self.requests = []  # (seconds, object, opcode, payload)
        self.syncs = 0
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(self.path)
        self.listener.listen(1)
        self.start()

    def run(self):
        connection, _ = self.listener.accept()
        self.listener.close()
        with connection:
            self.serve(connection)

    def serve(self, connection):
        buffer = b""
        while True:
            chunk = connection.recv(4096)
            if not chunk:
                return
            buffer += chunk
            while len(buffer) >= 8:
                target, word = struct.unpack_from("=II", buffer)
                size, opcode = word >> 16, word & 0xFFFF
                if len(buffer) < size:
                    break
                payload, buffer = buffer[8:size], buffer[size:]
                self.requests.append((time.monotonic(), target, opcode, payload))
                if target == 1 and opcode == 1:  # wl_display.get_registry
                    (registry,) = struct.unpack("=I", payload)
                    for index, interface in enumerate(self.globals):
                        connection.sendall(message(registry, 0, struct.pack("=I", 10 + index) + string(interface) + struct.pack("=I", 2)))
                elif target == 1 and opcode == 0:  # wl_display.sync
                    self.syncs += 1
                    if self.refuse_at_sync == self.syncs:
                        connection.sendall(message(1, 0, struct.pack("=II", 5, 0) + string(b"not today")))
                        continue
                    (callback,) = struct.unpack("=I", payload)
                    connection.sendall(message(callback, 0, struct.pack("=I", 0)))


def run_click(display):
    environment = dict(os.environ, WAYLAND_DISPLAY=display)
    return subprocess.run([sys.executable, "-I", CLICK], env=environment, capture_output=True, text=True, timeout=10)


class ClickTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def test_presses_and_releases_the_left_button_with_a_frame_after_each(self):
        compositor = Compositor(self.directory.name)
        result = run_click(compositor.path)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        compositor.join(5)

        sent = [(target, opcode, payload) for _, target, opcode, payload in compositor.requests]
        registry, manager, pointer = 2, 4, 5
        # Bound by the name the registry announced, not by a guessed one.
        self.assertIn((registry, 0, struct.pack("=I", 11) + string(MANAGER) + struct.pack("=II", 1, manager)), sent)
        # No seat named, so the default one; no motion, so the pointer stays put.
        self.assertIn((manager, 0, struct.pack("=II", 0, pointer)), sent)
        on_pointer = [(opcode, payload[4:]) for target, opcode, payload in sent if target == pointer]
        self.assertEqual(on_pointer, [
            (2, struct.pack("=II", BTN_LEFT, 1)), (4, b""),  # button pressed, frame
            (2, struct.pack("=II", BTN_LEFT, 0)), (4, b""),  # button released, frame
            (8, b""),                                        # destroy
        ])

        times = [seconds for seconds, target, opcode, _ in compositor.requests if target == pointer and opcode == 2]
        self.assertGreaterEqual(times[1] - times[0], 0.03, "the button is held for a moment")

    def test_says_so_when_the_compositor_has_no_virtual_pointer(self):
        compositor = Compositor(self.directory.name, globals_=(b"wl_seat", b"wl_compositor"))
        result = run_click(compositor.path)
        self.assertEqual(result.returncode, 3)
        self.assertIn("no virtual pointer support", result.stderr)

    def test_says_so_when_there_is_no_display(self):
        result = run_click(os.path.join(self.directory.name, "nothing-here"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("no Wayland display", result.stderr)

    def test_fails_when_the_compositor_refuses_the_click(self):
        compositor = Compositor(self.directory.name, refuse_at_sync=2)
        result = run_click(compositor.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not today", result.stderr)


if __name__ == "__main__":
    unittest.main()
