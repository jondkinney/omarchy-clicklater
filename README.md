# Click Later

![Click Later: park the pointer, walk away](preview.png)

An Omarchy bar widget that clicks where the pointer is after a delay. Pick 5 to 120 seconds, leave the pointer on a button, and walk away. The bar counts down, then sends one left click.

It was made for a print dialog: start the countdown, rest the pointer on **Print**, and go load the special paper in a printer on another floor. The job starts once you are standing at the tray, with no second trip back to the desk.

## Use

| Do this | And this happens |
|---|---|
| Left-click the icon | The delay picker opens. Click a delay and the countdown starts. The picker closes so it is not in the way. |
| Right-click the icon | The usual delay starts (30 seconds unless you change it). Right-click again to cancel. |
| Wait | The icon lights up and shows the seconds left. At zero, one left click goes to whatever is under the pointer. The pointer itself never moves. |
| Left-click the icon while it counts | The panel shows the time left and a **Cancel** button. It closes itself just before the click. |

Keys in the picker:

| Key | Action |
|---|---|
| `1` to `9` | Start with that delay (5, 10, 15, 20, 30, 45, 60, 90, 120 seconds) |
| `←` `→` or `h` `l` | Pick a delay |
| `Enter` or `Space` | Start the picked delay, or cancel a running countdown |
| `x` or `Delete` | Cancel a running countdown |
| `Esc` | Close the picker |

If the click cannot be sent, a notification says so and the icon stays lit until you open the panel and read why.

## From a terminal or a key binding

```bash
omarchy-shell clicklater start 30     # any delay from 1 to 600 seconds
omarchy-shell clicklater cancel
omarchy-shell clicklater status       # JSON: counting, remaining, total, outcome
omarchy-shell io.github.jondkinney.clicklater toggle   # open or close the picker
```

These answer only while the icon is on a bar. With the plugin disabled there is no `clicklater` target, so nothing can start a countdown that could not be seen.

To start a countdown from the keyboard, add a binding to `~/.config/hypr/bindings.lua` on any combination you have free:

```lua
o.bind("SUPER + ALT + C", "Click in 30 seconds", "omarchy-shell clicklater start 30")
```

## Settings

The delay a right-click starts is the widget's one setting:

```bash
omarchy bar set io.github.jondkinney.clicklater quickDelay 20
```

## Install

```bash
omarchy plugin add https://github.com/jondkinney/omarchy-clicklater
omarchy plugin enable io.github.jondkinney.clicklater
```

The icon lands in the right section of the bar. Drag it wherever you like.

## Remove

```bash
omarchy plugin remove io.github.jondkinney.clicklater
```

A countdown that is running is cancelled as the icon goes. Nothing else is left behind: the plugin keeps no state file and changes no configuration.

## What it does on your machine

- **The click.** When a countdown reaches zero, the plugin runs its own `click.py`, which connects to the Wayland socket and uses the compositor's `wlr-virtual-pointer` protocol to press and release the left mouse button. The compositor treats it as a click from a real mouse, at wherever the pointer already is. It runs once per countdown and never at any other time.
- **Dependencies.** None beyond Omarchy. `click.py` uses only Python's standard library, and Python is part of Omarchy's base install. Hyprland provides the virtual pointer protocol.
- **Notifications.** A failed click sends one notification through `omarchy-notification-send`.
- **Nothing else.** No network access, no files written, no changes to `shell.json` or to Hyprland's configuration.

## Good to know

- The click goes to whatever is under the pointer at zero. If another window opens there in the meantime, that window gets it.
- The countdown lives in the shell. Restarting the shell cancels it.
- A countdown lasts only while its icon is on a bar. Disabling or removing the plugin, or taking the icon off the bar, cancels it at once, and it does not come back if the icon does.
- A locked screen takes the click instead of your window, so keep delays shorter than your lock timeout.
- With more than one bar on screen, every Click Later icon shows the same countdown.
- The panel follows the language picked under Setup > Language. All 50 of Omarchy's languages are included.

## Development

```bash
python3 -m unittest discover tests
omarchy plugin validate .
```

The tests cover two things. `test_click.py` runs `click.py` against a pretend compositor and checks the bytes it sends. `test_countdown.py` loads the real widget into a bare Quickshell inside a private headless `sway`, takes the icon away mid-countdown the way disabling the plugin does, and counts the clicks that go out (none). It needs `sway` installed and is skipped without it.

`Widget.qml` is the icon and its panel, `ClickLaterState.qml` is the single countdown every icon shares, and `click.py` sends the click. Strings live in `i18n/`, one file per language. `preview.png` is rendered from `design/preview.html`, whose two panel pictures are real captures of the plugin:

```bash
chromium --headless=new --hide-scrollbars --window-size=1920,1080 \
  --screenshot=preview.png file://$PWD/design/preview.html
```

## License

MIT. See [LICENSE](LICENSE).
