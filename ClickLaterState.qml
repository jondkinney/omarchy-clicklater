pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons as Commons

// The one countdown, shared by every Click Later icon. The bar builds the
// widget once per screen, so everything that must exist exactly once lives
// here instead: the timer, the click itself, the strings, and the
// `clicklater` IPC target.
//
// The shell keeps a singleton for as long as it runs, long after the plugin
// that loaded it is disabled or removed. So this one does nothing on its own:
// it counts down, clicks, and answers `clicklater` only while an icon is on a
// bar (see `icons`).
Singleton {
  id: state

  // The delays the panel offers. Keys 1 to 9 map onto them in order.
  readonly property var presets: [5, 10, 15, 20, 30, 45, 60, 90, 120]
  readonly property int maxDelay: 600

  // Date.now() at which to click, or 0 when nothing is counting down. The
  // deadline is the truth and the timer only reads it, so a busy shell that
  // delays a tick shows a late number but still clicks on time.
  property real deadline: 0
  readonly property bool counting: deadline > 0
  property int total: 0          // seconds this countdown started with
  property int remaining: 0      // whole seconds left, rounded up
  property real progress: 0      // 0 at the start, 1 at the click

  // How the last countdown ended: "", "clicked", or "failed".
  property string outcome: ""
  property var clickedAt: null   // Date of the last click that went out

  property alias strings: catalog

  // The Click Later icons on the bars right now. Each tells us when it is
  // built and when it is torn down (Widget.qml). An icon is how a countdown is
  // seen and cancelled, so a countdown lasts only as long as there is one:
  // when the last goes (the plugin was disabled or removed, or the widget was
  // taken off the bar) the countdown is cancelled then and there, and none
  // can start until an icon is back.
  property var icons: []
  readonly property bool shown: icons.length > 0

  function attach(icon) {
    if (icons.indexOf(icon) === -1) icons = icons.concat([icon])
  }

  function detach(icon) {
    icons = icons.filter(function(other) { return other !== icon })
    if (shown) return
    if (cancel()) console.warn("clicklater: the countdown was cancelled, its icon is no longer on a bar")
    total = 0
    outcome = ""
    clickedAt = null
  }

  // Sent shortly before the click so every icon closes its panel. An open
  // panel covers the whole screen and would take the click itself.
  signal aboutToClick()
  property bool announced: false
  readonly property int announceLeadMs: 600

  function start(seconds) {
    if (!shown) return false
    var whole = Math.round(Number(seconds))
    if (!isFinite(whole) || whole < 1) return false
    total = Math.min(whole, maxDelay)
    deadline = Date.now() + total * 1000
    announced = false
    outcome = ""
    tick()
    return true
  }

  function cancel() {
    var was = counting
    deadline = 0
    remaining = 0
    progress = 0
    return was
  }

  // A failure stays on the icon until someone has opened the panel and read it.
  function acknowledge() {
    if (outcome === "failed") outcome = ""
  }

  function tick() {
    if (deadline <= 0) return
    var left = deadline - Date.now()
    if (left <= 0) {
      cancel()
      click()
      return
    }
    remaining = Math.ceil(left / 1000)
    progress = Math.max(0, Math.min(1, 1 - left / (total * 1000)))
    if (!announced && left <= announceLeadMs) {
      announced = true
      aboutToClick()
    }
  }

  // The click goes out through click.py, which speaks Wayland's virtual
  // pointer protocol: nothing to install, the pointer never moves, and the
  // compositor treats it as a press from a real mouse.
  readonly property string clickScript: Qt.resolvedUrl("click.py").toString().replace(/^file:\/\//, "")

  // True from the moment the helper starts until its result is recorded, so
  // the helper's exit and the watchdog cannot both report the same click.
  property bool clickPending: false

  // The last check before a click goes out: never without an icon on a bar.
  function click() {
    if (!shown || clickPending) return
    clickPending = true
    watchdog.restart()
    clicker.running = true
  }

  function clicked() {
    watchdog.stop()
    clickedAt = new Date()
    outcome = "clicked"
  }

  // Nobody is at the desk when this happens, so say it where it will be seen
  // on the way back: a notification, and the icon stays lit until the panel
  // is opened.
  function failed(reason) {
    watchdog.stop()
    console.warn("clicklater: the click was not sent: " + reason)
    outcome = "failed"
    Quickshell.execDetached(["omarchy-notification-send", "--app-name", "Click Later", "-u", "normal",
      "Click Later", strings.t("panel.failed")])
  }

  Commons.Translations {
    id: catalog
    directory: Qt.resolvedUrl("i18n")
  }

  Timer {
    interval: 100
    repeat: true
    running: state.counting && state.shown
    onTriggered: state.tick()
  }

  Process {
    id: clicker
    command: ["python3", "-I", state.clickScript]
    stderr: StdioCollector { id: clickerErrors; waitForEnd: true }
    onExited: function(exitCode) {
      if (!state.clickPending) return
      state.clickPending = false
      if (exitCode === 0) state.clicked()
      else state.failed("click.py exited " + exitCode + " " + String(clickerErrors.text || "").trim())
    }
  }

  // The helper answers in well under a second. If it has not by now it never
  // started or is stuck, and a click that silently did not happen is the one
  // result this plugin must not leave unreported.
  Timer {
    id: watchdog
    interval: 3000
    onTriggered: {
      if (!state.clickPending) return
      state.clickPending = false
      clicker.running = false
      state.failed("click.py did not finish")
    }
  }

  // Start and stop from a terminal or a key binding:
  //   omarchy-shell clicklater start 30
  // Off while no icon is on a bar, so a disabled plugin has no `clicklater`
  // target at all, the same as one the shell never loaded.
  IpcHandler {
    target: "clicklater"
    enabled: state.shown

    function start(seconds: int): string {
      return state.start(seconds) ? "counting " + state.total : "invalid delay"
    }
    function cancel(): string {
      return state.cancel() ? "cancelled" : "idle"
    }
    function status(): string {
      return JSON.stringify({
        counting: state.counting, remaining: state.remaining, total: state.total, outcome: state.outcome
      })
    }
  }
}
