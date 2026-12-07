import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The Click Later icon: left-click for the delay picker, right-click to start
// the usual delay (or to cancel one that is running). While a countdown runs
// the icon lights up and shows the seconds left, so the panel can stay closed
// and out of the way of whatever is about to be clicked.
//
// The bar builds one of these per screen. The countdown itself lives in the
// ClickLaterState singleton, so every copy shows the same one.
Panel {
  id: root
  moduleName: "io.github.jondkinney.clicklater"
  ipcTarget: "io.github.jondkinney.clicklater"

  readonly property var strings: ClickLaterState.strings
  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color dim: Qt.darker(foreground, 1.4)
  readonly property color urgent: bar ? bar.urgent : Commons.Color.urgent
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property string glyph: "󰳽"

  readonly property var presets: ClickLaterState.presets
  readonly property bool counting: ClickLaterState.counting
  readonly property bool failed: ClickLaterState.outcome === "failed"

  // What a right-click starts. Set under the widget's settings.
  readonly property int quickDelay: {
    var value = Math.round(Number(setting("quickDelay", 30)))
    return isFinite(value) && value >= 1 ? Math.min(value, ClickLaterState.maxDelay) : 30
  }

  // The keyboard cursor over the delay chips. It stays hidden until an arrow
  // key or the mouse moves it, but Enter starts the chip it rests on either
  // way, which is the usual delay when the panel has just opened.
  property int cursorIndex: 0
  property bool cursorActive: false

  function number(value) {
    return Commons.I18n.formatNumber(value, 0)
  }

  function countdownText(seconds) {
    return strings.tn("panel.countdown", seconds).arg(number(seconds))
  }

  readonly property string outcomeText: {
    if (failed) return strings.t("panel.failed")
    if (ClickLaterState.outcome === "clicked" && ClickLaterState.clickedAt)
      return strings.t("panel.clicked").arg(
        ClickLaterState.clickedAt.toLocaleTimeString(Qt.locale(Commons.I18n.formatLocale), Locale.ShortFormat))
    return ""
  }

  function nearestPresetIndex(seconds) {
    var best = 0
    for (var i = 1; i < presets.length; i++)
      if (Math.abs(presets[i] - seconds) < Math.abs(presets[best] - seconds)) best = i
    return best
  }

  // The panel covers the screen, and the whole point is to leave the pointer
  // on something else, so starting always closes it.
  function startDelay(seconds) {
    close()
    ClickLaterState.start(seconds)
  }

  function startPreset(index) {
    if (index >= 0 && index < presets.length) startDelay(presets[index])
  }

  onOpenedChanged: {
    if (opened) {
      cursorIndex = nearestPresetIndex(quickDelay)
      cursorActive = false
    } else {
      ClickLaterState.acknowledge()
    }
  }

  Connections {
    target: ClickLaterState
    function onAboutToClick() { root.close() }
  }

  // A countdown lasts only while an icon is on a bar, so each one says when
  // it arrives and when it goes. Disabling or removing the plugin tears the
  // icon down, and that cancels a countdown that is still running.
  Component.onCompleted: ClickLaterState.attach(root)
  Component.onDestruction: ClickLaterState.detach(root)

  visible: true
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.glyph
    labelText: root.counting && !vertical ? root.number(ClickLaterState.remaining) : ""
    slotSize: Style.bar.iconSlot * (labelText !== "" ? 2 : 1)
    active: root.counting || root.failed
    tooltipText: root.counting ? root.countdownText(ClickLaterState.remaining)
      : (root.outcomeText !== "" ? root.outcomeText : "Click Later")
    onPressed: function(b) {
      if (b !== Qt.RightButton) root.toggle()
      else if (root.counting) ClickLaterState.cancel()
      else root.startDelay(root.quickDelay)
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(400))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight)

    content: PanelKeyCatcher {
      anchors.fill: parent
      implicitHeight: column.implicitHeight

      onMoveRequested: function(dx, dy) {
        if (root.counting) return
        if (!root.cursorActive) { root.cursorActive = true; return }
        var step = dx !== 0 ? dx : dy
        root.cursorIndex = Math.max(0, Math.min(root.presets.length - 1, root.cursorIndex + step))
      }
      onActivateRequested: {
        if (root.counting) ClickLaterState.cancel()
        else root.startPreset(root.cursorIndex)
      }
      onDeleteRequested: ClickLaterState.cancel()
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(text, modifiers) {
        var index = "123456789".indexOf(text)
        if (index >= 0 && !root.counting) root.startPreset(index)
      }

      Column {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        spacing: Style.space(14)

        PanelHero {
          width: parent.width
          title: "Click Later"
          meta: root.counting ? root.countdownText(ClickLaterState.remaining) : ""
          foreground: root.foreground
          fontFamily: root.fontFamily
          iconComponent: Component {
            Text {
              textFormat: Text.PlainText
              text: root.glyph
              color: root.counting ? root.urgent : root.foreground
              font.family: root.fontFamily
              font.pixelSize: Style.font.display
            }
          }
        }

        // What this does while idle; what to do about it while counting.
        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.WordWrap
          text: root.strings.t(root.counting ? "panel.hint" : "panel.tagline")
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.bodySmall
        }

        Column {
          visible: !root.counting
          width: parent.width
          spacing: Style.space(8)

          PanelSectionHeader {
            width: parent.width
            text: root.strings.t("panel.delayHeader").toUpperCase()
            foreground: root.foreground
            fontFamily: root.fontFamily
            elide: Text.ElideRight
          }

          Row {
            id: chips
            width: parent.width
            spacing: Style.space(4)

            readonly property real cellWidth: (width - spacing * (root.presets.length - 1)) / root.presets.length

            Repeater {
              model: root.presets

              Button {
                required property int modelData
                required property int index
                width: chips.cellWidth
                text: root.number(modelData)
                foreground: root.foreground
                fontFamily: root.fontFamily
                horizontalPadding: Style.space(2)
                verticalPadding: Style.spacing.controlPaddingY + Style.space(2)
                bordered: true
                selected: modelData === root.quickDelay
                hasCursor: root.cursorActive && root.cursorIndex === index
                onClicked: root.startPreset(index)
                onHovered: function(isHovered) {
                  if (isHovered) {
                    root.cursorActive = true
                    root.cursorIndex = index
                  }
                }
              }
            }
          }
        }


        Rectangle {
          visible: root.counting
          width: parent.width
          height: Style.space(4)
          radius: Math.min(height / 2, Style.cornerRadius)
          color: Qt.rgba(root.foreground.r, root.foreground.g, root.foreground.b, 0.15)

          Rectangle {
            anchors.left: parent.left
            width: parent.width * ClickLaterState.progress
            height: parent.height
            radius: parent.radius
            color: Commons.Color.accent
          }
        }

        Button {
          visible: root.counting
          width: parent.width
          text: root.strings.t("panel.cancel")
          foreground: root.foreground
          fontFamily: root.fontFamily
          bordered: true
          hasCursor: true
          onClicked: ClickLaterState.cancel()
        }

        Text {
          textFormat: Text.PlainText
          visible: !root.counting && root.outcomeText !== ""
          width: parent.width
          wrapMode: Text.WordWrap
          text: root.outcomeText
          color: root.failed ? root.urgent : root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.bodySmall
        }
      }
    }
  }
}
