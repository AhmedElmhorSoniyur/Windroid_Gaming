<p align="center">
	<img src="icon.png" width="160" height="160" alt="Windroid Gaming icon" />
</p>

# Windroid Gaming

**Windows PC games on budget Android phones (MediaTek Helio / Mali GPU). Built on top of [Winlator](https://github.com/brunodev85/winlator) 11.0.**

> ⚠️ **This is NOT the official Winlator.**
> Windroid Gaming is an independent, free project made by Ahmed Elmhor.
> It is not made, endorsed or supported by brunodev85 (BrunoSX), the author of Winlator.
> **Please report Windroid Gaming problems here, not on the Winlator repository.**
> For the official app, visit [winlator.org](https://winlator.org) or [github.com/brunodev85/winlator](https://github.com/brunodev85/winlator).

---

## Thank you, brunodev85 ❤️

Winlator is the seed of this project. All the hard work (Wine + Box64 on Android, the X server, Vortek, the whole app)
was done by **brunodev85**. Windroid Gaming only continues on top of it.

**Any code in this repository is free for Winlator to take.** If something here is useful for the official app,
brunodev85 (or anyone) can copy it without asking.

If you enjoy this app, please support the original project: [buymeacoffee.com/brunosx](https://buymeacoffee.com/brunosx)

## What is Windroid Gaming?

- **Made for budget phones:** MediaTek Helio processors with Mali GPUs (tested on the Infinix Hot 50i: Helio G81 / Mali-G52, 8 GB RAM).
  Most Winlator builds and guides target Snapdragon / Adreno phones. Windroid Gaming looks for settings that work on Mali.
- **Made for PC games from the console era:** the Windows versions of games like *Pro Evolution Soccer* and *GTA*.
- **It runs Windows PC games. It is not a PlayStation emulator.**

## What Windroid Gaming adds to Winlator 11.0

- Own name, icon and package (`com.windroid`): installs **next to** the official Winlator, without touching it
- Windroid logo, wallpaper and a black dark theme
- Blue taskbar with a green **Start**, clock and open programs
- **A real Windows desktop** (`windesk.exe`, source inside `rebrand.py`):
  icons in columns like Windows, drag an icon to move it, double tap to open,
  right click → Open / Rename / Delete / **Properties** (size, 32/64-bit, DirectX version) and **Refresh**
- **Recycle Bin:** deleted things wait there and can be restored
- Closing the file manager no longer closes the computer
- File manager right-click → **Send To → Desktop**, **Recycle Bin**, **Properties**
- **3 quick taps = right click** (touch screens have no right button)
- Computer settings in 4 tabs: General + Wine, Components, Variables & Drives, Advanced
- **Gaming:** each game has its own settings, separate from the computer
- **Save settings / ⭐ Default settings:** tested settings travel with the app (`game_settings.json`)
- **⚡ Turbo (per game):** the game runs on the fastest cores (you choose how much of the processor, 80% by default),
  background apps are closed before the game, Box64 Performance, more graphics memory,
  32-bit games may use up to 4 GB, Android game mode, screen stays on
- **DXVK-Sarek** (DXVK for older GPUs) built in
- **BC6H / BC7 textures on Mali:** Vortek decodes them too (Winlator 11.0 stops at BC5), so DirectX 11 games like *PES 2021* can load their textures
- "Games" and "Computers" instead of "Shortcuts" and "Containers"
- **"PC" on-screen gamepad** (PSP / PPSSPP style: △ □ ○ ✕, L1 L2 R1 R2, D-pad, stick, Select, Start)
- **Debug Logs:** turn it on in Settings and a 🐞 menu appears with one log per game run:
  a summary, hints for known problems, the DirectX files really used, and app crashes ("app stopped").
  With Debug Logs on, **Gaming → 📤 Export settings** makes `game_settings.json` for this repository

## Project status

🚧 **Early development.** Not every game runs yet.
Right now we are working on DirectX 8 / 9 games on Mali (for example *PES 2013* and *GTA Vice City*).

## Installing

1. Open the **Actions** tab → the latest green run → **Artifacts** → download the APK zip.
2. Unzip it and install the APK.
3. Windroid Gaming does not share computers (containers) or games with the official Winlator; set them up again inside Windroid Gaming.

## Recommended settings for Mali GPUs

| Setting | Value |
| --- | --- |
| Graphics Driver | Vortek (Turnip is for Adreno only) |
| DX Wrapper | DXVK |
| Screen Size | 640x480 or 800x600 |
| Box64 Preset | Stability |

Install games with their `setup.exe` first and run them from `C:\Program Files`, not from the download folder.

## Tested games

| Game | Phone | Result |
| --- | --- | --- |
| *Coming soon* | | |

## How the APK is built

This repository holds only the Windroid files:

| File | What it does |
| --- | --- |
| `.github/workflows/build.yml` | Builds the APK on GitHub's servers |
| `rebrand.py` | Adds every Windroid change on top of Winlator |
| `icon.png` | The Windroid Gaming icon |
| `windroid.keystore` | Signing key, so every new APK installs over the last one |

On every build, GitHub downloads the original **Winlator 11.0** source from
[brunodev85/winlator-app](https://github.com/brunodev85/winlator-app), runs `rebrand.py` on it, then builds the APK.
So the Windroid changes are always easy to read, all in one file.

## License

Windroid Gaming is a modified version of Winlator and is released under the same license, the
**GNU Lesser General Public License v2.1** (see [LICENSE](LICENSE)).

## Credits

- **Winlator** by [brunodev85 (BrunoSX)](https://github.com/brunodev85)
- GLIBC Patches by [Termux Pacman](https://github.com/termux-pacman/glibc-packages)
- Wine ([winehq.org](https://www.winehq.org/))
- Box86/Box64 by [ptitseb](https://github.com/ptitSeb)
- Mesa (Turnip/Zink/VirGL) ([mesa3d.org](https://www.mesa3d.org))
- DXVK ([github.com/doitsujin/dxvk](https://github.com/doitsujin/dxvk))
- VKD3D ([gitlab.winehq.org/wine/vkd3d](https://gitlab.winehq.org/wine/vkd3d))
- CNC DDraw ([github.com/FunkyFr3sh/cnc-ddraw](https://github.com/FunkyFr3sh/cnc-ddraw))

Windroid Gaming is not affiliated with Microsoft, Google, Sony, Konami or any game publisher.
All trademarks belong to their owners. No games are shared here.

---

<p align="center">Windroid Gaming — Made in Egypt 🇪🇬 by Ahmed Elmhor</p>
