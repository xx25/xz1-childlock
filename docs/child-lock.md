# Child lock: user guide

## What it does

Small children love the mode dial and the menu buttons. With the child lock, the camera:

- **starts locked at every power-on, in iAUTO**, whatever the mode dial says;
- while locked, **only lets through** the shutter button (half and full press), zoom, the power button, the
  Movie button and the flash pop-up switch;
- while locked, **ignores** the mode dial (the camera stays in iAUTO), MENU, Playback, INFO, OK, the arrow pad,
  the rear dial, the lens control ring and HDMI-CEC remote keys;
- **unlocks or locks again** with a secret sequence: **MENU, MENU, OK, OK, MENU**.

When the camera is unlocked, it behaves exactly like stock firmware 1.5, and it follows the real mode dial
again. Switching off and on locks it again.

The secret sequence:

- The last MENU of the sequence is swallowed, so it does not open the menu. When the camera is unlocked, the
  first four presses do reach the camera, so you may see the menu open and close while locking.
- An extra MENU at the start is fine (MENU, MENU, MENU, OK, OK, MENU works); the camera looks at your last five
  presses.
- Any other button in between starts the sequence over. Turning the mode dial in between does not.

Things that keep working while locked: auto sleep and power-off, low battery handling, and detection of the
card door, HDMI and the electronic viewfinder.

## Installing

You build the file yourself from the official firmware: see the [README](../README.md#building-the-child-lock). Installing works
like an official update ([firmware-update-linux.md](firmware-update-linux.md)):

1. Copy the built `DCOLYMP` folder (with `E0719999.BIN`) to the top level of the card.
2. Charge the battery fully, insert the card with the camera off.
3. Hold **OK**, switch on, release **OK**, and wait until the update has finished. Then switch off.
4. Delete `DCOLYMP` from the card.

`build.py` checks that the result is a valid firmware container before writing anything.

## Going back to stock

The build also writes the unmodified firmware to `RESTORE/DCOLYMP/E0719999.BIN`. Install it the same way
(hold OK at power-on). The update mode should start before any child-lock code runs, so the lock should not get
in its way, but going back has not yet been tried on a camera. If the camera ever freezes, take the battery out
for a few seconds.

## Checklist after installing

1. Turn the dial to P and switch on: the camera should be in iAUTO.
2. MENU, Playback, INFO, OK, the arrows, the rear dial and the lens ring: nothing happens.
3. Shutter, zoom, Movie and power: they work.
4. Turn the mode dial: it stays in iAUTO.
5. MENU, MENU, OK, OK, MENU: the camera switches to the dial's mode, and everything works.
6. The same sequence again: back to iAUTO, buttons blocked.
7. Leave it locked and idle: it still goes to sleep and powers off.
8. Switch off and on: locked again.

## Status and limitations

- Tested in an MN10300 emulator, with the real firmware code and the built file. Installed on one XZ-1,
  where it works.
- After unlocking, the camera sees the release of the final MENU without its press; this has no visible effect.
- Depending on start-up timing, the screen may show the dial's real mode for a moment at power-on.
- Unofficial, no warranty. Modified firmware can, in the worst case, make a camera unusable.
