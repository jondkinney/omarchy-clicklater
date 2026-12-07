"""The countdown against the real widget: run with `python3 -m unittest discover tests`.

A click must never go out once its icon has left the bar: disabling or
removing the plugin takes away the only place a countdown can be seen and
cancelled, while the shell keeps the plugin's shared state loaded. These load
Widget.qml into a bare Quickshell (rig.qml), tear the icon down the way the bar
does, and count how many times the click helper was started.

Everything runs in a private headless sway with its own runtime directory, so
a click that does go out lands in a compositor nobody is looking at. Skipped
where sway, Quickshell, or Omarchy's shell is not installed.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
SHELL = os.path.join(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy"), "shell")
MISSING = [name for name in ("sway", "quickshell") if not shutil.which(name)]
if not os.path.isdir(os.path.join(SHELL, "Ui")):
    MISSING.append("Omarchy's shell")


def wait_for(check, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.1)
    return False


class Rig:
    """A headless sway, and a Quickshell in it holding the widget."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="clicklater-test-")
        self.processes = []
        runtime = os.path.join(self.root, "run")
        self.config = os.path.join(self.root, "config")
        stubs = os.path.join(self.root, "stubs")
        self.helper_log = os.path.join(self.root, "helper.log")
        os.mkdir(runtime, 0o700)
        os.mkdir(self.config)
        os.mkdir(stubs)
        os.symlink(os.path.join(SHELL, "Commons"), os.path.join(self.config, "Commons"))
        os.symlink(os.path.join(SHELL, "Ui"), os.path.join(self.config, "Ui"))
        os.symlink(PLUGIN, os.path.join(self.config, "plugin"))
        shutil.copy(os.path.join(HERE, "rig.qml"), os.path.join(self.config, "shell.qml"))

        # The plugin starts its helper as `python3 -I click.py`. This stand-in
        # writes each start down and then runs the real thing, so a test counts
        # clicks from outside instead of asking the plugin what it did.
        self.script(os.path.join(stubs, "python3"),
                    'echo "$*" >> "%s"\nexec "%s" "$@"\n' % (self.helper_log, sys.executable))
        self.script(os.path.join(stubs, "omarchy-notification-send"), "exit 0\n")

        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("WAYLAND_DISPLAY", "DISPLAY", "SWAYSOCK", "HYPRLAND_INSTANCE_SIGNATURE")}
        self.env.update(XDG_RUNTIME_DIR=runtime, WLR_BACKENDS="headless", WLR_LIBINPUT_NO_DEVICES="1",
                        WLR_RENDERER="pixman", QT_QPA_PLATFORM="wayland", QT_QUICK_BACKEND="software",
                        PATH=stubs + os.pathsep + os.environ.get("PATH", ""))

        display = os.path.join(self.root, "display")
        conf = os.path.join(self.root, "sway.conf")
        with open(conf, "w") as handle:
            handle.write("exec sh -c 'echo $WAYLAND_DISPLAY > %s'\n" % display)
        self.start(["sway", "-c", conf], "sway.log")
        if not wait_for(lambda: os.path.exists(display) and os.path.getsize(display) > 0):
            raise RuntimeError("sway did not start: " + self.log("sway.log"))
        with open(display) as handle:
            self.env["WAYLAND_DISPLAY"] = handle.read().strip()

        self.start(["quickshell", "-p", self.config], "shell.log")
        if not wait_for(lambda: self.call("rig", "icons") == "1"):
            raise RuntimeError("the widget did not load: " + self.log("shell.log"))

    def script(self, path, body):
        with open(path, "w") as handle:
            handle.write("#!/bin/sh\n" + body)
        os.chmod(path, 0o755)

    def start(self, command, log):
        with open(os.path.join(self.root, log), "w") as handle:
            self.processes.append(subprocess.Popen(command, env=self.env, stdout=handle,
                                                   stderr=subprocess.STDOUT, start_new_session=True))

    def log(self, name):
        with open(os.path.join(self.root, name)) as handle:
            return handle.read()

    def call(self, target, function, *arguments):
        """The answer to an IPC call, or None when nothing answers to `target`."""
        result = subprocess.run(["quickshell", "-p", self.config, "ipc", "call", target, function, *arguments],
                                env=self.env, capture_output=True, text=True, timeout=10)
        answer = result.stdout.strip()
        # Quickshell says this on stdout, and exits 0 all the same.
        if result.returncode != 0 or answer.startswith("Target not found"):
            return None
        return answer

    def status(self):
        answer = self.call("clicklater", "status")
        return json.loads(answer) if answer else None

    def clicks(self):
        """How many times the click helper has been started."""
        if not os.path.exists(self.helper_log):
            return 0
        with open(self.helper_log) as handle:
            return sum(1 for line in handle if line.rstrip().endswith("click.py"))

    def stop(self):
        for process in reversed(self.processes):
            process.terminate()
        for process in self.processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        shutil.rmtree(self.root, ignore_errors=True)


@unittest.skipIf(MISSING, "needs " + ", ".join(MISSING))
class Countdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = Rig()

    @classmethod
    def tearDownClass(cls):
        cls.rig.stop()

    def setUp(self):
        rig = self.rig
        rig.call("rig", "secondOff")
        rig.call("rig", "load")
        self.assertTrue(wait_for(lambda: rig.status() is not None), "the icon did not come back")
        rig.call("clicklater", "cancel")
        self.before = rig.clicks()

    def clicks(self):
        return self.rig.clicks() - self.before

    def test_a_countdown_clicks_once_while_its_icon_is_on_the_bar(self):
        # The other tests prove a click did not happen. This one shows that in
        # this rig a click does happen, and is counted, when it should.
        rig = self.rig
        self.assertEqual(rig.call("clicklater", "start", "1"), "counting 1")
        self.assertTrue(wait_for(lambda: rig.status()["outcome"] == "clicked", 5), rig.status())
        time.sleep(1)
        self.assertEqual(self.clicks(), 1)

    def test_taking_the_icon_away_cancels_the_countdown(self):
        rig = self.rig
        self.assertEqual(rig.call("clicklater", "start", "2"), "counting 2")
        self.assertEqual(rig.call("rig", "unload"), "unloaded")
        self.assertIsNone(rig.status(), "clicklater still answers with no icon on the bar")
        time.sleep(3.5)  # well past the moment it would have clicked
        self.assertEqual(self.clicks(), 0)

        # Back on the bar, it starts clean: the old countdown is not resumed.
        rig.call("rig", "load")
        self.assertTrue(wait_for(lambda: rig.status() is not None))
        self.assertEqual(rig.status(), {"counting": False, "remaining": 0, "total": 0, "outcome": ""})
        time.sleep(1)
        self.assertEqual(self.clicks(), 0)

    def test_nothing_starts_without_an_icon(self):
        rig = self.rig
        rig.call("rig", "unload")
        self.assertIsNone(rig.call("clicklater", "start", "1"))
        time.sleep(2.5)
        self.assertEqual(self.clicks(), 0)

    def test_one_of_two_icons_going_leaves_the_countdown_running(self):
        # A second screen's bar holds a second icon. Unplugging that screen
        # takes one away, and the countdown still has the other to show it.
        rig = self.rig
        rig.call("rig", "secondOn")
        self.assertTrue(wait_for(lambda: rig.call("rig", "icons") == "2"))
        self.assertEqual(rig.call("clicklater", "start", "2"), "counting 2")
        rig.call("rig", "unload")
        self.assertTrue(rig.status()["counting"])
        self.assertTrue(wait_for(lambda: rig.status()["outcome"] == "clicked", 6), rig.status())
        self.assertEqual(self.clicks(), 1)

        # And when the last one goes too, so does the countdown.
        self.assertEqual(rig.call("clicklater", "start", "2"), "counting 2")
        rig.call("rig", "secondOff")
        self.assertIsNone(rig.status())
        time.sleep(3.5)
        self.assertEqual(self.clicks(), 1)


if __name__ == "__main__":
    unittest.main()
