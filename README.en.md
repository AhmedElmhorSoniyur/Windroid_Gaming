<p align="center">
	<img src="icon.png" width="160" height="160" alt="Windroid PX icon" />
</p>

<div align="center">

# Windroid PX

**Run Windows PC games on your Android phone — in Arabic, tuned for low-end phones first**

Made in Egypt 🇪🇬

[العربية](README.md) | **English**

</div>

---

### What is Windroid PX?
Windroid PX is a free, open-source app that runs Windows games and programs on Android using Wine, Proton, Box64, FEX and DXVK. It is built first of all for phones with **Mali** GPUs (MediaTek Helio and Dimensity), which most similar projects don't focus on.

### Project history
The project was developed in two stages:
1. **Windroid** (first edition): based on [Winlator](https://github.com/brunodev85/winlator) by brunodev85, running games with Wine.
2. **Windroid PX** (current edition): based on [Winlator Ludashi](https://github.com/StevenMXZ/Winlator-Ludashi) by StevenMXZ, adding Proton and stronger DirectX support.

### Why is the first release number 43?
I'm not someone who pushes a new update every few days. I keep testing on my own, sometimes 50 builds in a row, until I have a version that is truly stable, for me first and then for everyone. That's why the first release published here is **build 43** in one go: 43 builds were made and tested on a real phone before reaching you. I'll keep working the same way: few releases, each one well tested.

### Features
- ⚡ **Best settings button** per game: it reads the phone (GPU, RAM, cores) and the game's .exe (32/64-bit, DirectX version), then picks and saves matching settings in one tap.
- 💾 **Save and restore** each game's own settings.
- 🎮 **Ready-made gamepads** for GTA Vice City, Road Rash, Tarzan and Feeding Frenzy. They include a HOLD button that keeps the gas pressed, TAB to switch weapons, and L and R to look left and right.
- 🖥️ **Windroid desktop** with game icons, and a dark file manager with drives C:, D:, E:, X: and Z:.
- 📂 **Any game put on the desktop** (shortcut or .exe) **appears in Games by itself**, with its icon.
- 📺 **Full screen** for old and new games.
- 🌍 **Full Arabic interface**, which you can switch in the app's language settings.
- 🪵 **Debug Logs** with a summary and fix hints.

### Tested games
Tested on an **Infinix Hot 50i** (Helio G81, Mali-G52 MC2, 8 GB RAM, Android 14):

| Game | Status |
|---|---|
| GTA Vice City | ✅ Works (about 22 FPS) |
| Stronghold Crusader | ✅ Works, full screen |
| Road Rash | ✅ Works |
| Disney's Tarzan | ✅ Works |
| Feeding Frenzy | ✅ Works |
| Police | ✅ Works |
| PES 2013 | ❌ Doesn't run on Mali-G52 (GPU driver issue) |

### Install
1. Download the latest APK from [Releases](../../releases).
2. Install it, allowing installs from unknown sources if your phone asks.
3. Open the app, create a computer, and put your games in the phone's `Download` folder (drive D: inside the app).

### Building from source
The app is built automatically by GitHub Actions. The workflow fetches Winlator Ludashi (commit `88d076dbd3c8353d7282472670b3eef088b26368`), applies `rebrandx.py`, which adds all of Windroid's changes, then builds the APK.

---

## 🙏 Credits

- **[brunodev85 (BrunoSX)](https://github.com/brunodev85/winlator)**: Creator of the original Winlator, the base of the first stage, and of the file manager (wfm).
- **[StevenMXZ](https://github.com/StevenMXZ/Winlator-Ludashi)**: Creator of Winlator Ludashi, the base of Windroid PX.
- **Wine, Proton, Box64, FEX-Emu, DXVK, VKD3D-Proton, cnc-ddraw**: And all their contributors.

Licenses for these components are in `THIRD_PARTY_NOTICES.txt`.

## 📄 License

Windroid PX is a derivative of Winlator Ludashi and is released under the **GNU General Public License v3.0**. See [`LICENSE`](LICENSE).

---

<div align="center">

**Ahmed Elmhor** — Made in Egypt 🇪🇬

</div>
