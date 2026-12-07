import QtQuick
import Quickshell
import Quickshell.Io

// What test_countdown.py runs in place of the shell: the real Widget.qml in a
// Loader, built and torn down the way the bar does it when the plugin is
// enabled, disabled, or shown on a second screen.
ShellRoot {
  id: root

  function mount(loader) {
    loader.setSource(Qt.resolvedUrl("plugin/Widget.qml"), { settings: ({}) })
  }

  Item {
    Loader { id: first; Component.onCompleted: root.mount(first) }
    Loader { id: second }
  }

  IpcHandler {
    target: "rig"

    function load(): string { root.mount(first); return "loaded" }
    function unload(): string { first.source = ""; return "unloaded" }
    function secondOn(): string { root.mount(second); return "on" }
    function secondOff(): string { second.source = ""; return "off" }
    function icons(): string { return String((first.item ? 1 : 0) + (second.item ? 1 : 0)) }
  }
}
