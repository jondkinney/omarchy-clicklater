#!/usr/bin/env python3
"""Press and release the left mouse button where the pointer is.

Speaks just enough of the Wayland wire protocol to use the compositor's
wlr-virtual-pointer protocol, so the click takes the same path as one from a
real mouse: the compositor picks the surface under the pointer and ends the
event with a frame. Hyprland's own send_key_state dispatcher skips that
frame, and toolkits then sit on the release until the mouse next moves, which
is no use to someone who has walked away.

Standard library only. Exits 0 once the compositor has taken the click;
otherwise says why on stderr and exits 1 (failed), 2 (no Wayland display), or
3 (no virtual pointer support).
"""

import os
import socket
import struct
import sys
import time

MANAGER = "zwlr_virtual_pointer_manager_v1"
BTN_LEFT = 0x110  # linux/input-event-codes.h
RELEASED, PRESSED = 0, 1

# A real click holds the button for a moment; some toolkits ignore one with
# no length at all.
HOLD_SECONDS = 0.04

# The object ids this client hands out. 1 is always wl_display.
DISPLAY, REGISTRY, GLOBALS_LISTED, POINTERS, POINTER, CLICK_TAKEN = range(1, 7)

# Request opcodes, in the order the protocol XML declares them.
DISPLAY_SYNC, DISPLAY_GET_REGISTRY = 0, 1
REGISTRY_BIND = 0
POINTERS_CREATE = 0
POINTER_BUTTON, POINTER_FRAME, POINTER_DESTROY = 2, 4, 8

# Event opcodes.
DISPLAY_ERROR = 0
REGISTRY_GLOBAL = 0
CALLBACK_DONE = 0


class Failed(Exception):
    def __init__(self, message, status=1):
        super().__init__(message)
        self.status = status


def uints(*values):
    return struct.pack("=%dI" % len(values), *values)


def string(text):
    data = text.encode() + b"\0"
    return uints(len(data)) + data + b"\0" * (-len(data) % 4)


def read_string(payload, offset):
    (length,) = struct.unpack_from("=I", payload, offset)
    start = offset + 4
    return payload[start:start + length - 1].decode(errors="replace")


class Compositor:
    def __init__(self):
        name = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        path = name if os.path.isabs(name) else os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), name)
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.settimeout(2)
        try:
            self.socket.connect(path)
        except OSError as error:
            raise Failed("no Wayland display at %s: %s" % (path, error), 2)
        self.buffer = b""

    def send(self, target, opcode, payload=b""):
        size = 8 + len(payload)
        self.socket.sendall(uints(target, size << 16 | opcode) + payload)

    def fill(self, size):
        while len(self.buffer) < size:
            chunk = self.socket.recv(4096)
            if not chunk:
                raise Failed("the compositor closed the connection")
            self.buffer += chunk

    def event(self):
        self.fill(8)
        sender, word = struct.unpack_from("=II", self.buffer)
        size, opcode = word >> 16, word & 0xFFFF
        if size < 8:
            raise Failed("the compositor sent a malformed message")
        self.fill(size)
        payload, self.buffer = self.buffer[8:size], self.buffer[size:]
        if sender == DISPLAY and opcode == DISPLAY_ERROR:
            raise Failed("the compositor refused: " + read_string(payload, 8))
        return sender, opcode, payload

    def events_until(self, callback):
        """Ask for a sync and yield everything the compositor says before it."""
        self.send(DISPLAY, DISPLAY_SYNC, uints(callback))
        while True:
            sender, opcode, payload = self.event()
            if sender == callback and opcode == CALLBACK_DONE:
                return
            yield sender, opcode, payload

    def button(self, state):
        milliseconds = int(time.monotonic() * 1000) & 0xFFFFFFFF
        self.send(POINTER, POINTER_BUTTON, uints(milliseconds, BTN_LEFT, state))
        self.send(POINTER, POINTER_FRAME)


def click():
    compositor = Compositor()

    compositor.send(DISPLAY, DISPLAY_GET_REGISTRY, uints(REGISTRY))
    manager = None
    for sender, opcode, payload in compositor.events_until(GLOBALS_LISTED):
        if sender == REGISTRY and opcode == REGISTRY_GLOBAL and read_string(payload, 4) == MANAGER:
            (manager,) = struct.unpack_from("=I", payload)
    if manager is None:
        raise Failed("this compositor has no virtual pointer support (%s)" % MANAGER, 3)

    compositor.send(REGISTRY, REGISTRY_BIND, uints(manager) + string(MANAGER) + uints(1, POINTERS))
    # No seat is named, so the pointer joins the default one, and no motion is
    # sent, so the button lands wherever the real pointer already is.
    compositor.send(POINTERS, POINTERS_CREATE, uints(0, POINTER))

    compositor.button(PRESSED)
    time.sleep(HOLD_SECONDS)
    compositor.button(RELEASED)

    # The sync comes back only after the compositor has read everything above,
    # so success here means the click was taken, not merely written.
    for _ in compositor.events_until(CLICK_TAKEN):
        pass
    compositor.send(POINTER, POINTER_DESTROY)


def main():
    try:
        click()
    except Failed as failure:
        print("click: %s" % failure, file=sys.stderr)
        return failure.status
    except (OSError, struct.error) as error:
        print("click: %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
