# KTM Typing Helper

Chrome extension for supported typing tests, paired with a local Python bridge that emits keyboard events through `pynput` on macOS.

## Start the bridge

In Terminal, run:

```sh
~/Projects/vision-type-sim/venv/bin/python ~/Projects/ktm-helper-ext/bridge_server.py
```

Keep the terminal open while typing. Install `pynput` in that virtual environment if needed:

```sh
~/Projects/vision-type-sim/venv/bin/python -m pip install pynput
```

## Load or reload the extension

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and select `~/Projects/ktm-helper-ext`.
3. After changing the extension files, click its **Reload** button on the extensions page.

## Run it

Open a supported test on `ieeektm.org` or `monkeytype.com`. Set the target WPM, then click **Start** or press **F8**. Click **Stop** or press **Escape** to abort. The extension sends one active word at a time and waits for the bridge before continuing.
