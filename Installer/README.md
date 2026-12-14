# BaofengPromiscUwU — DM-32UV Web Installer

A browser-based firmware flasher for the Baofeng DM-32UV. No software to install — works entirely from Chrome or Edge using the Web Serial API.

🔗 **Live flasher:** https://mavproxyuser.github.io/BaofengPromiscUwU/Installer/

---

## Screenshots

### Desktop

| Connect | Flashing | Complete |
|:---:|:---:|:---:|
| ![Connect screen](screenshots/desktop-p1-connect.jpg) | ![Flashing](screenshots/desktop-p2-flashing.jpg) | ![Done](screenshots/desktop-p3-done.jpg) |

### Mobile

| Connect | Flashing | Complete |
|:---:|:---:|:---:|
| ![Connect screen mobile](screenshots/mobile-p1-connect.jpg) | ![Flashing mobile](screenshots/mobile-p2-flashing.jpg) | ![Done mobile](screenshots/mobile-p3-done.jpg) |

---

## What you need

| Item | Notes |
|---|---|
| Baofeng DM-32UV | The radio being flashed |
| USB programming cable | The Baofeng two-pin cable that comes with the radio, **or** a [Digirig](https://digirig.net/) |
| Chrome or Edge | Web Serial API required — Firefox and Safari are not supported |

> **Tested with:** standard Baofeng programming cable and a [Digirig](https://digirig.net/) mobile interface.

---

## How to flash

### 1. Put the radio into bootloader mode

There are two ways:

**Option A — PTT+SK1 at power-on (most reliable):**
1. Turn the radio **off**.
2. Plug in the programming cable.
3. Hold **PTT** + **SK1** (the top side button), then press the power button.
4. Release all buttons when the green LED lights briefly. The display stays blank — that's normal.

**Option B — Boot ROM mode (hands-free):**
1. Leave the radio off, leave the cable plugged in.
2. Click **Connect & Flash** in the browser first.
3. Power the radio on normally. The bootloader catches the connection during the brief boot ROM window.

### 2. Close any conflicting software

CHIRP, Baofeng CPS, and any other app that holds the serial port must be closed before connecting.

### 3. Connect and flash

1. Open the flasher in **Chrome or Edge**: https://mavproxyuser.github.io/BaofengPromiscUwU/Installer/
2. Click **Connect & Flash**.
3. Select your programming cable from the serial port picker.
4. The flasher downloads the firmware automatically and begins writing. The log panel shows progress block-by-block.
5. When complete the screen shows **DEMON TIME!** with a verified block count. The radio restarts automatically into RadioFoundry firmware.

### 4. If something goes wrong

- **Port not listed** — the cable driver may not be installed, or the radio isn't in bootloader mode. Try Option A again; the PTT+SK1 timing is picky.
- **Failed to fetch firmware** — the page will fall back to a local file picker. Choose a `.bin` file manually.
- **Stuck mid-flash** — click Cancel, unplug the cable, power-cycle the radio, and try again from bootloader mode.

---

## Digirig compatibility

The flasher has been tested with a [Digirig](https://digirig.net/) mobile interface. Connect the Digirig to the radio's two-pin headset port with the appropriate cable. No additional configuration is needed — the flasher speaks the Baofeng bootloader protocol directly over the serial port.

---

## Firmware

The bundled firmware is **BaofengPromiscUwU** — a RadioFoundry build for the DM-32UV that enables promiscuous receive (monitor mode) across DMR, allowing the radio to hear all traffic on a channel regardless of color code or talk group.

Release notes and additional assets (codeplug, codec, ELF) are on the [GitHub releases page](https://github.com/MAVProxyUser/BaofengPromiscUwU/releases).
