#!/usr/bin/env python3
# =====================================================================
#  Windroid Gaming - rebrand layer
#  Runs on GitHub Actions right before the Gradle build.
#  Base: the original Winlator 11.0 source, downloaded by build.yml into
#  the "base" folder (python3 rebrand.py base). All Windroid changes are
#  applied here, at build time:
#    1) package id   com.winlator   -> com.windroid  (installs beside Winlator)
#    2) app name     Winlator       -> Windroid Gaming, Windroid logo + About
#    3) data paths   /data/data/com.winlator -> /data/data/com.windroid
#       (same length, so prebuilt Linux binaries can be patched byte-for-byte)
#    4) launcher icon from icon.png, Start button logo
#    5) fixed signing key, so every new APK installs over the previous one
#    6) wallpapers, desktop themes (dropdown), blue taskbar, "PC" gamepad
#    7) Debug Logs (game errors + app crashes)
#    8) a real Windows desktop (windesk.exe: icon grid, drag, right click,
#       Properties, Recycle Bin); closing the file manager keeps the computer
#    9) 3 quick taps = right click
#   10) Gaming: per-game settings, Save / Default settings, Export (GitHub)
#   11) DXVK-Sarek, DX chooser, settings in 4 tabs
#   12) Turbo per game (fastest cores, RAM, Box64 Performance, game mode)
# =====================================================================

import base64
import io
import json
import os
import re
import struct
import subprocess
import sys
import tarfile
import zlib

from PIL import Image, ImageDraw

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
MAIN = os.path.join(ROOT, "app", "src", "main")
HERE = os.path.dirname(os.path.abspath(__file__))

OLD_ID, NEW_ID = "com.winlator", "com.windroid"
OLD_PATH, NEW_PATH = b"/data/data/com.winlator", b"/data/data/com.windroid"
APP_NAME = "Windroid Gaming"
LAUNCHER_NAME = "Windroid"   # the name under the icon (the full name is cut on the home screen)
assert len(OLD_PATH) == len(NEW_PATH), "paths must keep the same length"


def log(msg):
    print(f"[windroid] {msg}", flush=True)


def edit(path, pairs, required=True):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for old, new in pairs:
        count = text.count(old)
        if count == 0:
            if required:
                sys.exit(f"[windroid] ERROR: '{old}' not found in {path}")
            continue
        if count > 1:
            sys.exit(f"[windroid] ERROR: '{old[:60]}' found {count} times in {path} (must be once)")
        text = text.replace(old, new)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    log(f"edited {os.path.relpath(path, ROOT)}")


# ---------------------------------------------------------------------
# 1) Gradle: package id, version name, signing key
# ---------------------------------------------------------------------
def patch_mirrors():
    # Maven Central often answers GitHub's build servers with "429 Too Many
    # Requests". Ask Google's copy of Maven Central first (same files), and
    # keep the original as a fallback.
    path = os.path.join(ROOT, "build.gradle")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    mirror = "maven { url 'https://maven-central.storage-download.googleapis.com/maven2/' }"
    if mirror not in text:
        n = text.count("mavenCentral()")
        if n == 0:
            sys.exit("[windroid] ERROR: mavenCentral() not found in build.gradle")
        text = text.replace("mavenCentral()", "google()\n        " + mirror + "\n        mavenCentral()")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    log("build.gradle: Google's Maven Central mirror first (fewer 429 errors)")


def patch_gradle():
    patch_mirrors()
    path = os.path.join(ROOT, "app", "build.gradle")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if "applicationId 'com.winlator'" not in text:
        sys.exit("[windroid] ERROR: applicationId line not found in app/build.gradle")
    text = text.replace("applicationId 'com.winlator'", f"applicationId '{NEW_ID}'")
    # versionName "11.3" -> versionName "11.3-windroid"
    text, n = re.subn(r'versionName "([^"]+)"', r'versionName "\1-windroid"', text, count=1)
    if n != 1:
        sys.exit("[windroid] ERROR: versionName not found in app/build.gradle")
    # versionCode 34 -> 34000 + build number, so every new Windroid APK is
    # "newer" than the last one (Android installs it over the old one and
    # Winlator refreshes its bundled gamepad profiles on version change).
    build_no = int(os.environ.get("GITHUB_RUN_NUMBER", "0") or 0) % 1000
    text, n = re.subn(r"versionCode (\d+)",
                      lambda m: f"versionCode {int(m.group(1)) * 1000 + build_no}", text, count=1)
    if n != 1:
        sys.exit("[windroid] ERROR: versionCode not found in app/build.gradle")
    keystore = os.path.relpath(os.path.join(HERE, "windroid.keystore"), ROOT).replace(os.sep, "/")
    if not os.path.isfile(os.path.join(ROOT, keystore)):
        sys.exit(f"[windroid] ERROR: windroid.keystore not found next to rebrand.py")
    signing = (
        "android {\n"
        "    signingConfigs {\n"
        "        debug {\n"
        f"            storeFile rootProject.file('{keystore}')\n"
        "            storePassword 'windroid'\n"
        "            keyAlias 'windroid'\n"
        "            keyPassword 'windroid'\n"
        "        }\n"
        "    }\n"
        "    // Winlator 11.0 ships its prebuilt .so files in jniLibs AND links them as CMake\n"
        "    // IMPORTED targets, so Gradle finds every one twice: keep the first copy.\n"
        "    packagingOptions {\n"
        "        pickFirst 'lib/**/*.so'\n"
        "    }\n"
    )
    if "android {\n" not in text:
        sys.exit("[windroid] ERROR: 'android {' block not found in app/build.gradle")
    text = text.replace("android {\n", signing, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    log("edited app/build.gradle (package id, version, signing)")

    # Gradle's default memory (512 MB) is too small to pack ~140 MB of assets
    # into the APK ("compressDebugAssets FAILED"), so give it 4 GB.
    props = os.path.join(ROOT, "gradle.properties")
    with open(props, encoding="utf-8") as f:
        text = f.read()
    if "org.gradle.jvmargs" not in text:
        with open(props, "a", encoding="utf-8") as f:
            f.write(("" if text.endswith("\n") else "\n") + "org.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=1g -Dfile.encoding=UTF-8\n")
        log("gradle.properties: Gradle memory set to 4 GB")


# ---------------------------------------------------------------------
# 2) App name + things that must not clash with the official Winlator
# ---------------------------------------------------------------------
def patch_names():
    res = os.path.join(MAIN, "res")
    for d in sorted(os.listdir(res)):
        p = os.path.join(res, d, "strings.xml")
        if d.startswith("values") and os.path.isfile(p):
            edit(p, [('<string name="app_name">Winlator</string>',
                      f'<string name="app_name">{LAUNCHER_NAME}</string>')], required=False)

    # Winlator 11.0 has no FileProvider: add one (used by Debug Logs -> Share)
    edit(os.path.join(MAIN, "AndroidManifest.xml"), [(
        "    </application>\n",
        "        <provider\n"
        "            android:name=\"androidx.core.content.FileProvider\"\n"
        f"            android:authorities=\"{NEW_ID}.FileProvider\"\n"
        "            android:exported=\"false\"\n"
        "            android:grantUriPermissions=\"true\">\n"
        "            <meta-data\n"
        "                android:name=\"android.support.FILE_PROVIDER_PATHS\"\n"
        "                android:resource=\"@xml/windroid_file_paths\" />\n"
        "        </provider>\n"
        "    </application>\n",
    )])
    os.makedirs(os.path.join(MAIN, "res", "xml"), exist_ok=True)
    with open(os.path.join(MAIN, "res", "xml", "windroid_file_paths.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<paths>\n    <files-path name="files" path="." />\n    <external-path name="external" path="." />\n</paths>\n')


# ---------------------------------------------------------------------
# 3) Data paths inside Java / C sources and inside the bundled assets
# ---------------------------------------------------------------------
SOURCE_EXT = (".java", ".kt", ".c", ".h", ".cpp", ".hpp")


def patch_sources():
    count = 0
    for top in ("java", "cpp"):
        for dirpath, _, files in os.walk(os.path.join(MAIN, top)):
            for name in files:
                if not name.endswith(SOURCE_EXT):
                    continue
                p = os.path.join(dirpath, name)
                with open(p, "rb") as f:
                    data = f.read()
                if OLD_PATH in data:
                    with open(p, "wb") as f:
                        f.write(data.replace(OLD_PATH, NEW_PATH))
                    count += 1
                    log(f"path patched: {os.path.relpath(p, ROOT)}")
    log(f"{count} source files patched")


def zstd(args, data):
    return subprocess.run(["zstd", "-q"] + args, input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def patch_tzst(path, member_patches=None):
    # The tar is patched byte-for-byte (same-length replacement), so file
    # sizes, permissions and order stay exactly as upstream built them.
    # Only the checksum of a tar header block that changed is recomputed.
    # member_patches: {"./path/in/tar": function(bytes) -> bytes of same length}
    member_patches = member_patches or {}
    raw = zstd(["-d", "-c"], open(path, "rb").read())
    if OLD_PATH not in raw and not member_patches:
        return False
    hits = raw.count(OLD_PATH)

    header_blocks = set()
    members = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as src:
        for m in src.getmembers():
            header_blocks.add(m.offset)
            header_blocks.add(m.offset_data - 512)
            members[m.name] = (m.offset_data, m.size)

    new = bytearray(raw.replace(OLD_PATH, NEW_PATH))
    for pos in sorted(header_blocks):
        if new[pos:pos + 512] == raw[pos:pos + 512]:
            continue
        block = new[pos:pos + 512]
        block[148:156] = b" " * 8
        new[pos + 148:pos + 156] = b"%06o\0 " % sum(block)

    for name, fn in member_patches.items():
        if name not in members:
            log(f"WARNING: {name} not found in {os.path.basename(path)} - skipped")
            continue
        off, size = members[name]
        changed = fn(bytes(new[off:off + size]))
        if len(changed) != size:
            sys.exit(f"[windroid] ERROR: patch changed the size of {name}")
        new[off:off + size] = changed

    # check: same members, same metadata, data equal after replacement
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as a, \
         tarfile.open(fileobj=io.BytesIO(bytes(new)), mode="r:") as b:
        ma, mb = a.getmembers(), b.getmembers()
        if len(ma) != len(mb):
            sys.exit(f"[windroid] ERROR: member count changed in {path}")
        for x, y in zip(ma, mb):
            if (x.type, x.mode, x.size, x.uid, x.gid) != (y.type, y.mode, y.size, y.uid, y.gid):
                sys.exit(f"[windroid] ERROR: metadata changed for {x.name} in {path}")

    with open(path, "wb") as f:
        f.write(zstd(["-19", "-T0", "-c"], bytes(new)))
    log(f"asset patched: {os.path.relpath(path, ROOT)} ({hits} spots)")
    return True


# ---------------------------------------------------------------------
# Start button logo: Winlator's Wine shows shell32.dll icon group 40
# (one 16x16, 32-bit icon) on the taskbar "Start" button. It is replaced
# in place with the Windroid logo (same size, so nothing else moves).
# ---------------------------------------------------------------------
START_ICON_GROUP = 40


def _pe_resources(d):
    pe = struct.unpack_from("<I", d, 0x3c)[0]
    nsec = struct.unpack_from("<H", d, pe + 6)[0]
    optsz = struct.unpack_from("<H", d, pe + 20)[0]
    magic = struct.unpack_from("<H", d, pe + 24)[0]
    rva = struct.unpack_from("<I", d, pe + 24 + (96 if magic == 0x10b else 112) + 16)[0]
    secs = [struct.unpack_from("<8sIIII", d, pe + 24 + optsz + i * 40) for i in range(nsec)]

    def r2o(r):
        for _, vs, va, rs, ro in secs:
            if va <= r < va + max(vs, rs):
                return r - va + ro

    base = r2o(rva)
    found = {}

    def walk(off, path):
        nn, ni = struct.unpack_from("<HH", d, off + 12)
        for i in range(nn + ni):
            name, ent = struct.unpack_from("<II", d, off + 16 + i * 8)
            if ent & 0x80000000:
                walk(base + (ent & 0x7fffffff), path + [name])
            else:
                drva, size = struct.unpack_from("<II", d, base + ent)
                found[tuple(path[:2])] = (r2o(drva), size)

    walk(base, [])
    return found


def patch_start_icon(data):
    try:
        res = _pe_resources(data)
        goff, _ = res[(14, START_ICON_GROUP)]
    except Exception:
        log("WARNING: start button icon not found in shell32.dll - kept the original")
        return data
    out = bytearray(data)
    logo = Image.open(os.path.join(HERE, "icon.png")).convert("RGBA")
    count = struct.unpack_from("<HHH", data, goff)[2]
    for i in range(count):
        w, h, _, _, _, bpp, _, icon_id = struct.unpack_from("<BBBBHHIH", data, goff + 6 + i * 14)
        w, h = w or 256, h or 256
        ioff, isize = res.get((3, icon_id), (None, 0))
        if ioff is None or bpp != 32 or data[ioff:ioff + 4] == b"\x89PNG":
            continue
        img = logo.resize((w, h), Image.LANCZOS)
        pixels = bytearray()
        for y in range(h - 1, -1, -1):              # DIB rows go bottom-up
            for x in range(w):
                r, g, b, a = img.getpixel((x, y))
                pixels += bytes((b, g, r, a))
        mask_size = ((w + 31) // 32) * 4 * h
        if 40 + len(pixels) + mask_size > isize:
            continue
        out[ioff + 40:ioff + 40 + len(pixels)] = pixels
        out[ioff + 40 + len(pixels):ioff + 40 + len(pixels) + mask_size] = bytes(mask_size)
    log("start button logo replaced in shell32.dll")
    return bytes(out)


START_ICON_PATCHES = {
    "./opt/wine/lib/wine/x86_64-windows/shell32.dll": patch_start_icon,
    "./opt/wine/lib/wine/i386-windows/shell32.dll": patch_start_icon,
}


def patch_assets():
    count = 0
    for dirpath, _, files in os.walk(os.path.join(MAIN, "assets")):
        for name in files:
            p = os.path.join(dirpath, name)
            if name.endswith(".tzst"):
                count += patch_tzst(p, START_ICON_PATCHES if name == "rootfs.tzst" else None)
            else:
                with open(p, "rb") as f:
                    data = f.read()
                if OLD_PATH in data:
                    with open(p, "wb") as f:
                        f.write(data.replace(OLD_PATH, NEW_PATH))
                    count += 1
                    log(f"asset patched: {os.path.relpath(p, ROOT)}")
    log(f"{count} asset files patched")


# ---------------------------------------------------------------------
# 4) Launcher icon
# ---------------------------------------------------------------------
LEGACY = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
FOREGROUND_SCALE = 0.68   # keeps "MADE IN EGYPT" inside round icon masks


def patch_icon():
    src = Image.open(os.path.join(HERE, "icon.png")).convert("RGBA")
    res = os.path.join(MAIN, "res")
    for density, size in LEGACY.items():
        folder = os.path.join(res, f"mipmap-{density}")
        os.makedirs(folder, exist_ok=True)
        square = src.resize((size, size), Image.LANCZOS)
        square.save(os.path.join(folder, "ic_launcher.png"))

        mask = Image.new("L", (size * 4, size * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        round_icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        round_icon.paste(square, (0, 0), mask)
        round_icon.save(os.path.join(folder, "ic_launcher_round.png"))

        fg_size = size * 108 // 48
        inner = int(fg_size * FOREGROUND_SCALE)
        fg = Image.new("RGBA", (fg_size, fg_size), (0, 0, 0, 0))
        off = (fg_size - inner) // 2
        fg.paste(src.resize((inner, inner), Image.LANCZOS), (off, off))
        fg.save(os.path.join(folder, "ic_launcher_foreground.png"))

    adaptive = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background"/>\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>\n'
        '</adaptive-icon>\n'
    )
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        with open(os.path.join(res, "mipmap-anydpi-v26", name), "w", encoding="utf-8") as f:
            f.write(adaptive)
    log("launcher icon replaced")


# ---------------------------------------------------------------------
# 5) "PC" gamepad profile (PPSSPP / PSP style layout, Xbox buttons)
# ---------------------------------------------------------------------
PC_PROFILE_ID = 90   # high id, so it never collides with the user's own profiles


def _btn(binding, x, y, shape="CIRCLE", scale=0.8, text=""):
    return {"type": "BUTTON", "shape": shape, "bindings": [binding, "NONE", "NONE", "NONE"],
            "scale": scale, "x": x, "y": y, "toggleSwitch": False, "text": text, "iconId": 0}


def patch_gamepad_profile():
    elements = [
        _btn("GAMEPAD_BUTTON_L2", 0.10, 0.10, "RECT", 0.8, "L2"),
        _btn("GAMEPAD_BUTTON_L1", 0.10, 0.26, "RECT", 0.9, "L1"),
        _btn("GAMEPAD_BUTTON_R2", 0.90, 0.10, "RECT", 0.8, "R2"),
        _btn("GAMEPAD_BUTTON_R1", 0.90, 0.26, "RECT", 0.9, "R1"),
        {"type": "D_PAD", "shape": "CIRCLE",
         "bindings": ["GAMEPAD_DPAD_UP", "GAMEPAD_DPAD_RIGHT", "GAMEPAD_DPAD_DOWN", "GAMEPAD_DPAD_LEFT"],
         "scale": 0.8, "x": 0.16, "y": 0.50, "toggleSwitch": False, "text": "", "iconId": 0},
        {"type": "STICK", "shape": "CIRCLE",
         "bindings": ["GAMEPAD_LEFT_THUMB_UP", "GAMEPAD_LEFT_THUMB_RIGHT",
                      "GAMEPAD_LEFT_THUMB_DOWN", "GAMEPAD_LEFT_THUMB_LEFT"],
         "scale": 0.9, "x": 0.16, "y": 0.83, "toggleSwitch": False, "text": "", "iconId": 0},
        _btn("GAMEPAD_BUTTON_Y", 0.858, 0.68, text="△"),   # triangle
        _btn("GAMEPAD_BUTTON_X", 0.808, 0.79, text="□"),   # square
        _btn("GAMEPAD_BUTTON_B", 0.908, 0.79, text="○"),   # circle
        _btn("GAMEPAD_BUTTON_A", 0.858, 0.90, text="✕"),   # cross
        _btn("GAMEPAD_BUTTON_SELECT", 0.52, 0.90, "ROUND_RECT", 0.8, "SELECT"),
        _btn("GAMEPAD_BUTTON_START", 0.60, 0.90, "ROUND_RECT", 0.8, "START"),
    ]
    profile = {"id": PC_PROFILE_ID, "name": "PC", "cursorSpeed": 1, "elements": elements}
    path = os.path.join(MAIN, "assets", "inputcontrols", "profiles", f"controls-{PC_PROFILE_ID}.icp")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False)
    log(f"gamepad profile 'PC' added ({os.path.relpath(path, ROOT)})")

    # "GTA Vice City": Winlator's FPS layout, but R = next weapon and
    # E = previous weapon (the game changes weapons with the mouse wheel)
    profiles = os.path.join(MAIN, "assets", "inputcontrols", "profiles")
    with open(os.path.join(profiles, "controls-4.icp"), encoding="utf-8") as f:
        gta = json.load(f)
    swaps = {"KEY_R": ("MOUSE_SCROLL_DOWN", "R"), "KEY_E": ("MOUSE_SCROLL_UP", "E")}
    done = 0
    for element in gta["elements"]:
        if element.get("type") == "BUTTON" and element["bindings"][0] in swaps:
            binding, label = swaps[element["bindings"][0]]
            element["bindings"][0] = binding
            element["text"] = label
            done += 1
    if done != 2:
        sys.exit("[windroid] ERROR: R / E buttons not found in the FPS profile")
    gta["id"], gta["name"] = PC_PROFILE_ID + 1, "GTA Vice City"
    with open(os.path.join(profiles, f"controls-{PC_PROFILE_ID + 1}.icp"), "w", encoding="utf-8") as f:
        json.dump(gta, f, ensure_ascii=False)
    log("gamepad profile 'GTA Vice City' added (R = next weapon, E = previous weapon)")

    # Upstream only refreshes profiles that already exist on the phone.
    # Also copy profiles that are new in the APK (like "PC").
    edit(os.path.join(MAIN, "java", "com", "winlator", "inputcontrols", "InputControlsManager.java"), [(
        "                if (targetFile != null) {\n"
        "                    FileUtils.copy(context, assetPath, targetFile);\n"
        "                }\n",
        "                if (targetFile != null) {\n"
        "                    FileUtils.copy(context, assetPath, targetFile);\n"
        "                }\n"
        "                else {\n"
        "                    // Windroid: install profiles that are new in this APK\n"
        "                    File newProfileFile = ControlsProfile.getProfileFile(context, originProfile.id);\n"
        "                    if (!newProfileFile.exists()) FileUtils.copy(context, assetPath, newProfileFile);\n"
        "                }\n",
    )])


# ---------------------------------------------------------------------
# 6) Logs card in Settings - shown only while "Enable Wine debug" is on
# ---------------------------------------------------------------------
LOGS_CARD_XML = """
                    <!-- Windroid: logs card (visible only while Wine debug is enabled) -->
                    <LinearLayout
                        android:id="@+id/LLWindroidLogsCard"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:layout_marginTop="6dp"
                        android:layout_marginBottom="6dp"
                        android:background="@drawable/windroid_logs_card"
                        android:orientation="vertical"
                        android:padding="12dp"
                        android:visibility="gone">

                        <TextView
                            android:layout_width="wrap_content"
                            android:layout_height="wrap_content"
                            android:text="Error Logs"
                            android:textStyle="bold" />

                        <TextView
                            android:id="@+id/TVWindroidLogsInfo"
                            android:layout_width="match_parent"
                            android:layout_height="wrap_content"
                            android:layout_marginTop="4dp"
                            android:textSize="12sp" />

                        <LinearLayout
                            android:layout_width="match_parent"
                            android:layout_height="wrap_content"
                            android:layout_marginTop="8dp"
                            android:gravity="center_horizontal"
                            android:orientation="horizontal">

                            <Button
                                style="@style/ButtonNeutral"
                                android:id="@+id/BTWindroidViewLogs"
                                android:layout_width="wrap_content"
                                android:layout_height="wrap_content"
                                android:layout_marginRight="8dp"
                                android:text="View Logs" />

                            <Button
                                style="@style/ButtonNeutral"
                                android:id="@+id/BTWindroidShareLogs"
                                android:layout_width="wrap_content"
                                android:layout_height="wrap_content"
                                android:text="Share Logs" />
                        </LinearLayout>
                    </LinearLayout>
"""

LOGS_CARD_DRAWABLE = """<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">
    <corners android:radius="8dp" />
    <stroke android:width="1dp" android:color="#607d8b" />
    <solid android:color="#1a607d8b" />
</shape>
"""

LOGS_CARD_JAVA = """
        // ---- Windroid: logs card (shown only while "Enable Wine debug" is on) ----
        final View llWindroidLogsCard = view.findViewById(R.id.LLWindroidLogsCard);
        final TextView tvWindroidLogsInfo = view.findViewById(R.id.TVWindroidLogsInfo);
        final Runnable windroidRefreshLogsCard = () -> {
            llWindroidLogsCard.setVisibility(cbEnableWineDebug.isChecked() ? View.VISIBLE : View.GONE);
            File logFile = new File(preferences.getString("log_file", LogView.getLogFile().getPath()));
            if (logFile.isFile() && logFile.length() > 0) {
                tvWindroidLogsInfo.setText(logFile.getPath() + "\\n" + (logFile.length() / 1024) + " KB - "
                    + android.text.format.DateFormat.format("yyyy-MM-dd HH:mm", logFile.lastModified()));
            }
            else {
                tvWindroidLogsInfo.setText("No logs yet.\\n1) Turn on \\"Save logs to file\\" and press Save.\\n2) Run your game, then close it.\\n3) Come back here.\\nIf it stays empty, allow Files access for this app in Android settings.");
            }
        };
        windroidRefreshLogsCard.run();
        cbEnableWineDebug.setOnCheckedChangeListener((buttonView, isChecked) -> windroidRefreshLogsCard.run());

        view.findViewById(R.id.BTWindroidViewLogs).setOnClickListener((v) -> {
            File logFile = new File(preferences.getString("log_file", LogView.getLogFile().getPath()));
            if (!logFile.isFile() || logFile.length() == 0) {
                AppUtils.showToast(getContext(), "No logs yet - run a game first");
                return;
            }
            String text;
            try (java.io.RandomAccessFile raf = new java.io.RandomAccessFile(logFile, "r")) {
                long maxBytes = 200 * 1024;
                long start = Math.max(0, raf.length() - maxBytes);
                byte[] data = new byte[(int)(raf.length() - start)];
                raf.seek(start);
                raf.readFully(data);
                text = (start > 0 ? "... (showing the last 200 KB)\\n\\n" : "") + new String(data, java.nio.charset.StandardCharsets.UTF_8);
            }
            catch (java.io.IOException e) {
                AppUtils.showToast(getContext(), "Unable to read logs: " + e.getMessage());
                return;
            }
            TextView tvLog = new TextView(getContext());
            tvLog.setText(text);
            tvLog.setTextSize(10);
            tvLog.setTypeface(android.graphics.Typeface.MONOSPACE);
            tvLog.setTextIsSelectable(true);
            int pad = (int)(12 * getResources().getDisplayMetrics().density);
            tvLog.setPadding(pad, pad, pad, pad);
            android.widget.ScrollView scrollView = new android.widget.ScrollView(getContext());
            scrollView.addView(tvLog);
            new android.app.AlertDialog.Builder(getContext())
                .setTitle("Error Logs")
                .setView(scrollView)
                .setPositiveButton(android.R.string.ok, null)
                .show();
        });

        view.findViewById(R.id.BTWindroidShareLogs).setOnClickListener((v) -> {
            File logFile = new File(preferences.getString("log_file", LogView.getLogFile().getPath()));
            if (!logFile.isFile() || logFile.length() == 0) {
                AppUtils.showToast(getContext(), "No logs yet - run a game first");
                return;
            }
            try {
                File shareDir = new File(getContext().getFilesDir(), "windroid_logs");
                shareDir.mkdirs();
                File shareFile = new File(shareDir, "logs.txt");
                java.nio.file.Files.copy(logFile.toPath(), shareFile.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                Uri uri = androidx.core.content.FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".FileProvider", shareFile);
                Intent intent = new Intent(Intent.ACTION_SEND);
                intent.setType("text/plain");
                intent.putExtra(Intent.EXTRA_STREAM, uri);
                intent.putExtra(Intent.EXTRA_SUBJECT, "Windroid Gaming logs");
                intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivity(Intent.createChooser(intent, "Share Logs"));
            }
            catch (Exception e) {
                AppUtils.showToast(getContext(), "Unable to share logs: " + e.getMessage());
            }
        });
        // ---- end Windroid logs card ----
"""


def patch_logs_card():
    layout = os.path.join(MAIN, "res", "layout", "settings_fragment.xml")
    edit(layout, [(
        "                    </HorizontalScrollView>\n",
        "                    </HorizontalScrollView>\n" + LOGS_CARD_XML,
    )])
    with open(os.path.join(MAIN, "res", "drawable", "windroid_logs_card.xml"), "w", encoding="utf-8") as f:
        f.write(LOGS_CARD_DRAWABLE)
    edit(os.path.join(MAIN, "java", "com", "winlator", "SettingsFragment.java"), [(
        "        loadWineDebugChannels(view, wineDebugChannels);\n",
        "        loadWineDebugChannels(view, wineDebugChannels);\n" + LOGS_CARD_JAVA,
    )])


# ---------------------------------------------------------------------
# 7) Desktop wallpapers (same two styles as Win Linux Gaming, with the
#    Windroid logo in the middle):
#      wallpaper-1 (default) = beige / white / black curve
#      wallpaper-2           = green
#    A wallpaper folder may now have background.png (drawn full screen)
#    and preview.png (thumbnail in the picker).
# ---------------------------------------------------------------------
WP_W, WP_H = 1280, 720


def _rounded_logo(size):
    logo = Image.open(os.path.join(HERE, "icon.png")).convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1),
                                           radius=int(size * 4 * 0.22), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(logo, (0, 0), mask)
    return out


def _bezier(p0, p1, p2, p3, steps=200):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts


def _beige_background():
    s = 2   # draw big, then shrink for smooth edges
    W, H = WP_W * s, WP_H * s
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)

    def curve(dx):
        return [(x * W + dx * W, y * H) for x, y in
                _bezier((0.70, -0.02), (0.45, 0.35), (0.28, 0.65), (0.40, 1.02))]

    d.polygon(curve(0.0) + [(W, H), (W, 0)], fill=(255, 255, 255))      # white band
    d.polygon(curve(0.07) + [(W, H), (W, 0)], fill=(200, 190, 180))     # thin grey line
    d.polygon(curve(0.082) + [(W, H), (W, 0)], fill=(140, 117, 86))     # beige
    return img.resize((WP_W, WP_H), Image.LANCZOS)


def _green_background():
    img = Image.new("RGB", (WP_W, WP_H))
    px = img.load()
    cx, cy = WP_W / 2, WP_H / 2
    maxd = (cx ** 2 + cy ** 2) ** 0.5
    for y in range(WP_H):
        for x in range(WP_W):
            t = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 / maxd   # 0 center -> 1 corner
            px[x, y] = (int(46 - 36 * t), int(125 - 85 * t), int(50 - 38 * t))
    return img


def _write_wallpaper(folder, background, primary, secondary):
    os.makedirs(folder, exist_ok=True)
    logo = _rounded_logo(512)
    logo.save(os.path.join(folder, "image.png"))
    background.save(os.path.join(folder, "background.png"))
    preview = background.copy()
    t = int(WP_H * 0.5)
    small = logo.resize((t, t), Image.LANCZOS)
    preview.paste(small, ((WP_W - t) // 2, (WP_H - t) // 2), small)
    preview.resize((384, 216), Image.LANCZOS).save(os.path.join(folder, "preview.png"))
    with open(os.path.join(folder, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"primaryColor": primary, "secondaryColor": secondary,
                   "orientation": "vertical", "scale": 0.5}, f, indent=4)


def patch_wallpapers():
    base = os.path.join(MAIN, "assets", "wallpapers")
    _write_wallpaper(os.path.join(base, "wallpaper-1"), _beige_background(), "#000000", "#8c7556")
    _write_wallpaper(os.path.join(base, "wallpaper-2"), _green_background(), "#1b5e20", "#2e7d32")

    # only two choices in the picker
    edit(os.path.join(MAIN, "java", "com", "winlator", "widget", "ImagePickerView.java"), [
        ('Arrays.asList("wallpaper-1", "wallpaper-2", "wallpaper-3")',
         'Arrays.asList("wallpaper-1", "wallpaper-2")'),
        ('imageView.setImageBitmap(ImageUtils.getBitmapFromAsset(context, "wallpapers/"+source+"/image.png"));',
         'Bitmap windroidPreview = ImageUtils.getBitmapFromAsset(context, "wallpapers/"+source+"/preview.png");\n'
         '                imageView.setImageBitmap(windroidPreview != null ? windroidPreview : '
         'ImageUtils.getBitmapFromAsset(context, "wallpapers/"+source+"/image.png"));'),
    ])
    # full-screen background.png under the centered logo
    edit(os.path.join(MAIN, "java", "com", "winlator", "core", "WineThemeManager.java"), [(
        "            float targetSize = outputHeight * scale;\n",
        "            Bitmap windroidBackground = ImageUtils.getBitmapFromAsset(context, wallpaperDir+\"/background.png\");\n"
        "            if (windroidBackground != null) {\n"
        "                float bgScale = Math.max((float)outputWidth / windroidBackground.getWidth(), (float)outputHeight / windroidBackground.getHeight());\n"
        "                float bgWidth = windroidBackground.getWidth() * bgScale;\n"
        "                float bgHeight = windroidBackground.getHeight() * bgScale;\n"
        "                canvas.drawBitmap(windroidBackground, new Rect(0, 0, windroidBackground.getWidth(), windroidBackground.getHeight()),\n"
        "                    new RectF((outputWidth - bgWidth) * 0.5f, (outputHeight - bgHeight) * 0.5f, (outputWidth + bgWidth) * 0.5f, (outputHeight + bgHeight) * 0.5f), paint);\n"
        "            }\n\n"
        "            float targetSize = outputHeight * scale;\n",
    )])
    log("wallpapers: Windroid beige (default) + Windroid green")


# ---------------------------------------------------------------------
# 8) Desktop look (container settings, first tab, "Theme"):
#    XP Style (default), Windows 7 Style, Windows 10 Style, plus
#    Winlator's original Light / Dark. Only window/menu colors change -
#    this has nothing to do with the Windows version setting.
# ---------------------------------------------------------------------
THEMES = {
    "XP": ("XP Style", "RBWindroidXP", [
        ("ActiveBorder", "212 208 200"), ("ActiveTitle", "0 84 227"), ("AppWorkspace", "128 128 128"),
        ("ButtonAlternateFace", "181 181 181"), ("ButtonDkShadow", "113 111 100"), ("ButtonFace", "236 233 216"),
        ("ButtonHilight", "255 255 255"), ("ButtonLight", "241 239 226"), ("ButtonShadow", "172 168 153"),
        ("ButtonText", "0 0 0"), ("GradientActiveTitle", "61 149 255"), ("GradientInactiveTitle", "157 185 235"),
        ("GrayText", "172 168 153"), ("Hilight", "49 106 197"), ("HilightText", "255 255 255"),
        ("HotTrackingColor", "0 0 128"), ("InactiveBorder", "212 208 200"), ("InactiveTitle", "122 150 223"),
        ("InactiveTitleText", "216 228 248"), ("InfoText", "0 0 0"), ("InfoWindow", "255 255 225"),
        ("Menu", "255 255 255"), ("MenuBar", "236 233 216"), ("MenuHilight", "49 106 197"), ("MenuText", "0 0 0"),
        ("Scrollbar", "212 208 200"), ("TitleText", "255 255 255"), ("Window", "255 255 255"),
        ("WindowFrame", "0 0 0"), ("WindowText", "0 0 0"),
    ]),
    "WIN7": ("Windows 7 Style", "RBWindroid7", [
        ("ActiveBorder", "180 180 180"), ("ActiveTitle", "153 180 209"), ("AppWorkspace", "171 171 171"),
        ("ButtonAlternateFace", "0 0 0"), ("ButtonDkShadow", "105 105 105"), ("ButtonFace", "240 240 240"),
        ("ButtonHilight", "255 255 255"), ("ButtonLight", "227 227 227"), ("ButtonShadow", "160 160 160"),
        ("ButtonText", "0 0 0"), ("GradientActiveTitle", "185 209 234"), ("GradientInactiveTitle", "215 228 242"),
        ("GrayText", "109 109 109"), ("Hilight", "51 153 255"), ("HilightText", "255 255 255"),
        ("HotTrackingColor", "0 102 204"), ("InactiveBorder", "244 247 252"), ("InactiveTitle", "191 205 219"),
        ("InactiveTitleText", "67 78 84"), ("InfoText", "0 0 0"), ("InfoWindow", "255 255 225"),
        ("Menu", "240 240 240"), ("MenuBar", "240 240 240"), ("MenuHilight", "51 153 255"), ("MenuText", "0 0 0"),
        ("Scrollbar", "200 200 200"), ("TitleText", "0 0 0"), ("Window", "255 255 255"),
        ("WindowFrame", "100 100 100"), ("WindowText", "0 0 0"),
    ]),
    "WIN10": ("Windows 10 Style", "RBWindroid10", [
        ("ActiveBorder", "0 120 215"), ("ActiveTitle", "255 255 255"), ("AppWorkspace", "171 171 171"),
        ("ButtonAlternateFace", "0 0 0"), ("ButtonDkShadow", "105 105 105"), ("ButtonFace", "240 240 240"),
        ("ButtonHilight", "255 255 255"), ("ButtonLight", "227 227 227"), ("ButtonShadow", "160 160 160"),
        ("ButtonText", "0 0 0"), ("GradientActiveTitle", "255 255 255"), ("GradientInactiveTitle", "255 255 255"),
        ("GrayText", "109 109 109"), ("Hilight", "0 120 215"), ("HilightText", "255 255 255"),
        ("HotTrackingColor", "0 102 204"), ("InactiveBorder", "170 170 170"), ("InactiveTitle", "255 255 255"),
        ("InactiveTitleText", "153 153 153"), ("InfoText", "0 0 0"), ("InfoWindow", "255 255 225"),
        ("Menu", "242 242 242"), ("MenuBar", "255 255 255"), ("MenuHilight", "0 120 215"), ("MenuText", "0 0 0"),
        ("Scrollbar", "205 205 205"), ("TitleText", "0 0 0"), ("Window", "255 255 255"),
        ("WindowFrame", "100 100 100"), ("WindowText", "0 0 0"),
    ]),
}


def patch_themes():
    java = os.path.join(MAIN, "java", "com", "winlator")
    reg = '                registryEditor.setStringValue("Control Panel\\\\Colors", "{}", {});\n'
    dark_end = reg.format("WindowText", '"255 255 255"') + "            }\n"
    blocks = ""
    for name, (_, _, colors) in THEMES.items():
        blocks += f"            else if (themeInfo.theme == Theme.{name}) {{\n"
        blocks += reg.format("Background", "background")
        for key, value in colors:
            blocks += reg.format(key, f'"{value}"')
        blocks += "            }\n"
    names = ", ".join(THEMES)
    edit(os.path.join(java, "core", "WineThemeManager.java"), [
        ("public enum Theme {LIGHT, DARK}", f"public enum Theme {{LIGHT, DARK, {names}}}"),
        ("DEFAULT_DESKTOP_THEME = Theme.LIGHT+", "DEFAULT_DESKTOP_THEME = Theme.DARK+"),
        (dark_end, dark_end + blocks),
    ])

    # radio button <-> theme, in both directions
    check = "R.id.RBDark"
    get = "WineThemeManager.Theme.DARK"
    for name, (_, rb, _) in reversed(list(THEMES.items())):
        check = f"(desktopTheme.theme == WineThemeManager.Theme.{name} ? R.id.{rb} : {check})"
        get = f"(rgDesktopTheme.getCheckedRadioButtonId() == R.id.{rb} ? WineThemeManager.Theme.{name} : {get})"
    spinner_sync = (
        "\n        // Windroid: the theme is picked from a dropdown; the hidden radio buttons keep the value\n"
        "        final int[] windroidThemeIds = {" + ", ".join(f"R.id.{rb}" for _, rb, _ in THEMES.values()) + ", R.id.RBLight, R.id.RBDark};\n"
        "        final android.widget.Spinner sWindroidTheme = view.findViewById(R.id.SWindroidTheme);\n"
        "        for (int i = 0; i < windroidThemeIds.length; i++) if (windroidThemeIds[i] == rgDesktopTheme.getCheckedRadioButtonId()) sWindroidTheme.setSelection(i);\n"
        "        sWindroidTheme.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {\n"
        "            @Override\n"
        "            public void onItemSelected(android.widget.AdapterView<?> parent, View v, int position, long id) {\n"
        "                rgDesktopTheme.check(windroidThemeIds[position]);\n"
        "            }\n\n"
        "            @Override\n"
        "            public void onNothingSelected(android.widget.AdapterView<?> parent) {}\n"
        "        });\n"
    )
    edit(os.path.join(java, "ContainerDetailFragment.java"), [
        ("        RadioGroup rgDesktopTheme = view.findViewById(R.id.RGDesktopTheme);\n"
         "        rgDesktopTheme.check(desktopTheme.theme == WineThemeManager.Theme.LIGHT ? R.id.RBLight : R.id.RBDark);\n",
         "        final RadioGroup rgDesktopTheme = view.findViewById(R.id.RGDesktopTheme);\n"
         f"        rgDesktopTheme.check(desktopTheme.theme == WineThemeManager.Theme.LIGHT ? R.id.RBLight : {check});\n" + spinner_sync),
        ("WineThemeManager.Theme theme = rgDesktopTheme.getCheckedRadioButtonId() == R.id.RBLight ? "
         "WineThemeManager.Theme.LIGHT : WineThemeManager.Theme.DARK;",
         "WineThemeManager.Theme theme = rgDesktopTheme.getCheckedRadioButtonId() == R.id.RBLight ? "
         f"WineThemeManager.Theme.LIGHT : {get};"),
    ])

    # Windroid styles first, then Winlator's Light / Dark; list goes vertical so it fits phones
    radios = ""
    for name, (label, rb, _) in THEMES.items():
        radios += ('                            <RadioButton\n'
                   f'                                android:id="@+id/{rb}"\n'
                   '                                android:layout_width="wrap_content"\n'
                   '                                android:layout_height="wrap_content"\n'
                   f'                                android:text="{label}" />\n\n')
    entries = "".join(f"        <item>{label}</item>\n" for label, _, _ in THEMES.values())
    with open(os.path.join(MAIN, "res", "values", "windroid_arrays.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
                '    <string-array name="windroid_theme_entries">\n' + entries +
                '        <item>Light</item>\n        <item>Dark</item>\n    </string-array>\n</resources>\n')
    edit(os.path.join(MAIN, "res", "layout", "container_detail_fragment.xml"), [
        ('                        <RadioGroup\n'
         '                            android:id="@+id/RGDesktopTheme"\n'
         '                            android:layout_width="match_parent"\n'
         '                            android:layout_height="wrap_content"\n'
         '                            android:orientation="horizontal"\n'
         '                            android:gravity="center_vertical">\n\n',
         '                        <Spinner\n'
         '                            style="@style/ComboBox"\n'
         '                            android:layout_width="match_parent"\n'
         '                            android:id="@+id/SWindroidTheme"\n'
         '                            android:entries="@array/windroid_theme_entries" />\n\n'
         '                        <RadioGroup\n'
         '                            android:id="@+id/RGDesktopTheme"\n'
         '                            android:layout_width="match_parent"\n'
         '                            android:layout_height="wrap_content"\n'
         '                            android:visibility="gone"\n'
         '                            android:orientation="vertical">\n\n' + radios),
    ])
    log("desktop themes (dropdown): XP, Windows 7, Windows 10, Light, Dark (default)")


# ---------------------------------------------------------------------
# 9) Debug Logs: "Debug Logs" checkbox at the bottom of Settings ->
#    a bug item appears in the side menu (under About) with one log per
#    game run (time, game, errors) + Copy / Share / Delete.
# ---------------------------------------------------------------------
DEBUG_LOGS_JAVA = r'''package com.winlator.core;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.net.Uri;
import android.text.format.DateFormat;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.core.content.FileProvider;

import com.winlator.container.Container;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Locale;

// =====================================================================
//  Windroid Gaming - Debug Logs
//  When "Debug Logs" is on (Settings), every game run gets its own
//  session file with the time, the game name and the errors printed by
//  Wine / Box64 while it was running. The "Debug Logs" item in the side
//  menu lists the sessions; each one can be copied, shared or deleted.
//  Files live in the app's own storage, so no storage permission is needed.
// =====================================================================
public abstract class WindroidDebugLogs {
    public static final String PREF_KEY = "windroid_debug_logs";
    private static final int MAX_SESSIONS = 30;
    private static final long MAX_SESSION_BYTES = 2 * 1024 * 1024;
    private static final String[] ERROR_MARKERS = {"info:", "warn:", "err:", "error", "exception", "fatal", "failed", "crash", "segfault", "sigsegv", "sigill", "sigbus", "unhandled", "not found", "cannot",
        "box64 arm64", "killed", "aborted"};

    // ------------------------------------------------------------- folder
    public static File getDir(Context context) {
        File dir = new File(context.getFilesDir(), "windroid_debug_logs");
        if (!dir.isDirectory()) dir.mkdirs();
        return dir;
    }

    private static File[] getSessions(Context context) {
        File[] files = getDir(context).listFiles((dir, name) -> name.endsWith(".txt"));
        if (files == null) return new File[0];
        Arrays.sort(files, (a, b) -> b.getName().compareTo(a.getName()));   // newest first
        return files;
    }

    // ------------------------------------------------------------- recording
    public static Callback<String> startSession(Context context, String gameName, Container container) {
        File[] sessions = getSessions(context);
        for (int i = MAX_SESSIONS - 1; i < sessions.length; i++) sessions[i].delete();

        long now = System.currentTimeMillis();
        String fileName = DateFormat.format("yyyyMMdd-HHmmss", now) + ".txt";
        final File file = new File(getDir(context), fileName);
        try (BufferedWriter writer = new BufferedWriter(new FileWriter(file))) {
            writer.write("Game: " + gameName + "\n");
            writer.write("Time: " + DateFormat.format("yyyy-MM-dd HH:mm:ss", now) + "\n");
            if (container != null) {
                writer.write("Container: " + container.getName() + "\n");
                String dxName = container.getDXWrapper();
                if (dxName.equals("dxvk") && "1.14.1".equals(new KeyValueSet(container.getDXWrapperConfig()).get("version"))) dxName = "dxvk-sarek";
                writer.write("Graphics: " + container.getGraphicsDriver() + " | DX: " + dxName + " | Screen: " + container.getScreenSize() + "\n");
                String extraDxvk = container.getExtra("windroidDxvkOptions", "").trim();
                if (!extraDxvk.isEmpty()) writer.write("Extra DXVK options: " + extraDxvk.replace("\n", " ; ") + "\n");
            }
            writer.write("----------------------------------------\n");
        }
        catch (IOException e) {
            return (line) -> {};
        }

        currentSession = file;
        if (container != null) watchDxvkLogs(file, new File(container.getRootDir(), ".wine/drive_c/windroid_logs"));

        final boolean[] dllReportWritten = {false};
        return (line) -> {
            if (line == null) return;
            // Box64 diagnostics (BOX64_DYNAREC_LOG=1): keep only what tells why a program's
            // translations are (not) saved, drop the thousands of memory lines
            if (line.startsWith("[BOX64] ") || line.startsWith("[BOX32] ")) {
                String l = line.toLowerCase(Locale.ENGLISH);
                boolean useful = l.contains("dynacache") || l.contains("ignoring mapping")
                    || (l.contains("mapping of fd") && (l.contains(".exe") || l.contains(".dll")));
                if (!useful && (l.contains("free dynablocks") || l.contains("unmap ") || l.contains("max_db") || l.contains("bridge")
                    || l.contains("altjump") || l.contains("mapping of fd") || l.contains("enlarging mapping") || l.contains("volatile"))) return;
            }
            // first line from Wine = the game files are in place: note which DirectX files are really there
            if (!dllReportWritten[0] && container != null) {
                dllReportWritten[0] = true;
                String report = dllReport(container);
                synchronized (file) {
                    try (BufferedWriter writer = new BufferedWriter(new FileWriter(file, true))) {
                        writer.write(report);
                    }
                    catch (IOException e) {}
                }
            }
            String lower = line.toLowerCase(Locale.ENGLISH);
            boolean isError = false;
            for (String marker : ERROR_MARKERS) {
                if (lower.contains(marker)) {
                    isError = true;
                    break;
                }
            }
            if (!isError) return;
            synchronized (file) {
                if (file.length() > MAX_SESSION_BYTES) return;
                try (BufferedWriter writer = new BufferedWriter(new FileWriter(file, true))) {
                    writer.write("[" + DateFormat.format("HH:mm:ss", System.currentTimeMillis()) + "] " + line + "\n");
                }
                catch (IOException e) {}
            }
        };
    }

    // DXVK writes its messages to files (C:\\windroid_logs\\<game>_d3d9.log ...),
    // because a Windows game has no console. Copy new lines into the session log.
    private static volatile File currentSession = null;

    // the two stores that make the next start faster
    public static void noteStores(File rootDir) {
        try {
            File box64 = new File(rootDir, "home/xuser/.cache/box64");
            File textures = new File(rootDir.getParentFile().getParentFile(), "cache/vortek");
            note("stores: Box64 translations " + (folderSize(box64) >> 20) + " MB (" + box64.getPath() + "), "
                + "decoded textures " + (folderSize(textures) >> 20) + " MB");
            // which programs have saved translations (biggest first)
            File[] files = box64.listFiles();
            if (files != null && files.length > 0) {
                java.util.Arrays.sort(files, (a, b) -> Long.compare(b.length(), a.length()));
                StringBuilder list = new StringBuilder("Box64 saved files:");
                for (int i = 0; i < Math.min(12, files.length); i++)
                    list.append("\n      ").append(files[i].getName()).append("  ").append(Math.max(1, files[i].length() >> 10)).append(" KB");
                if (files.length > 12) list.append("\n      ... and ").append(files.length - 12).append(" more");
                note(list.toString());
            }
        }
        catch (Throwable e) {}
    }

    private static long folderSize(File dir) {
        long size = 0;
        File[] files = dir.listFiles();
        if (files == null) return 0;
        for (File f : files) size += f.isDirectory() ? folderSize(f) : f.length();
        return size;
    }

    // a Windroid line in the running game's log (Turbo memory, ...)
    public static void note(String text) {
        File session = currentSession;
        if (session == null) return;
        try (BufferedWriter writer = new BufferedWriter(new FileWriter(session, true))) {
            writer.write("[" + DateFormat.format("HH:mm:ss", System.currentTimeMillis()) + "] windroid: " + text + "\n");
        }
        catch (IOException e) {}
    }

    private static void watchDxvkLogs(final File session, final File dir) {
        dir.mkdirs();
        File[] old = dir.listFiles();
        if (old != null) for (File f : old) f.delete();
        Thread thread = new Thread(() -> {
            java.util.HashMap<String, Integer> done = new java.util.HashMap<>();
            long end = System.currentTimeMillis() + 3 * 60 * 60 * 1000L;
            while (currentSession == session && System.currentTimeMillis() < end) {
                try {
                    Thread.sleep(2000);
                }
                catch (InterruptedException e) {
                    return;
                }
                File[] logs = dir.listFiles();
                if (logs == null) continue;
                for (File log : logs) {
                    if (!log.getName().endsWith(".log")) continue;
                    int skip = done.containsKey(log.getName()) ? done.get(log.getName()) : 0;
                    int count = 0;
                    StringBuilder sb = new StringBuilder();
                    try (BufferedReader reader = new BufferedReader(new FileReader(log))) {
                        String line;
                        while ((line = reader.readLine()) != null) {
                            if (count++ < skip || line.trim().isEmpty()) continue;
                            sb.append("[dxvk ").append(log.getName().replace(".log", "")).append("] ").append(line.trim()).append("\n");
                        }
                    }
                    catch (IOException e) {
                        continue;
                    }
                    done.put(log.getName(), count);
                    if (sb.length() == 0) continue;
                    synchronized (session) {
                        if (session.length() > MAX_SESSION_BYTES) continue;
                        try (BufferedWriter writer = new BufferedWriter(new FileWriter(session, true))) {
                            writer.write(sb.toString());
                        }
                        catch (IOException e) {}
                    }
                }
            }
        });
        thread.setDaemon(true);
        thread.start();
    }

    // which d3d8 / d3d9 / ddraw files the game will get: DXVK or Wine's own (WineD3D)
    private static String dllReport(Container container) {
        StringBuilder sb = new StringBuilder();
        File windows = new File(container.getRootDir(), ".wine/drive_c/windows");
        String[] dlls = {"d3d8.dll", "d3d9.dll", "d3d11.dll", "dxgi.dll", "ddraw.dll"};
        for (String folder : new String[]{"syswow64", "system32"}) {
            sb.append("DLL ").append(folder).append(":");
            for (String dll : dlls) sb.append(" ").append(dll.replace(".dll", "")).append("=").append(dllKind(new File(windows, folder + "/" + dll)));
            sb.append("\n");
        }
        String overrides = "";
        try (BufferedReader reader = new BufferedReader(new FileReader(new File(container.getRootDir(), ".wine/user.reg")))) {
            String line;
            boolean inOverrides = false;
            while ((line = reader.readLine()) != null) {
                if (line.startsWith("[")) inOverrides = line.startsWith("[Software\\\\Wine\\\\DllOverrides]");
                else if (inOverrides && (line.startsWith("\"d3d8\"") || line.startsWith("\"d3d9\"") || line.startsWith("\"ddraw\"")))
                    overrides += " " + line;
            }
        }
        catch (IOException e) {}
        sb.append("DLL overrides:").append(overrides.isEmpty() ? " (none)" : overrides).append("\n");
        return sb.toString();
    }

    private static String dllKind(File file) {
        if (!file.isFile()) return "missing";
        try {
            byte[] data = java.nio.file.Files.readAllBytes(file.toPath());
            String text = new String(data, java.nio.charset.StandardCharsets.ISO_8859_1);
            if (text.contains("Wine builtin DLL")) return "wine";
            if (text.toLowerCase(Locale.ENGLISH).contains("dxvk")) return "DXVK";
            return "other(" + (file.length() / 1024) + "KB)";
        }
        catch (Exception e) {
            return "?";
        }
    }

    // ------------------------------------------------------------- app crashes
    // "Windroid Gaming has stopped": the Java error is written as its own log
    // (always, even when Debug Logs is off, so it can be sent afterwards).
    public static void installCrashHandler(Context context) {
        final Context appContext = context.getApplicationContext();
        final Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        if (previous != null && previous.getClass().getName().contains("WindroidDebugLogs")) return;
        Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
            @Override
            public void uncaughtException(Thread thread, Throwable error) {
                try {
                    long now = System.currentTimeMillis();
                    File file = new File(getDir(appContext), DateFormat.format("yyyyMMdd-HHmmss", now) + "-crash.txt");
                    java.io.StringWriter trace = new java.io.StringWriter();
                    error.printStackTrace(new java.io.PrintWriter(trace));
                    try (BufferedWriter writer = new BufferedWriter(new FileWriter(file))) {
                        writer.write("Game: APP STOPPED (Windroid Gaming crash)\n");
                        writer.write("Time: " + DateFormat.format("yyyy-MM-dd HH:mm:ss", now) + "\n");
                        writer.write("Thread: " + thread.getName() + "\n");
                        writer.write("Android: " + android.os.Build.VERSION.RELEASE + " | Phone: " + android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL + "\n");
                        writer.write("----------------------------------------\n");
                        writer.write("CRASH " + trace.toString().replace("\t", "    ") + "\n");
                    }
                }
                catch (Throwable t) {}
                if (previous != null) previous.uncaughtException(thread, error);
            }
        });
    }

    // ------------------------------------------------------------- reading
    private static String readFile(File file) {
        StringBuilder sb = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new FileReader(file))) {
            String line;
            while ((line = reader.readLine()) != null) sb.append(line).append("\n");
        }
        catch (IOException e) {}
        return sb.toString();
    }

    private static String describe(File file) {
        String game = "?";
        String time = file.getName().replace(".txt", "");
        int errors = 0;
        boolean body = false;
        try (BufferedReader reader = new BufferedReader(new FileReader(file))) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (body) {
                    if (++errors >= 99999) break;
                }
                else if (line.startsWith("Game: ")) game = line.substring(6);
                else if (line.startsWith("Time: ")) time = line.substring(6);
                else if (line.startsWith("----")) body = true;
            }
        }
        catch (IOException e) {}
        String exe = findGameExe(file);
        if (exe != null && (game.equals("Desktop") || game.equals("?"))) game = "Desktop \u2192 " + exe;
        return time + "\n" + game + "  (" + errors + " errors)";
    }

    // Wine prints: init_peb starting L"D:\\...\\pes2013.exe" - take the last exe that is not a Wine tool
    private static String findGameExe(File file) {
        String exe = null;
        try (BufferedReader reader = new BufferedReader(new FileReader(file))) {
            String line;
            while ((line = reader.readLine()) != null) {
                int i = line.indexOf("init_peb starting");
                if (i < 0) continue;
                int end = line.toLowerCase(Locale.ENGLISH).indexOf(".exe", i);
                if (end < 0) continue;
                String path = line.substring(i, end + 4).replace("\\\\", "\\");
                int slash = Math.max(path.lastIndexOf('\\'), path.lastIndexOf('/'));
                String name = path.substring(slash + 1);
                if (!isWineTool(name)) exe = name;
            }
        }
        catch (IOException e) {}
        return exe;
    }

    private static boolean isWineTool(String name) {
        String n = name.toLowerCase(Locale.ENGLISH);
        String[] tools = {"explorer.exe", "winhandler.exe", "services.exe", "winedevice.exe", "plugplay.exe", "svchost.exe",
            "rpcss.exe", "conhost.exe", "start.exe", "wineboot.exe", "tabtip.exe", "rundll32.exe", "wfm.exe", "winemenubuilder.exe", "cmd.exe"};
        for (String tool : tools) if (n.equals(tool)) return true;
        return false;
    }

    // ------------------------------------------------------------- summary
    private static final String[][] CATEGORIES = {
        {"DXVK info (not errors)", "info:"},
        {"System (usually harmless)", "dll syswow64:", "dll system32:", "dll overrides:", "rpcss", "ole:", "nsi:", "shell:", "fixme:", "environ:init_peb", "wined3d_dll_init", "ntdll:", "winediag:", "explorer:", "setupapi",
            "libegl.so", "egl_init", "context_invalidate_state", "state_undefined", "forcing serialization", "device_notify_proc", "rpc handle", "apartment not initialised", "xio:", "context_dump_fbo_attachment", "glclientwaitsync"},
        {"Missing files / DLLs", "not found", "cannot open shared object", "could not load", "failed to load", "no such file", "import_dll", "missing", "unable to load"},
        {"Graphics (DirectX / OpenGL / Vulkan)", "d3d", "opengl", "egl", "vulkan", "dxvk", "glsl", "shader", "vortek", "gladio", "ddraw", "x11drv", "gl_", "wgl"},
        {"Audio", "dsound", "alsa", "pulse", "xaudio", "mmdevapi", "winmm", "openal", "audio", "xact"},
        {"Controller / input", "dinput", "xinput", "joystick", "hid", "gamepad"},
    };

    private static int category(String line) {
        String lower = line.toLowerCase(Locale.ENGLISH);
        for (int c = 0; c < CATEGORIES.length; c++) {
            for (int k = 1; k < CATEGORIES[c].length; k++) if (lower.contains(CATEGORIES[c][k])) return c;
        }
        return CATEGORIES.length;   // other
    }

    // known problems -> what to try
    private static String hints(String content) {
        String lower = content.toLowerCase(Locale.ENGLISH);
        StringBuilder sb = new StringBuilder();
        if (lower.contains("unhandled page fault") && lower.contains("disabling 3d support") && !lower.contains("[dxvk"))
            sb.append("\u2192 The game crashed before using DirectX 8/9 - probably an old DirectDraw (2D) game.\n   Try DX Wrapper = WineD3D (old 3D games) or CNC DDraw (old 2D games) for this computer.\n");
        if (java.util.regex.Pattern.compile("init_peb starting .*\\\\0[0-9a-f]{3}").matcher(lower).find())
            sb.append("\u2192 The game folder has Arabic (non-English) letters. Old games can't read such folders\n   and close at start. Rename the folders with English letters (e.g. D:\\Games\\GTA).\n");
        if (lower.contains("app stopped"))
            sb.append("\u2192 Windroid Gaming itself crashed (not the game). Copy this log and send it to the developer.\n");
        if (lower.contains("dll syswow64:") && lower.contains("dx: dxvk") && lower.contains("d3d9=wine"))
            sb.append("\u2192 DXVK is selected but d3d9.dll in syswow64 is still Wine's file - DXVK was not installed into the computer.\n");
        if (lower.contains("dx: dxvk") && lower.contains("using the opengl renderer"))
            sb.append("\u2192 DXVK is selected, but the game used WineD3D (OpenGL) instead.\n   Check the game folder for its own d3d8.dll / d3d9.dll / ddraw.dll and rename them,\n   or the phone's Vulkan could not start DXVK.\n");
        if (lower.contains("glvertexattribdivisor"))
            sb.append("\u2192 The OpenGL path can't draw this game (instancing is missing). Use DX Wrapper: DXVK.\n");
        if (lower.contains("holding back buffer"))
            sb.append("\u2192 The game tried to change the screen size / go full screen and got stuck.\n   Run the game's settings tool and choose Windowed + 800x600,\n   or set the container Screen Size to the game's resolution.\n");
        if (lower.matches("(?s).*init_peb starting l\"d:\\\\.*program files.*"))
            sb.append("\u2192 The game was started from drive D: (the download folder).\n   Install it with setup.exe first and run it from C:\\Program Files.\n");
        if (lower.contains("aac_decoder_create") || lower.contains("wg_transform_create: failed"))
            sb.append("\u2192 The game tried to play a video (MP4: H.264 / AAC sound) and this Wine can't play it.\n   Some games wait for the video forever. Find the game's video files (.mp4 / .usm / .wmv,\n   often in a folder named movie or video) and rename them (add .off at the end), so the game skips them.\n   Videos packed inside the game's data (PES: .cpk): Game settings > \uD83C\uDFAC Game videos: OFF.\n");
        if (lower.contains("vk_error_device_lost"))
            sb.append("\u2192 The graphics chip gave up (DEVICE LOST). Often the phone ran out of memory for the game's textures.\n   Close other apps, use a smaller Screen Size and the lowest texture quality in the game's settings.\n   The 'windroid: turbo' lines show how much RAM the game was using.\n");
        if (lower.contains("c0000005"))
            sb.append("\u2192 The game crashed (access violation). Try Box64 Preset: Stability or Compatibility.\n");
        if (lower.contains("is incomplete, driver bug"))
            sb.append("\u2192 Graphics driver problem (FBO). Try DX Wrapper DXVK, or WineD3D option Offscreen Rendering: backbuffer.\n");
        if (lower.contains("d3dx9") && (lower.contains("not found") || lower.contains("failed to load")))
            sb.append("\u2192 DirectX 9 files are missing. Set Direct3D to Native in Win Components.\n");
        if (lower.contains("xaudio") && (lower.contains("not found") || lower.contains("failed")))
            sb.append("\u2192 Sound files are missing. Set XAudio to Native in Win Components.\n");
        return sb.toString();
    }

    private static String summarize(File file, String content) {
        int[] counts = new int[CATEGORIES.length + 1];
        StringBuilder important = new StringBuilder();
        int importantCount = 0;
        boolean body = false;
        for (String line : content.split("\n")) {
            if (!body) {
                if (line.startsWith("----")) body = true;
                continue;
            }
            if (line.trim().isEmpty()) continue;
            int c = category(line);
            counts[c]++;
            if (c > 1 && importantCount < 40) {   // 0 = DXVK info, 1 = usually harmless
                important.append("\u2022 ").append(line).append("\n");
                importantCount++;
            }
        }
        StringBuilder sb = new StringBuilder();
        sb.append("=========== SUMMARY ===========\n");
        String exe = findGameExe(file);
        if (exe != null) sb.append("Game exe: ").append(exe).append("\n");
        for (int c = 0; c < CATEGORIES.length; c++) sb.append(CATEGORIES[c][0]).append(": ").append(counts[c]).append("\n");
        sb.append("Other: ").append(counts[CATEGORIES.length]).append("\n\n");
        String hints = hints(content);
        if (!hints.isEmpty()) sb.append("============ HINTS ============\n").append(hints).append("\n");
        sb.append("====== IMPORTANT ERRORS ======\n");
        sb.append(importantCount > 0 ? important.toString() : "(none - only usually harmless messages)\n");
        // where the game stopped: the last lines that are not DXVK info
        ArrayList<String> tail = new ArrayList<>();
        for (String line : content.split("\n")) {
            if (line.trim().isEmpty() || category(line) == 0) continue;
            tail.add(line);
            if (tail.size() > 25) tail.remove(0);
        }
        sb.append("\n====== LAST LINES (where it stopped) ======\n");
        for (String line : tail) sb.append(line).append("\n");
        sb.append("\n========== FULL LOG (DXVK info lines left out, Share = full file) ==========\n");
        return sb.toString();
    }

    // the log without the hundreds of DXVK "info:" lines (they are only device details)
    private static String compact(String log) {
        StringBuilder sb = new StringBuilder();
        boolean versionShown = false;
        for (String line : log.split("\n")) {
            if (category(line) == 0) {
                if (!versionShown && (line.contains("DXVK: v") || line.contains("DXVK-Sarek: v"))) {
                    sb.append(line).append("\n");
                    versionShown = true;
                }
                continue;
            }
            sb.append(line).append("\n");
        }
        return sb.toString();
    }

    // ------------------------------------------------------------- screens
    public static void show(final Activity activity) {
        final File[] sessions = getSessions(activity);
        if (sessions.length == 0) {
            new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
                .setTitle("Debug Logs")
                .setMessage("No logs yet.\n\nRun a game while \"Debug Logs\" is turned on in Settings, then come back here.")
                .setPositiveButton(android.R.string.ok, null)
                .show();
            return;
        }

        ArrayList<String> items = new ArrayList<>();
        for (File session : sessions) items.add(describe(session));

        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
            .setTitle("Debug Logs")
            .setItems(items.toArray(new String[0]), (dialog, which) -> showSession(activity, sessions[which]))
            .setNeutralButton("Delete All", (dialog, which) -> {
                for (File session : sessions) session.delete();
                AppUtils.showToast(activity, "All logs deleted");
            })
            .setPositiveButton(android.R.string.ok, null)
            .show();
    }

    // big logs (Box64 / thousands of lines) are read away from the screen
    // thread, only the start and the end, so the menu never freezes or crashes
    private static void showSession(final Activity activity, final File file) {
        AppUtils.showToast(activity, "Opening log...");
        new Thread(() -> {
            String log;
            try {
                log = readHeadTail(file);
            }
            catch (Throwable e) {
                log = "Game: ?\n----\n(could not read this log: " + e + ")\n";
            }
            String shown;
            try {
                // a phone can't show megabytes of text: summary + the last part of the log
                String body = compact(log);
                final int keep = 25000;
                if (body.length() > keep) body = "... (" + (body.length() - keep) / 1024 + " KB of earlier lines left out - Share = full file)\n" + body.substring(body.length() - keep);
                shown = summarize(file, log) + body;
            }
            catch (Throwable e) {
                shown = "(could not read this log: " + e + ")\nUse Share to send the whole file.";
            }
            final String text = shown;
            activity.runOnUiThread(() -> {
                try {
                    showSessionUi(activity, file, text);
                }
                catch (Throwable e) {
                    AppUtils.showToast(activity, "This log is too big to show - use Delete All, then play again");
                }
            });
        }, "WindroidLogReader").start();
    }

    // header (game, time, settings) + the last 300 KB; very long lines are cut
    private static String readHeadTail(File file) throws IOException {
        final int tailBytes = 120 * 1024;
        long length = file.length();
        StringBuilder sb = new StringBuilder();
        try (java.io.RandomAccessFile raf = new java.io.RandomAccessFile(file, "r")) {
            byte[] head = new byte[(int)Math.min(length, 16 * 1024)];
            raf.readFully(head);
            String headText = new String(head, java.nio.charset.StandardCharsets.UTF_8);
            if (length <= head.length + tailBytes) {
                byte[] all = new byte[(int)length];
                raf.seek(0);
                raf.readFully(all);
                headText = new String(all, java.nio.charset.StandardCharsets.UTF_8);
                appendCut(sb, headText);
                return sb.toString();
            }
            appendCut(sb, headText.substring(0, Math.max(0, headText.lastIndexOf('\n'))));
            sb.append("\n... (").append((length - head.length - tailBytes) / 1024).append(" KB in the middle left out - Share = full file)\n");
            byte[] tail = new byte[tailBytes];
            raf.seek(length - tailBytes);
            raf.readFully(tail);
            String tailText = new String(tail, java.nio.charset.StandardCharsets.UTF_8);
            appendCut(sb, tailText.substring(tailText.indexOf('\n') + 1));
        }
        return sb.toString();
    }

    private static void appendCut(StringBuilder sb, String text) {
        for (String line : text.split("\n")) sb.append(line.length() > 400 ? line.substring(0, 400) + " ..." : line).append("\n");
    }

    private static void showSessionUi(final Activity activity, final File file, final String content) {
        TextView textView = new TextView(activity);
        textView.setSaveEnabled(false);   // the text is not kept by Android when the app goes to the back
        textView.setText(content);
        textView.setTextColor(0xff202020);        // dark text: the dialog is white
        textView.setBackgroundColor(0xffffffff);
        textView.setTextSize(11);
        textView.setTypeface(Typeface.MONOSPACE);
        textView.setTextIsSelectable(true);
        int pad = (int)(12 * activity.getResources().getDisplayMetrics().density);
        textView.setPadding(pad, pad, pad, pad);
        ScrollView scrollView = new ScrollView(activity);
        scrollView.addView(textView);

        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
            .setTitle("Debug Logs")
            .setView(scrollView)
            .setPositiveButton("Copy", (dialog, which) -> {
                try {
                    ClipboardManager clipboard = (ClipboardManager)activity.getSystemService(Context.CLIPBOARD_SERVICE);
                    String text = content.length() > 90000 ? content.substring(0, 90000) + "\n... (cut - use Share for the full file)" : content;
                    clipboard.setPrimaryClip(ClipData.newPlainText("Windroid Gaming logs", text));
                    AppUtils.showToast(activity, "Copied");
                }
                catch (Throwable e) {
                    AppUtils.showToast(activity, "Too big to copy - use Share");
                }
            })
            .setNeutralButton("Share", (dialog, which) -> share(activity, file))
            .setNegativeButton("Delete", (dialog, which) -> {
                file.delete();
                AppUtils.showToast(activity, "Deleted");
            })
            .show();
    }

    private static void share(Activity activity, File file) {
        try {
            Uri uri = FileProvider.getUriForFile(activity, activity.getPackageName() + ".FileProvider", file);
            Intent intent = new Intent(Intent.ACTION_SEND);
            intent.setType("text/plain");
            intent.putExtra(Intent.EXTRA_STREAM, uri);
            intent.putExtra(Intent.EXTRA_SUBJECT, "Windroid Gaming - " + file.getName());
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            activity.startActivity(Intent.createChooser(intent, "Share Logs"));
        }
        catch (Exception e) {
            AppUtils.showToast(activity, "Unable to share: " + e.getMessage());
        }
    }
}
'''


def patch_debug_logs():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidDebugLogs.java"), "w", encoding="utf-8") as f:
        f.write(DEBUG_LOGS_JAVA)

    # side menu item (hidden until Debug Logs is on)
    edit(os.path.join(MAIN, "res", "menu", "main_menu.xml"), [(
        'android:id="@+id/menu_item_about" android:title="@string/about" />\n',
        'android:id="@+id/menu_item_about" android:title="@string/about" />\n'
        '        <item android:icon="@drawable/icon_debug" android:id="@+id/menu_item_windroid_debug_logs" '
        'android:title="Debug Logs" android:visible="false" />\n',
    )])
    edit(os.path.join(java, "MainActivity.java"), [
        ("    private SharedPreferences preferences;\n",
         "    private SharedPreferences preferences;\n"
         "    private MenuItem windroidDebugLogsMenuItem;\n"),
        ("        preferences = PreferenceManager.getDefaultSharedPreferences(this);\n",
         "        preferences = PreferenceManager.getDefaultSharedPreferences(this);\n"
         "        windroidDebugLogsMenuItem = ((NavigationView)findViewById(R.id.NavigationView)).getMenu().findItem(R.id.menu_item_windroid_debug_logs);\n"
         "        windroidSetDebugLogsMenuVisible(preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false));\n"
         "        com.winlator.core.WindroidDebugLogs.installCrashHandler(this);\n"),
        ("            case R.id.menu_item_about:\n",
         "            case R.id.menu_item_windroid_debug_logs:\n"
         "                com.winlator.core.WindroidDebugLogs.show(this);\n"
         "                break;\n"
         "            case R.id.menu_item_about:\n"),
        ("    public void showFragment(Fragment fragment) {\n",
         "    public void windroidSetDebugLogsMenuVisible(boolean visible) {\n"
         "        if (windroidDebugLogsMenuItem != null) windroidDebugLogsMenuItem.setVisible(visible);\n"
         "    }\n\n"
         "    public void showFragment(Fragment fragment) {\n"),
    ])

    # checkbox at the bottom of the Settings options
    edit(os.path.join(MAIN, "res", "layout", "settings_fragment.xml"), [(
        '                    <LinearLayout\n'
        '                        android:id="@+id/LLWineInstallation"\n',
        '                    <CheckBox\n'
        '                        android:id="@+id/CBWindroidDebugLogs"\n'
        '                        android:layout_width="match_parent"\n'
        '                        android:layout_height="wrap_content"\n'
        '                        android:layout_marginTop="8dp"\n'
        '                        android:text="Debug Logs (shows a bug menu with game errors)" />\n\n'
        '                    <LinearLayout\n'
        '                        android:id="@+id/LLWineInstallation"\n',
    )])
    edit(os.path.join(java, "SettingsFragment.java"), [
        ('        cbSaveLogsToFile.setChecked(preferences.getBoolean("save_logs_to_file", false));\n',
         '        cbSaveLogsToFile.setChecked(preferences.getBoolean("save_logs_to_file", false));\n'
         '        final CheckBox cbWindroidDebugLogs = view.findViewById(R.id.CBWindroidDebugLogs);\n'
         '        cbWindroidDebugLogs.setChecked(preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false));\n'),
        ('            editor.putBoolean("save_logs_to_file", cbSaveLogsToFile.isChecked());\n',
         '            editor.putBoolean("save_logs_to_file", cbSaveLogsToFile.isChecked());\n'
         '            editor.putBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, cbWindroidDebugLogs.isChecked());\n'
         '            if (getActivity() instanceof MainActivity) ((MainActivity)getActivity()).windroidSetDebugLogsMenuVisible(cbWindroidDebugLogs.isChecked());\n'),
    ])

    # record errors while a game runs (+ catch app crashes in the game screen too)
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("        super.onCreate(savedInstanceState);\n",
         "        super.onCreate(savedInstanceState);\n"
         "        com.winlator.core.WindroidDebugLogs.installCrashHandler(this);\n"),
        ("            if (shortcutPath != null && !shortcutPath.isEmpty()) shortcut = new Shortcut(container, new File(shortcutPath));\n",
         "            if (shortcutPath != null && !shortcutPath.isEmpty()) shortcut = new Shortcut(container, new File(shortcutPath));\n"
         "            if (preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false)) {\n"
         "                String windroidGameName = shortcut != null ? shortcut.name : (getIntent().hasExtra(\"exec_path\") ? FileUtils.getName(getIntent().getStringExtra(\"exec_path\")) : \"Desktop\");\n"
         "                ProcessHelper.addDebugCallback(com.winlator.core.WindroidDebugLogs.startSession(this, windroidGameName, container));\n"
         "            }\n"),
        ('        envVars.put("WINEDEBUG", enableWineDebug && !wineDebugChannels.isEmpty() ? "+"+wineDebugChannels.replace(",", ",+") : "-all");\n',
         '        envVars.put("WINEDEBUG", enableWineDebug && !wineDebugChannels.isEmpty() ? "+"+wineDebugChannels.replace(",", ",+") : "-all");\n'
         '        if (!enableWineDebug && preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false)) envVars.put("WINEDEBUG", "err+all,fixme-all");\n'),
    ])
    log("debug logs: Settings checkbox + side menu bug item + app crash catcher")


# ---------------------------------------------------------------------
# 10) File manager choice (container settings, under Theme):
#     1 = Winlator file manager (wfm.exe)   2 = Windroid / Wine explorer
#     (the "My Computer" window like Win Linux Gaming)
# ---------------------------------------------------------------------
def patch_file_manager():
    # One file manager only: Winlator's own (wfm). The computer now starts
    # with the Windroid desktop (windesk.exe), so closing the file manager
    # leaves the computer running (it used to close the whole computer).
    java = os.path.join(MAIN, "java", "com", "winlator")
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        '        if (cmdArgs.isEmpty()) cmdArgs = "/dir C:\\\\windows \\"wfm.exe\\"";\n',
        '        com.winlator.core.WindroidDesktop.markDesktopStart(false);\n'
        '        if (cmdArgs.isEmpty()) {\n'
        '            boolean windroidDesk = container != null && new File(container.getRootDir(), ".wine/drive_c/windows/windesk.exe").isFile();\n'
        '            com.winlator.core.WindroidDesktop.markDesktopStart(windroidDesk);\n'
        '            cmdArgs = windroidDesk ? "/dir C:\\\\windows \\"windesk.exe\\"" : "/dir C:\\\\windows \\"wfm.exe\\"";\n'
        '        }\n',
    )])
    # "Starting up..." stays until the Windroid desktop is drawn (no flash of
    # Wine's own desktop with the icons in a row)
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        "                if (!winStarted[0] && !window.getClassName().isEmpty() && window.getHeight() > 1) {\n",
        "                if (!winStarted[0] && !window.getClassName().isEmpty() && window.getHeight() > 1 && com.winlator.core.WindroidDesktop.isStartWindow(window.getClassName())) {\n"
        "                    com.winlator.core.WindroidDesktop.removeCover();\n",
    ), (
        "        rootView.addView(xServerView);\n",
        "        rootView.addView(xServerView);\n"
        "        com.winlator.core.WindroidDesktop.addCover(this, rootView, shortcut == null && !getIntent().hasExtra(\"exec_path\") && !getIntent().getBooleanExtra(\"generate_wineprefix\", false));\n",
    ), (
        "        preloaderDialog.show(R.string.starting_up);\n",
        "        preloaderDialog.show(R.string.starting_up);\n"
        "        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {\n"
        "            if (com.winlator.core.WindroidDesktop.isWaiting()) { preloaderDialog.close(); com.winlator.core.WindroidDesktop.removeCover(); }\n"
        "        }, 45000);\n",
    )])
    log("computer starts with the Windroid desktop (closing the file manager keeps it running)")


# ---------------------------------------------------------------------
# 11) XP taskbar (Win Linux Gaming look) drawn with Android over Wine's
#     taskbar when the container theme is "XP Style": blue bar, open
#     programs, clock, green Start joined to the bar on the right.
# ---------------------------------------------------------------------
TASKBAR_JAVA = r'''package com.winlator.core;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.text.format.DateFormat;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.winlator.container.Container;
import com.winlator.winhandler.OnGetProcessInfoListener;
import com.winlator.winhandler.ProcessInfo;
import com.winlator.winhandler.WinHandler;
import com.winlator.xserver.Pointer;
import com.winlator.xserver.XServer;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

// =====================================================================
//  Windroid Gaming - XP taskbar (the Win Linux Gaming look)
//  An Android bar drawn over Wine's own taskbar:
//    blue bar | open programs | clock | green "Start" joined to the bar
//  Start clicks Wine's real Start button, so the real Start menu opens.
//  The small arrow hides the bar (for full-screen games) and brings it back.
// =====================================================================
public class WindroidTaskbar implements OnGetProcessInfoListener {
    private static final int BLUE_TOP = 0xff3a7bf0;
    private static final int BLUE_BOTTOM = 0xff1f4fc8;
    private static final int GREEN_TOP = 0xff4caf50;
    private static final int GREEN_BOTTOM = 0xff2e7d32;
    private static final int WINE_TASKBAR_HEIGHT = 28;   // Wine's taskbar height in X pixels (covered with a margin)
    private static final List<String> SYSTEM_PROCESSES = Arrays.asList(
        "explorer.exe", "winhandler.exe", "services.exe", "winedevice.exe", "plugplay.exe", "svchost.exe",
        "rpcss.exe", "conhost.exe", "start.exe", "wineboot.exe", "tabtip.exe", "rundll32.exe", "mscorsvw.exe",
        "winemenubuilder.exe", "wineserver", "cmd.exe", "rundll.exe", "steam.exe", "steamwebhelper.exe", "winedbg.exe",
        "windesk.exe");

    private final Activity activity;
    private final XServer xServer;
    private final WinHandler winHandler;
    private final LinearLayout bar;
    private final LinearLayout programs;
    private final TextView clock;
    private final TextView showTab;
    private final Container container;
    private final ArrayList<String> collected = new ArrayList<>();
    private boolean visible;

    public static void attach(Activity activity, FrameLayout rootView, XServer xServer, WinHandler winHandler, boolean showAtStart, Container container) {
        new WindroidTaskbar(activity, rootView, xServer, winHandler, showAtStart, container);
    }

    private WindroidTaskbar(Activity activity, FrameLayout rootView, XServer xServer, WinHandler winHandler, boolean showAtStart, Container container) {
        this.activity = activity;
        this.container = container;
        this.xServer = xServer;
        this.winHandler = winHandler;
        float density = activity.getResources().getDisplayMetrics().density;

        bar = new LinearLayout(activity);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{BLUE_TOP, BLUE_BOTTOM}));
        bar.setClickable(true);   // touches on the bar don't reach the game

        // hide arrow (left)
        TextView hide = makeText("▾", 16, Color.WHITE);
        hide.setPadding(dp(10, density), 0, dp(10, density), 0);
        hide.setOnClickListener((v) -> setVisible(false));
        bar.addView(hide, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));

        // quick exit (red X, next to the hide arrow): closes the game/computer at once
        // (the game's Box64 translations are saved first when their store is on)
        TextView quit = makeText("\u2715", 15, Color.WHITE);
        quit.setPadding(dp(10, density), 0, dp(10, density), 0);
        quit.setBackgroundColor(0xFFC62828);
        quit.setOnClickListener((v) -> {
            try {
                activity.getClass().getMethod("windroidQuickExit").invoke(activity);
            }
            catch (Throwable e) {
                activity.finish();
            }
        });
        bar.addView(quit, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));

        // open programs (middle, scrolls if many)
        HorizontalScrollView scroll = new HorizontalScrollView(activity);
        scroll.setHorizontalScrollBarEnabled(false);
        programs = new LinearLayout(activity);
        programs.setOrientation(LinearLayout.HORIZONTAL);
        programs.setGravity(Gravity.CENTER_VERTICAL);
        scroll.addView(programs, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.MATCH_PARENT));
        bar.addView(scroll, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1));

        // clock
        clock = makeText("", 12, Color.WHITE);
        clock.setPadding(dp(10, density), 0, dp(10, density), 0);
        clock.setBackgroundColor(0x33000000);
        bar.addView(clock, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));

        // green Start, joined to the bar, on the right
        TextView start = makeText("Start", 14, Color.WHITE);
        start.setTypeface(Typeface.DEFAULT_BOLD, Typeface.BOLD_ITALIC);
        start.setPadding(dp(18, density), 0, dp(14, density), 0);
        GradientDrawable green = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{GREEN_TOP, GREEN_BOTTOM});
        float r = dp(14, density);
        green.setCornerRadii(new float[]{r, r, 0, 0, 0, 0, r, r});   // round on the left side only
        start.setBackground(green);
        start.setOnClickListener((v) -> clickWineStart());
        bar.addView(start, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT));

        // small tab to bring the bar back
        showTab = makeText("▴", 16, Color.WHITE);
        GradientDrawable tabBg = new GradientDrawable();
        tabBg.setColor(0xaa1f4fc8);
        tabBg.setCornerRadii(new float[]{dp(8, density), dp(8, density), dp(8, density), dp(8, density), 0, 0, 0, 0});
        showTab.setBackground(tabBg);
        showTab.setPadding(dp(14, density), dp(2, density), dp(14, density), dp(2, density));
        showTab.setOnClickListener((v) -> setVisible(true));

        // the bar sits exactly under the Windows screen (e.g. 800x600), not the whole phone width
        FrameLayout.LayoutParams barParams = new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, dp(30, density), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        rootView.addView(bar, barParams);
        FrameLayout.LayoutParams tabParams = new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.LEFT);
        rootView.addView(showTab, tabParams);

        rootView.addOnLayoutChangeListener((v, l, t, rr, b, ol, ot, or, ob) -> fitToScreen(rootView, density));
        rootView.post(() -> fitToScreen(rootView, density));

        setVisible(showAtStart);
        tick();
    }

    // ------------------------------------------------------------- helpers
    private static int dp(int value, float density) {
        return Math.round(value * density);
    }

    private void fitToScreen(View rootView, float density) {
        if (rootView.getWidth() <= 0 || rootView.getHeight() <= 0) return;
        float scale = scale(rootView);
        int width = Math.round(xServer.screenInfo.width * scale);
        int height = Math.max(dp(30, density), Math.round(WINE_TASKBAR_HEIGHT * scale));
        int bottom = Math.max(0, (rootView.getHeight() - Math.round(xServer.screenInfo.height * scale)) / 2);
        int left = Math.max(0, (rootView.getWidth() - width) / 2);

        FrameLayout.LayoutParams barParams = (FrameLayout.LayoutParams)bar.getLayoutParams();
        if (barParams.width != width || barParams.height != height || barParams.bottomMargin != bottom) {
            barParams.width = width;
            barParams.height = height;
            barParams.bottomMargin = bottom;
            bar.setLayoutParams(barParams);
        }
        FrameLayout.LayoutParams tabParams = (FrameLayout.LayoutParams)showTab.getLayoutParams();
        if (tabParams.leftMargin != left || tabParams.bottomMargin != bottom) {
            tabParams.leftMargin = left;
            tabParams.bottomMargin = bottom;
            showTab.setLayoutParams(tabParams);
        }
    }

    private float scale(View rootView) {
        int w = rootView.getWidth(), h = rootView.getHeight();
        if (w <= 0 || h <= 0) {
            w = activity.getResources().getDisplayMetrics().widthPixels;
            h = activity.getResources().getDisplayMetrics().heightPixels;
        }
        return Math.min((float)w / xServer.screenInfo.width, (float)h / xServer.screenInfo.height);
    }

    private TextView makeText(String text, int sp, int color) {
        TextView tv = new TextView(activity);
        tv.setText(text);
        tv.setTextSize(sp);
        tv.setTextColor(color);
        tv.setGravity(Gravity.CENTER);
        tv.setSingleLine(true);
        return tv;
    }

    private void setVisible(boolean visible) {
        this.visible = visible;
        bar.setVisibility(visible ? View.VISIBLE : View.GONE);
        showTab.setVisibility(visible ? View.GONE : View.VISIBLE);
    }

    // Wine's real Start button is at the bottom-left of the X screen
    private void clickWineStart() {
        final int x = 24, y = xServer.screenInfo.height - 8;
        new Thread(() -> {
            try {
                xServer.injectPointerMove(x, y);
                Thread.sleep(30);
                xServer.injectPointerButtonPress(Pointer.Button.BUTTON_LEFT);
                Thread.sleep(60);
                xServer.injectPointerButtonRelease(Pointer.Button.BUTTON_LEFT);
            }
            catch (Exception e) {}
        }).start();
    }

    // ------------------------------------------------------------- clock + programs
    private void tick() {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        clock.setText(DateFormat.format("hh:mm a", System.currentTimeMillis()));
        // the Task Manager uses the same listener; only ask when it is free
        if (visible && (winHandler.getOnGetProcessInfoListener() == null || winHandler.getOnGetProcessInfoListener() == this)) {
            synchronized (collected) {
                collected.clear();
            }
            winHandler.setOnGetProcessInfoListener(this);
            winHandler.listProcesses();
        }
        bar.postDelayed(this::tick, 3000);
    }

    @Override
    public void onGetProcessInfo(int index, int count, ProcessInfo processInfo) {
        synchronized (collected) {
            if (processInfo != null) {
                String name = processInfo.name;
                if (name != null && !SYSTEM_PROCESSES.contains(name.toLowerCase(Locale.ENGLISH)) && !collected.contains(name)) collected.add(name);
            }
            if (index == count - 1 || count == 0) {
                final ArrayList<String> names = new ArrayList<>(collected);
                activity.runOnUiThread(() -> showPrograms(names));
                if (winHandler.getOnGetProcessInfoListener() == this) winHandler.setOnGetProcessInfoListener(null);
            }
        }
    }

    private void showPrograms(List<String> names) {
        programs.removeAllViews();
        float density = activity.getResources().getDisplayMetrics().density;
        for (final String name : names) {
            String label = name.toLowerCase(Locale.ENGLISH).endsWith(".exe") ? name.substring(0, name.length() - 4) : name;
            TextView item = makeText(label, 12, Color.WHITE);
            item.setEllipsize(TextUtils.TruncateAt.END);
            item.setMaxWidth(dp(140, density));
            item.setPadding(dp(10, density), 0, dp(10, density), 0);
            GradientDrawable bg = new GradientDrawable();
            bg.setColor(0x553a7bf0);
            bg.setStroke(Math.max(1, dp(1, density) / 2), 0x88ffffff);
            bg.setCornerRadius(dp(3, density));
            item.setBackground(bg);
            item.setOnClickListener((v) -> winHandler.bringToFront(name));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT);
            params.setMargins(dp(2, density), dp(3, density), dp(2, density), dp(3, density));
            programs.addView(item, params);
        }
    }
}
'''


def patch_taskbar():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidTaskbar.java"), "w", encoding="utf-8") as f:
        f.write(TASKBAR_JAVA)
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        "        if (MainActivity.DEBUG_MODE) rootView.addView(AppUtils.createDebugMsgTextView(this));\n",
        "        if (MainActivity.DEBUG_MODE) rootView.addView(AppUtils.createDebugMsgTextView(this));\n"
        "        if (container != null) {\n"
        "            com.winlator.core.WindroidTaskbar.attach(this, rootView, xServer, winHandler, shortcut == null && !getIntent().hasExtra(\"exec_path\"), container);\n"
        "        }\n",
    ), (
        "    private void exit() {\n",
        "    // taskbar quick exit\n"
        "    public void windroidQuickExit() {\n"
        "        com.winlator.core.WindroidTurbo.quickExit(this, this::exit);\n"
        "    }\n\n"
        "    private void exit() {\n",
    )])
    log("Windroid taskbar (all themes)")


# ---------------------------------------------------------------------
# 12) Real Windows desktop icons: Computer + Recycle Bin are Windows
#     shortcuts (.lnk) in the Desktop folder, so Wine's own desktop draws
#     them with Windows icons. Right-click in the file manager gets
#     "Send To > Desktop (create shortcut)".
# ---------------------------------------------------------------------
DESKTOP_JAVA = r'''package com.winlator.core;

import android.content.Context;

import com.winlator.container.Container;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

// =====================================================================
//  Windroid Gaming - the computer's Windows desktop
//  windesk.exe (from the app, see rebrand.py) is the computer's main
//  program: it draws the Desktop folder as a real Windows desktop (icons
//  in columns, drag to move, right click menu, Recycle Bin), so closing
//  the file manager no longer closes the computer.
//    Computer     -> Winlator's file manager (wfm)
//    Recycle Bin  -> windesk.exe /recyclebin
//  File manager right-click (3 quick taps):
//    Send To > Desktop, Recycle Bin > Move to Recycle Bin, Properties
// =====================================================================
public abstract class WindroidDesktop {
    private static volatile boolean waitForDesktop;
    private static volatile long startTime;

    public static void markDesktopStart(boolean desktop) {
        waitForDesktop = desktop;
        startTime = System.currentTimeMillis();
    }

    public static boolean isWaiting() {
        return waitForDesktop;
    }

    // a black cover over the X screen: Wine's own desktop (icons in a row)
    // is never seen, the Windroid desktop shows up first
    private static android.view.View cover;

    public static void addCover(android.app.Activity activity, android.widget.FrameLayout root, boolean computer) {
        if (!computer) return;
        cover = new android.view.View(activity);
        cover.setBackgroundColor(0xff000000);
        cover.setClickable(true);
        root.addView(cover, new android.widget.FrameLayout.LayoutParams(-1, -1));
        cover.postDelayed(WindroidDesktop::removeCover, 45000);
    }

    public static void removeCover() {
        final android.view.View v = cover;
        cover = null;
        if (v != null) v.post(() -> {
            if (v.getParent() instanceof android.view.ViewGroup) ((android.view.ViewGroup)v.getParent()).removeView(v);
        });
    }

    // the computer: hide "Starting up..." when windesk.exe is on screen (45 s at most)
    public static boolean isStartWindow(String className) {
        if (!waitForDesktop) return true;
        if ("windesk.exe".equalsIgnoreCase(className) || System.currentTimeMillis() - startTime > 45000) {
            waitForDesktop = false;
            return true;
        }
        return false;
    }

    private static final String SHELL32 = "%SystemRoot%\\system32\\shell32.dll";
    private static final int ICON_COMPUTER = -16;      // shell32 IDI_SHELL_MY_COMPUTER
    private static final int ICON_RECYCLE_BIN = -33;   // shell32 recycle bin (Wine)

    private static final String SEND_TO_SCRIPT =
        "' Windroid Gaming - Send To > Desktop\r\n" +
        "Set args = WScript.Arguments\r\n" +
        "If args.Count = 0 Then WScript.Quit\r\n" +
        "Set shell = CreateObject(\"WScript.Shell\")\r\n" +
        "Set fso = CreateObject(\"Scripting.FileSystemObject\")\r\n" +
        "target = args(0)\r\n" +
        "desktop = shell.SpecialFolders(\"Desktop\")\r\n" +
        "If LCase(fso.GetExtensionName(target)) = \"lnk\" Then\r\n" +
        "    fso.CopyFile target, desktop & \"\\\" & fso.GetFileName(target), True\r\n" +
        "    WScript.Quit\r\n" +
        "End If\r\n" +
        "Set link = shell.CreateShortcut(desktop & \"\\\" & fso.GetBaseName(target) & \".lnk\")\r\n" +
        "link.TargetPath = target\r\n" +
        "link.WorkingDirectory = fso.GetParentFolderName(target)\r\n" +
        "link.Save\r\n";

    public static void setup(Context context, Container container) {
        try {
            File desktopDir = new File(container.getUserDir(), "Desktop");
            if (!desktopDir.isDirectory()) desktopDir.mkdirs();
            File windowsDir = new File(container.getRootDir(), ".wine/drive_c/windows");

            // the Windroid desktop program (icons grid, drag, right click, Recycle Bin)
            try (java.io.InputStream in = context.getAssets().open("windroid/windesk.exe")) {
                ByteArrayOutputStream data = new ByteArrayOutputStream();
                byte[] buffer = new byte[16384];
                for (int n; (n = in.read(buffer)) > 0; ) data.write(buffer, 0, n);
                writeIfChanged(new File(windowsDir, "windesk.exe"), data.toByteArray());
            }
            catch (IOException e) {}

            writeIfChanged(new File(desktopDir, "Computer.lnk"),
                link("C:\\windows\\wfm.exe", "C:\\windows", "", ICON_COMPUTER));
            writeIfChanged(new File(desktopDir, "Recycle Bin.lnk"),
                link("C:\\windows\\windesk.exe", "C:\\windows", "/recyclebin", ICON_RECYCLE_BIN));

            writeIfChanged(new File(windowsDir, "windroid_sendto.vbs"), SEND_TO_SCRIPT.getBytes(StandardCharsets.US_ASCII));

            // file manager right click (3 quick taps): Send To / Recycle Bin / Properties
            File userRegFile = new File(container.getRootDir(), ".wine/user.reg");
            try (WineRegistryEditor registryEditor = new WineRegistryEditor(userRegFile)) {
                registryEditor.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Send To", "Desktop (create shortcut)",
                    "C:\\windows\\system32\\wscript.exe C:\\windows\\windroid_sendto.vbs \"%FILE%\"");
                registryEditor.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Recycle Bin", "Move to Recycle Bin",
                    "C:\\windows\\windesk.exe /recycle \"%FILE%\"");
                registryEditor.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Properties", "Show properties",
                    "C:\\windows\\windesk.exe /properties \"%FILE%\"");
            }
        }
        catch (Exception e) {}
    }

    private static void writeIfChanged(File file, byte[] data) throws IOException {
        if (file.isFile() && file.length() == data.length && Arrays.equals(FileUtils.read(file), data)) return;
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(data);
        }
    }

    // ------------------------------------------------------------- .lnk writer
    // Minimal Windows shortcut: header + LinkInfo (local path) + working dir,
    // arguments and icon location as Unicode strings.
    private static byte[] link(String target, String workingDir, String args, int iconIndex) {
        return link(target, workingDir, args, SHELL32, iconIndex);
    }

    public static byte[] link(String target, String workingDir, String args, String iconLocation, int iconIndex) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int flags = 0x02 | 0x10 | 0x40 | 0x80;   // link info, working dir, icon location, unicode
        if (!args.isEmpty()) flags |= 0x20;     // arguments

        // header (76 bytes)
        int32(out, 0x4C);
        out.write(new byte[]{0x01, 0x14, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, (byte)0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}, 0, 16);
        int32(out, flags);
        int32(out, 0x20);                        // file attributes: archive
        for (int i = 0; i < 6; i++) int32(out, 0); // creation / access / write time
        int32(out, 0);                           // file size
        int32(out, iconIndex);
        int32(out, 1);                           // SW_SHOWNORMAL
        int16(out, 0);                           // hotkey
        int16(out, 0);
        int32(out, 0);
        int32(out, 0);

        // LinkInfo
        byte[] path = target.getBytes(StandardCharsets.US_ASCII);
        int headerSize = 0x1C;
        int volumeSize = 0x11;
        int localPathOffset = headerSize + volumeSize;
        int suffixOffset = localPathOffset + path.length + 1;
        int totalSize = suffixOffset + 1;
        int32(out, totalSize);
        int32(out, headerSize);
        int32(out, 1);                           // VolumeIDAndLocalBasePath
        int32(out, headerSize);                  // volume id offset
        int32(out, localPathOffset);
        int32(out, 0);                           // no network path
        int32(out, suffixOffset);
        int32(out, volumeSize);                  // volume id
        int32(out, 3);                           // fixed drive
        int32(out, 0);                           // serial
        int32(out, 0x10);                        // label offset
        out.write(0);                            // empty label
        out.write(path, 0, path.length);
        out.write(0);
        out.write(0);                            // empty common path suffix

        string(out, workingDir);
        if (!args.isEmpty()) string(out, args);
        string(out, iconLocation);
        int32(out, 0);                           // terminal block
        return out.toByteArray();
    }

    private static void string(ByteArrayOutputStream out, String value) {
        int16(out, value.length());
        byte[] data = value.getBytes(StandardCharsets.UTF_16LE);
        out.write(data, 0, data.length);
    }

    private static void int16(ByteArrayOutputStream out, int value) {
        out.write(value & 0xff);
        out.write((value >> 8) & 0xff);
    }

    private static void int32(ByteArrayOutputStream out, int value) {
        int16(out, value & 0xffff);
        int16(out, (value >> 16) & 0xffff);
    }
}
'''


# windesk.exe: the C source is below (for anyone who wants to read or
# change it). The ready .exe is packed under it, so the GitHub build
# needs no extra tools. To rebuild it from the source instead, put
# WINDROID_BUILD_WINDESK=1 (needs gcc-mingw-w64-x86-64).
WINDESK_C = r'''/* =====================================================================
 *  Windroid Gaming - windesk.exe : the Windows desktop of the computer
 *
 *  Runs inside Wine as the computer's main program (instead of the file
 *  manager), so closing the file manager no longer closes the computer.
 *
 *    - icons of the Desktop folder in a grid, column by column (like Windows)
 *    - drag an icon to move it; positions are remembered
 *    - double click opens; right click (3 quick taps) shows a menu:
 *        icon : Open / Rename / Delete (to the Recycle Bin) / Properties
 *        empty: Refresh / Arrange icons / New folder / Recycle Bin / Properties
 *    - Recycle Bin: deleted things go to X:\$Recycle.Bin and can be restored
 *
 *  Command line:
 *    windesk.exe                     the desktop
 *    windesk.exe /recyclebin         open the Recycle Bin window
 *    windesk.exe /recycle "path"     move a file / folder to the Recycle Bin
 *    windesk.exe /properties "path"  show the properties of a file / folder
 *
 *  Build: x86_64-w64-mingw32-gcc -municode -mwindows -Os -s windesk.c -o windesk.exe
 *         -lshell32 -lole32 -luuid -lcomctl32 -lversion -lgdi32 -luser32 -ladvapi32
 *  Windroid Gaming - LGPL-2.1, same as Winlator.
 * ===================================================================== */
#define UNICODE
#define _UNICODE
#define COBJMACROS
#define _WIN32_IE 0x0600
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <commctrl.h>
#include <stdio.h>
#include <wchar.h>

#define DESK_CLASS  L"WindroidDesktop"
#define BIN_CLASS   L"WindroidRecycleBin"
#define WM_DESK_REFRESH (WM_APP + 1)
#define WM_DESK_OPENBIN (WM_APP + 2)
#define BIN_NAME    L"$Recycle.Bin"
#define BIN_INFO    L"windroid.ini"
#define MAX_ITEMS   400

enum { SP_NONE = 0, SP_BIN = 1, SP_COMPUTER = 2 };
enum { ID_OPEN = 100, ID_RENAME, ID_DELETE, ID_PROPS, ID_REFRESH, ID_ARRANGE, ID_NEWFOLDER, ID_BIN, ID_EMPTYBIN,
       ID_RESTORE = 200, ID_BINDELETE, ID_BINEMPTY, ID_BINCLOSE, ID_LIST };

typedef struct {
    WCHAR path[MAX_PATH];
    WCHAR name[MAX_PATH];      /* file name */
    WCHAR label[MAX_PATH];     /* shown name */
    HICON icon;
    int col, row, special;
    BOOL selected, isDir;
} Item;

static HINSTANCE hInst;
static HWND hDesk, hBin, hBinList, hRename;
static Item items[MAX_ITEMS];
static int itemCount;
static int cellW = 84, cellH = 80, cols = 1, rows = 1;
static HBITMAP wallpaper;
static int wallW, wallH;
static HFONT font;
static WCHAR userDesktop[MAX_PATH], commonDesktop[MAX_PATH], iniPath[MAX_PATH];
static DWORD lastSignature;
static BOOL binWasFull;
static int dragIdx = -1, renameIdx = -1;
static BOOL dragging;
static POINT dragStart, dragNow, dragOffset;
static WNDPROC editProc;

/* ------------------------------------------------------------------ helpers */
static void joinPath(WCHAR *out, const WCHAR *dir, const WCHAR *name) {
    size_t n = wcslen(dir);
    _snwprintf(out, MAX_PATH, (n && dir[n - 1] == L'\\') ? L"%s%s" : L"%s\\%s", dir, name);
    out[MAX_PATH - 1] = 0;
}

static const WCHAR *fileName(const WCHAR *path) {
    const WCHAR *s = wcsrchr(path, L'\\');
    return s ? s + 1 : path;
}

static BOOL endsWithI(const WCHAR *s, const WCHAR *suffix) {
    size_t a = wcslen(s), b = wcslen(suffix);
    return a >= b && _wcsicmp(s + a - b, suffix) == 0;
}

static BOOL isDir(const WCHAR *path) {
    DWORD a = GetFileAttributesW(path);
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}

static BOOL exists(const WCHAR *path) {
    return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES;
}

static void formatSize(ULONGLONG size, WCHAR *out, int n) {
    if (size >= 1024ULL * 1024 * 1024) _snwprintf(out, n, L"%.2f GB (%llu bytes)", size / 1073741824.0, size);
    else if (size >= 1024 * 1024) _snwprintf(out, n, L"%.1f MB (%llu bytes)", size / 1048576.0, size);
    else if (size >= 1024) _snwprintf(out, n, L"%.1f KB (%llu bytes)", size / 1024.0, size);
    else _snwprintf(out, n, L"%llu bytes", size);
}

static void formatTime(const FILETIME *ft, WCHAR *out, int n) {
    FILETIME local; SYSTEMTIME st;
    FileTimeToLocalFileTime(ft, &local);
    FileTimeToSystemTime(&local, &st);
    _snwprintf(out, n, L"%04d-%02d-%02d  %02d:%02d", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute);
}

static void notifyDesktop(void) {
    HWND w = FindWindowW(DESK_CLASS, NULL);
    if (w) PostMessageW(w, WM_DESK_REFRESH, 0, 0);
}

/* delete for good (files and folders) */
static BOOL deleteForever(const WCHAR *path) {
    WCHAR from[MAX_PATH + 2];
    SHFILEOPSTRUCTW op;
    ZeroMemory(from, sizeof(from));
    wcsncpy(from, path, MAX_PATH);
    ZeroMemory(&op, sizeof(op));
    op.wFunc = FO_DELETE;
    op.pFrom = from;
    op.fFlags = FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI;
    return SHFileOperationW(&op) == 0 && !exists(path);
}

/* ------------------------------------------------------------------ recycle bin */
static BOOL binDirOn(WCHAR drive, WCHAR *out) {
    _snwprintf(out, MAX_PATH, L"%c:\\%s", drive, BIN_NAME);
    if (!isDir(out) && !CreateDirectoryW(out, NULL)) return FALSE;
    SetFileAttributesW(out, FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_DIRECTORY);
    return TRUE;
}

/* move a file or folder into the Recycle Bin of its own drive (or C:) */
static BOOL recycle(const WCHAR *path) {
    WCHAR full[MAX_PATH], bin[MAX_PATH], stored[MAX_PATH], dest[MAX_PATH], info[MAX_PATH], when[64];
    WCHAR drives[2] = {0, L'C'};
    SYSTEMTIME st;
    int i;
    if (!GetFullPathNameW(path, MAX_PATH, full, NULL)) return FALSE;
    if (!exists(full)) return FALSE;
    drives[0] = towupper(full[0]);
    GetLocalTime(&st);
    _snwprintf(when, 64, L"%04d-%02d-%02d %02d:%02d", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute);
    for (i = 0; i < 2; i++) {
        if (i == 1 && drives[0] == L'C') break;
        if (!binDirOn(drives[i], bin)) continue;
        _snwprintf(stored, MAX_PATH, L"%08lX%04X_%s", (unsigned long)GetTickCount(), (unsigned)(GetCurrentProcessId() & 0xffff), fileName(full));
        joinPath(dest, bin, stored);
        if (MoveFileExW(full, dest, MOVEFILE_COPY_ALLOWED)) {
            joinPath(info, bin, BIN_INFO);
            WritePrivateProfileStringW(stored, L"Origin", full, info);
            WritePrivateProfileStringW(stored, L"Deleted", when, info);
            SetFileAttributesW(info, FILE_ATTRIBUTE_HIDDEN);
            return TRUE;
        }
    }
    return FALSE;
}

typedef struct { WCHAR stored[MAX_PATH], origin[MAX_PATH], deleted[64]; } BinEntry;

static int listBin(BinEntry *out, int max) {
    DWORD mask = GetLogicalDrives();
    int n = 0, d;
    for (d = 0; d < 26 && n < max; d++) {
        WCHAR bin[MAX_PATH], pattern[MAX_PATH], info[MAX_PATH];
        WIN32_FIND_DATAW fd;
        HANDLE h;
        if (!(mask & (1u << d))) continue;
        if (d == 25) continue;                       /* Z: is the Linux root */
        _snwprintf(bin, MAX_PATH, L"%c:\\%s", L'A' + d, BIN_NAME);
        if (!isDir(bin)) continue;
        joinPath(info, bin, BIN_INFO);
        joinPath(pattern, bin, L"*");
        h = FindFirstFileW(pattern, &fd);
        if (h == INVALID_HANDLE_VALUE) continue;
        do {
            if (!wcscmp(fd.cFileName, L".") || !wcscmp(fd.cFileName, L"..") ||
                !_wcsicmp(fd.cFileName, BIN_INFO) || !_wcsicmp(fd.cFileName, L"desktop.ini")) continue;
            joinPath(out[n].stored, bin, fd.cFileName);
            GetPrivateProfileStringW(fd.cFileName, L"Origin", L"", out[n].origin, MAX_PATH, info);
            GetPrivateProfileStringW(fd.cFileName, L"Deleted", L"", out[n].deleted, 64, info);
            n++;
        } while (n < max && FindNextFileW(h, &fd));
        FindClose(h);
    }
    return n;
}

static void forgetBinEntry(const WCHAR *stored) {
    WCHAR dir[MAX_PATH], info[MAX_PATH];
    wcsncpy(dir, stored, MAX_PATH);
    *(WCHAR *)fileName(dir) = 0;
    joinPath(info, dir, BIN_INFO);
    WritePrivateProfileStringW(fileName(stored), NULL, NULL, info);
}

static const WCHAR *shownName(const BinEntry *e) {
    const WCHAR *n = fileName(e->stored);
    const WCHAR *u = wcschr(n, L'_');
    if (e->origin[0]) return fileName(e->origin);
    return u ? u + 1 : n;
}

static BOOL restoreEntry(const BinEntry *e) {
    WCHAR target[MAX_PATH], parent[MAX_PATH];
    if (!e->origin[0]) return FALSE;
    wcsncpy(target, e->origin, MAX_PATH);
    wcsncpy(parent, e->origin, MAX_PATH);
    *(WCHAR *)fileName(parent) = 0;
    if (wcslen(parent) > 3) {
        parent[wcslen(parent) - 1] = 0;
        SHCreateDirectoryExW(NULL, parent, NULL);
    }
    if (exists(target)) {
        WCHAR base[MAX_PATH];
        int k;
        wcsncpy(base, e->origin, MAX_PATH);
        for (k = 2; k < 100 && exists(target); k++) _snwprintf(target, MAX_PATH, L"%s (%d)", base, k);
    }
    if (!MoveFileExW(e->stored, target, MOVEFILE_COPY_ALLOWED)) return FALSE;
    forgetBinEntry(e->stored);
    return TRUE;
}

static BOOL binIsFull(void) {
    BinEntry e[1];
    return listBin(e, 1) > 0;
}

/* ------------------------------------------------------------------ properties */
static void readVersionInfo(const WCHAR *exe, WCHAR *out, int n) {
    DWORD handle = 0, size = GetFileVersionInfoSizeW(exe, &handle);
    struct { WORD lang, cp; } *trans;
    UINT len;
    BYTE *data;
    static const WCHAR *keys[] = {L"FileDescription", L"ProductName", L"CompanyName", L"FileVersion"};
    static const WCHAR *names[] = {L"Description", L"Product", L"Company", L"Version"};
    int i;
    out[0] = 0;
    if (!size) return;
    data = (BYTE *)HeapAlloc(GetProcessHeap(), 0, size);
    if (!data) return;
    if (GetFileVersionInfoW(exe, 0, size, data) && VerQueryValueW(data, L"\\VarFileInfo\\Translation", (void **)&trans, &len) && len >= 4) {
        for (i = 0; i < 4; i++) {
            WCHAR q[128];
            WCHAR *value;
            _snwprintf(q, 128, L"\\StringFileInfo\\%04x%04x\\%s", trans->lang, trans->cp, keys[i]);
            if (VerQueryValueW(data, q, (void **)&value, &len) && len > 1) {
                size_t used = wcslen(out);
                _snwprintf(out + used, n - used, L"%s:\t%s\n", names[i], value);
            }
        }
    }
    HeapFree(GetProcessHeap(), 0, data);
}

/* 32/64-bit and the DirectX it uses (from the import table) */
static void readExeInfo(const WCHAR *exe, WCHAR *out, int n) {
    HANDLE f = CreateFileW(exe, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    DWORD got, peOff = 0, importRva = 0;
    WORD machine = 0, sections = 0, optSize = 0, magic = 0;
    BYTE hdr[4096];
    WCHAR gfx[256] = L"";
    out[0] = 0;
    if (f == INVALID_HANDLE_VALUE) return;
    if (ReadFile(f, hdr, sizeof(hdr), &got, NULL) && got > 0x40 && hdr[0] == 'M' && hdr[1] == 'Z') {
        peOff = *(DWORD *)(hdr + 0x3c);
        if (peOff + 0x100 < got && *(DWORD *)(hdr + peOff) == 0x4550) {
            DWORD opt;
            int s;
            machine = *(WORD *)(hdr + peOff + 4);
            sections = *(WORD *)(hdr + peOff + 6);
            optSize = *(WORD *)(hdr + peOff + 20);
            opt = peOff + 24;
            magic = *(WORD *)(hdr + opt);
            importRva = *(DWORD *)(hdr + opt + (magic == 0x20b ? 120 : 104));
            if (importRva && opt + optSize + sections * 40 <= got) {
                for (s = 0; s < sections; s++) {
                    BYTE *sh = hdr + opt + optSize + s * 40;
                    DWORD va = *(DWORD *)(sh + 12), vsize = *(DWORD *)(sh + 8), raw = *(DWORD *)(sh + 20), rsize = *(DWORD *)(sh + 16);
                    if (vsize < rsize) vsize = rsize;
                    if (importRva >= va && importRva < va + vsize) {
                        DWORD pos = raw + importRva - va;
                        int k;
                        for (k = 0; k < 64; k++, pos += 20) {
                            BYTE desc[20];
                            char name[64];
                            DWORD nameRva, namePos;
                            LARGE_INTEGER li;
                            li.QuadPart = pos;
                            SetFilePointerEx(f, li, NULL, FILE_BEGIN);
                            if (!ReadFile(f, desc, 20, &got, NULL) || got < 20) break;
                            nameRva = *(DWORD *)(desc + 12);
                            if (!nameRva) break;
                            namePos = raw + nameRva - va;
                            li.QuadPart = namePos;
                            SetFilePointerEx(f, li, NULL, FILE_BEGIN);
                            ZeroMemory(name, sizeof(name));
                            if (!ReadFile(f, name, 63, &got, NULL)) break;
                            _strlwr(name);
                            {
                                const char *dx = NULL;
                                if (!strcmp(name, "ddraw.dll")) dx = "DirectDraw (old 2D)";
                                else if (!strcmp(name, "d3d8.dll")) dx = "DirectX 8";
                                else if (!strcmp(name, "d3d9.dll")) dx = "DirectX 9";
                                else if (!strcmp(name, "d3d10.dll") || !strcmp(name, "d3d10_1.dll")) dx = "DirectX 10";
                                else if (!strcmp(name, "d3d11.dll")) dx = "DirectX 11";
                                else if (!strcmp(name, "d3d12.dll")) dx = "DirectX 12";
                                else if (!strcmp(name, "opengl32.dll")) dx = "OpenGL";
                                else if (!strcmp(name, "dinput8.dll") || !strcmp(name, "dinput.dll")) dx = "DirectInput";
                                if (dx) {
                                    size_t used = wcslen(gfx);
                                    _snwprintf(gfx + used, 256 - used, used ? L", %S" : L"%S", dx);
                                }
                            }
                        }
                        break;
                    }
                }
            }
        }
    }
    CloseHandle(f);
    if (machine) _snwprintf(out, n, L"Program:\t%s Windows program\n", machine == 0x8664 ? L"64-bit" : (machine == 0x14c ? L"32-bit" : L"other"));
    if (gfx[0]) {
        size_t used = wcslen(out);
        _snwprintf(out + used, n - used, L"Uses:\t%s\n", gfx);
    }
}

static ULONGLONG folderSize(const WCHAR *dir, int *files, int depth) {
    WCHAR pattern[MAX_PATH], sub[MAX_PATH];
    WIN32_FIND_DATAW fd;
    ULONGLONG total = 0;
    HANDLE h;
    if (depth > 12) return 0;
    joinPath(pattern, dir, L"*");
    h = FindFirstFileW(pattern, &fd);
    if (h == INVALID_HANDLE_VALUE) return 0;
    do {
        if (!wcscmp(fd.cFileName, L".") || !wcscmp(fd.cFileName, L"..")) continue;
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            joinPath(sub, dir, fd.cFileName);
            total += folderSize(sub, files, depth + 1);
        }
        else {
            total += ((ULONGLONG)fd.nFileSizeHigh << 32) | fd.nFileSizeLow;
            (*files)++;
        }
    } while (FindNextFileW(h, &fd) && *files < 200000);
    FindClose(h);
    return total;
}

static void systemProperties(HWND owner) {
    WCHAR text[1024], ram[64];
    MEMORYSTATUSEX mem;
    SYSTEM_INFO si;
    OSVERSIONINFOW ver;
    const char *(CDECL *wineVersion)(void) = NULL;
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (ntdll) wineVersion = (const char *(CDECL *)(void))GetProcAddress(ntdll, "wine_get_version");
    mem.dwLength = sizeof(mem);
    GlobalMemoryStatusEx(&mem);
    GetNativeSystemInfo(&si);
    ZeroMemory(&ver, sizeof(ver));
    ver.dwOSVersionInfoSize = sizeof(ver);
    GetVersionExW(&ver);
    formatSize(mem.ullTotalPhys, ram, 64);
    *wcschr(ram, L'(') = 0;
    _snwprintf(text, 1024,
        L"Windroid Gaming - Computer\n\n"
        L"Windows:\t%lu.%lu (build %lu)\n"
        L"Wine:\t%S\n"
        L"Processor:\t%lu cores\n"
        L"Memory:\t%s(%lu%% in use)\n"
        L"Screen:\t%d x %d\n",
        ver.dwMajorVersion, ver.dwMinorVersion, ver.dwBuildNumber,
        wineVersion ? wineVersion() : "-",
        si.dwNumberOfProcessors, ram, mem.dwMemoryLoad,
        GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
    MessageBoxW(owner, text, L"Properties - Computer", MB_OK | MB_ICONINFORMATION);
}

static void binProperties(HWND owner) {
    static BinEntry list[512];
    int n = listBin(list, 512), i, files = 0;
    ULONGLONG total = 0;
    WCHAR text[512], size[64];
    for (i = 0; i < n; i++) {
        WIN32_FILE_ATTRIBUTE_DATA a;
        if (isDir(list[i].stored)) total += folderSize(list[i].stored, &files, 0);
        else if (GetFileAttributesExW(list[i].stored, GetFileExInfoStandard, &a)) total += ((ULONGLONG)a.nFileSizeHigh << 32) | a.nFileSizeLow;
    }
    formatSize(total, size, 64);
    _snwprintf(text, 512, L"Recycle Bin\n\nItems:\t%d\nSize:\t%s\n\nDeleted things wait here until you empty the Recycle Bin.", n, size);
    MessageBoxW(owner, text, L"Properties - Recycle Bin", MB_OK | MB_ICONINFORMATION);
}

static void showProperties(HWND owner, const WCHAR *path) {
    static WCHAR text[4096];
    WCHAR target[MAX_PATH] = L"", args[MAX_PATH] = L"", workdir[MAX_PATH] = L"", line[600], extra[1024], location[MAX_PATH];
    WIN32_FILE_ATTRIBUTE_DATA a;
    const WCHAR *inspect = path;
    const WCHAR *type;
    BOOL shortcut = endsWithI(path, L".lnk");
    text[0] = 0;

    if (shortcut) {
        IShellLinkW *link;
        if (SUCCEEDED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&link))) {
            IPersistFile *file;
            if (SUCCEEDED(IShellLinkW_QueryInterface(link, &IID_IPersistFile, (void **)&file))) {
                if (SUCCEEDED(IPersistFile_Load(file, path, STGM_READ))) {
                    IShellLinkW_GetPath(link, target, MAX_PATH, NULL, 0);
                    IShellLinkW_GetArguments(link, args, MAX_PATH);
                    IShellLinkW_GetWorkingDirectory(link, workdir, MAX_PATH);
                }
                IPersistFile_Release(file);
            }
            IShellLinkW_Release(link);
        }
        if (!_wcsicmp(fileName(target), L"windesk.exe") && wcsstr(args, L"/recyclebin")) { binProperties(owner); return; }
        if (target[0]) inspect = target;
    }

    wcsncpy(location, path, MAX_PATH);
    *(WCHAR *)fileName(location) = 0;
    if (isDir(inspect)) type = L"Folder";
    else if (endsWithI(inspect, L".exe")) type = L"Application";
    else if (endsWithI(inspect, L".bat") || endsWithI(inspect, L".cmd")) type = L"Batch file";
    else type = L"File";

    _snwprintf(text, 4096, L"Name:\t%s\nType:\t%s%s\nLocation:\t%s\n", fileName(path), shortcut ? L"Shortcut to " : L"", type, location);
    if (shortcut) {
        _snwprintf(line, 600, L"Target:\t%s%s%s\n", target[0] ? target : L"(unknown)", args[0] ? L" " : L"", args);
        wcsncat(text, line, 4096 - wcslen(text) - 1);
        if (workdir[0]) {
            _snwprintf(line, 600, L"Start in:\t%s\n", workdir);
            wcsncat(text, line, 4096 - wcslen(text) - 1);
        }
        if (target[0] && !exists(target)) wcsncat(text, L"\n!  The target is missing (moved or renamed).\n", 4096 - wcslen(text) - 1);
    }
    if (GetFileAttributesExW(inspect, GetFileExInfoStandard, &a)) {
        WCHAR size[64], when[64];
        if (a.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            int files = 0;
            formatSize(folderSize(inspect, &files, 0), size, 64);
            _snwprintf(line, 600, L"Size:\t%s\nContains:\t%d files\n", size, files);
        }
        else {
            formatSize(((ULONGLONG)a.nFileSizeHigh << 32) | a.nFileSizeLow, size, 64);
            _snwprintf(line, 600, L"Size:\t%s\n", size);
        }
        wcsncat(text, line, 4096 - wcslen(text) - 1);
        formatTime(&a.ftLastWriteTime, when, 64);
        _snwprintf(line, 600, L"Modified:\t%s\n", when);
        wcsncat(text, line, 4096 - wcslen(text) - 1);
    }
    if (endsWithI(inspect, L".exe") || endsWithI(inspect, L".dll")) {
        wcsncat(text, L"\n", 4096 - wcslen(text) - 1);
        readExeInfo(inspect, extra, 1024);
        wcsncat(text, extra, 4096 - wcslen(text) - 1);
        readVersionInfo(inspect, extra, 1024);
        wcsncat(text, extra, 4096 - wcslen(text) - 1);
        {
            BOOL ascii = TRUE, dot = FALSE;
            const WCHAR *c;
            for (c = inspect; *c; c++) {
                if (*c > 127) ascii = FALSE;
                if (*c == L'\\' && c > inspect && (c[-1] == L'.' || c[-1] == L' ') && c[-2] != L'.' && c[-2] != L'\\') dot = TRUE;
            }
            if (!ascii) wcsncat(text, L"\n!  The path has non-English letters: old games can't start from such folders.\n", 4096 - wcslen(text) - 1);
            if (dot) wcsncat(text, L"\n!  A folder name ends with a dot or a space: Windows programs can't open it.\n", 4096 - wcslen(text) - 1);
        }
    }
    {
        WCHAR title[MAX_PATH + 16];
        _snwprintf(title, MAX_PATH + 16, L"Properties - %s", fileName(path));
        MessageBoxW(owner, text, title, MB_OK | MB_ICONINFORMATION);
    }
}

/* ------------------------------------------------------------------ desktop items */
static int cmpItems(const void *a, const void *b) {
    const Item *x = (const Item *)a, *y = (const Item *)b;
    if (x->special != y->special) {
        if (x->special == SP_COMPUTER) return -1;
        if (y->special == SP_COMPUTER) return 1;
        if (x->special == SP_BIN) return -1;
        if (y->special == SP_BIN) return 1;
    }
    if (x->isDir != y->isDir) return x->isDir ? -1 : 1;
    return _wcsicmp(x->label, y->label);
}

static void freeIcons(void) {
    int i;
    for (i = 0; i < itemCount; i++) if (items[i].icon) DestroyIcon(items[i].icon);
    itemCount = 0;
}

static HICON binIcon(BOOL full) {
    HICON icon = NULL;
    WCHAR shell32[MAX_PATH];
    GetSystemDirectoryW(shell32, MAX_PATH);
    wcsncat(shell32, L"\\shell32.dll", MAX_PATH - wcslen(shell32) - 1);
    ExtractIconExW(shell32, -33, &icon, NULL, 1);
    return icon;
}

/* a shortcut's own icon (icon location, else the target's icon) */
static HICON linkIcon(const WCHAR *path) {
    HICON icon = NULL;
    IShellLinkW *link;
    if (FAILED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, &IID_IShellLinkW, (void **)&link))) return NULL;
    {
        IPersistFile *file;
        if (SUCCEEDED(IShellLinkW_QueryInterface(link, &IID_IPersistFile, (void **)&file))) {
            if (SUCCEEDED(IPersistFile_Load(file, path, STGM_READ))) {
                WCHAR loc[MAX_PATH] = L"", expanded[MAX_PATH], target[MAX_PATH] = L"";
                int index = 0;
                IShellLinkW_GetIconLocation(link, loc, MAX_PATH, &index);
                if (loc[0]) {
                    ExpandEnvironmentStringsW(loc, expanded, MAX_PATH);
                    if (ExtractIconExW(expanded, index, &icon, NULL, 1) != 1 || !icon) icon = NULL;
                }
                if (!icon) {
                    IShellLinkW_GetPath(link, target, MAX_PATH, NULL, 0);
                    if (target[0]) {
                        SHFILEINFOW sfi;
                        if (SHGetFileInfoW(target, 0, &sfi, sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON)) icon = sfi.hIcon;
                    }
                }
            }
            IPersistFile_Release(file);
        }
    }
    IShellLinkW_Release(link);
    return icon;
}

static void addFolder(const WCHAR *dir) {
    WCHAR pattern[MAX_PATH];
    WIN32_FIND_DATAW fd;
    HANDLE h;
    if (!dir[0]) return;
    joinPath(pattern, dir, L"*");
    h = FindFirstFileW(pattern, &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        Item *it;
        SHFILEINFOW sfi;
        int i;
        BOOL dup = FALSE;
        if (!wcscmp(fd.cFileName, L".") || !wcscmp(fd.cFileName, L"..")) continue;
        if (fd.dwFileAttributes & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)) continue;
        if (!_wcsicmp(fd.cFileName, L"desktop.ini") || endsWithI(fd.cFileName, L".desktop")) continue;   /* .desktop = Winlator's own list */
        for (i = 0; i < itemCount; i++) if (!_wcsicmp(items[i].name, fd.cFileName)) dup = TRUE;
        if (dup || itemCount >= MAX_ITEMS) continue;
        it = &items[itemCount];
        ZeroMemory(it, sizeof(*it));
        joinPath(it->path, dir, fd.cFileName);
        wcsncpy(it->name, fd.cFileName, MAX_PATH);
        wcsncpy(it->label, fd.cFileName, MAX_PATH);
        it->isDir = (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
        if (endsWithI(it->label, L".lnk") || endsWithI(it->label, L".url")) it->label[wcslen(it->label) - 4] = 0;
        if (!_wcsicmp(fd.cFileName, L"Recycle Bin.lnk")) it->special = SP_BIN;
        else if (!_wcsicmp(fd.cFileName, L"Computer.lnk")) it->special = SP_COMPUTER;
        if (it->special == SP_BIN) it->icon = binIcon(binWasFull);
        if (!it->icon && endsWithI(it->name, L".lnk")) it->icon = linkIcon(it->path);
        if (!it->icon && SHGetFileInfoW(it->path, 0, &sfi, sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON)) it->icon = sfi.hIcon;
        if (!it->icon) it->icon = LoadIconW(NULL, (LPCWSTR)IDI_APPLICATION);
        it->col = it->row = -1;
        itemCount++;
    } while (FindNextFileW(h, &fd));
    FindClose(h);
}

static DWORD folderSignature(const WCHAR *dir) {
    WCHAR pattern[MAX_PATH];
    WIN32_FIND_DATAW fd;
    DWORD sig = 5381;
    HANDLE h;
    const WCHAR *c;
    if (!dir[0]) return 0;
    joinPath(pattern, dir, L"*");
    h = FindFirstFileW(pattern, &fd);
    if (h == INVALID_HANDLE_VALUE) return 1;
    do {
        for (c = fd.cFileName; *c; c++) sig = sig * 33 + *c;
        sig ^= fd.ftLastWriteTime.dwLowDateTime;
    } while (FindNextFileW(h, &fd));
    FindClose(h);
    return sig;
}

static DWORD signature(void) {
    return folderSignature(userDesktop) * 31 + folderSignature(commonDesktop) + (binIsFull() ? 7 : 0);
}

static void computeGrid(HWND hwnd) {
    RECT rc;
    GetClientRect(hwnd, &rc);
    if (rc.bottom <= 600) { cellW = 76; cellH = 72; }
    else { cellW = 92; cellH = 86; }
    cols = (rc.right - 8) / cellW; if (cols < 1) cols = 1;
    rows = (rc.bottom - 8) / cellH; if (rows < 1) rows = 1;
}

static void layout(BOOL useSaved) {
    static BOOL used[64][64];
    int i, c, r;
    ZeroMemory(used, sizeof(used));
    qsort(items, itemCount, sizeof(Item), cmpItems);
    for (i = 0; i < itemCount; i++) {
        WCHAR pos[32];
        items[i].col = items[i].row = -1;
        if (!useSaved) continue;
        GetPrivateProfileStringW(L"Positions", items[i].name, L"", pos, 32, iniPath);
        if (swscanf(pos, L"%d,%d", &c, &r) == 2 && c >= 0 && r >= 0 && c < cols && r < rows && c < 64 && r < 64 && !used[c][r]) {
            items[i].col = c; items[i].row = r; used[c][r] = TRUE;
        }
    }
    for (i = 0; i < itemCount; i++) {
        if (items[i].col >= 0) continue;
        for (c = 0; c < cols && c < 64 && items[i].col < 0; c++)
            for (r = 0; r < rows && r < 64; r++)
                if (!used[c][r]) { items[i].col = c; items[i].row = r; used[c][r] = TRUE; break; }
        if (items[i].col < 0) { items[i].col = cols - 1; items[i].row = rows - 1; }
    }
}

static void savePositions(void) {
    int i;
    WCHAR pos[32];
    WritePrivateProfileStringW(L"Positions", NULL, NULL, iniPath);
    for (i = 0; i < itemCount; i++) {
        _snwprintf(pos, 32, L"%d,%d", items[i].col, items[i].row);
        WritePrivateProfileStringW(L"Positions", items[i].name, pos, iniPath);
    }
}

static void loadWallpaper(void) {
    WCHAR path[MAX_PATH];
    DWORD size = sizeof(path), type;
    HKEY key;
    BITMAP bm;
    if (wallpaper) DeleteObject(wallpaper);
    wallpaper = NULL;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, L"Control Panel\\Desktop", 0, KEY_READ, &key) == ERROR_SUCCESS) {
        if (RegQueryValueExW(key, L"Wallpaper", NULL, &type, (BYTE *)path, &size) == ERROR_SUCCESS && type == REG_SZ && path[0])
            wallpaper = (HBITMAP)LoadImageW(NULL, path, IMAGE_BITMAP, 0, 0, LR_LOADFROMFILE | LR_CREATEDIBSECTION);
        RegCloseKey(key);
    }
    if (wallpaper && GetObjectW(wallpaper, sizeof(bm), &bm)) { wallW = bm.bmWidth; wallH = bm.bmHeight; }
}

static void refresh(BOOL reloadWallpaper) {
    WCHAR keep[MAX_PATH] = L"";
    int i;
    for (i = 0; i < itemCount; i++) if (items[i].selected) wcsncpy(keep, items[i].name, MAX_PATH);
    binWasFull = binIsFull();
    freeIcons();
    addFolder(userDesktop);
    addFolder(commonDesktop);
    computeGrid(hDesk);
    layout(TRUE);
    for (i = 0; i < itemCount; i++) items[i].selected = keep[0] && !_wcsicmp(items[i].name, keep);
    if (reloadWallpaper) loadWallpaper();
    lastSignature = signature();
    InvalidateRect(hDesk, NULL, FALSE);
}

static void cellRect(int col, int row, RECT *r) {
    r->left = 4 + col * cellW; r->top = 4 + row * cellH;
    r->right = r->left + cellW - 2; r->bottom = r->top + cellH - 2;
}

static int hitTest(int x, int y) {
    int i;
    for (i = 0; i < itemCount; i++) {
        RECT r;
        cellRect(items[i].col, items[i].row, &r);
        InflateRect(&r, -4, -2);
        if (x >= r.left && x < r.right && y >= r.top && y < r.bottom) return i;
    }
    return -1;
}

static int selectedIndex(void) {
    int i;
    for (i = 0; i < itemCount; i++) if (items[i].selected) return i;
    return -1;
}

static void selectOnly(int idx) {
    int i;
    for (i = 0; i < itemCount; i++) items[i].selected = (i == idx);
    InvalidateRect(hDesk, NULL, FALSE);
}

/* ------------------------------------------------------------------ painting */
static void drawItem(HDC dc, Item *it, int x, int y) {
    RECT text;
    int iconX = x + (cellW - 2 - 32) / 2, iconY = y + 6;
    SetRect(&text, x + 4, y + 42, x + cellW - 6, y + cellH - 4);
    if (it->selected) {
        /* Windows look: a see-through blue box on the icon, solid blue under the name */
        RECT label = text, iconBox = {iconX - 4, iconY - 4, iconX + 36, iconY + 36};
        HBRUSH brush = CreateSolidBrush(RGB(42, 75, 181));
        HDC tint = CreateCompatibleDC(dc);
        HBITMAP one = CreateCompatibleBitmap(dc, 1, 1), old = (HBITMAP)SelectObject(tint, one);
        BLENDFUNCTION blend = {AC_SRC_OVER, 0, 110, 0};
        RECT px = {0, 0, 1, 1};
        FillRect(tint, &px, brush);
        AlphaBlend(dc, iconBox.left, iconBox.top, 40, 40, tint, 0, 0, 1, 1, blend);
        SelectObject(tint, old);
        DeleteObject(one);
        DeleteDC(tint);
        DrawTextW(dc, it->label, -1, &label, DT_CENTER | DT_WORDBREAK | DT_END_ELLIPSIS | DT_EDITCONTROL | DT_NOPREFIX | DT_CALCRECT);
        label.left = x + 4 + ((x + cellW - 6) - (x + 4) - (label.right - label.left)) / 2 - 2;
        label.right = label.left + (label.right - label.left) + 4 + 2;
        if (label.bottom > text.bottom) label.bottom = text.bottom;
        FillRect(dc, &label, brush);
        DeleteObject(brush);
    }
    DrawIconEx(dc, iconX, iconY, it->icon, 32, 32, 0, NULL, DI_NORMAL);
    OffsetRect(&text, 1, 1);
    SetTextColor(dc, RGB(0, 0, 0));
    DrawTextW(dc, it->label, -1, &text, DT_CENTER | DT_WORDBREAK | DT_END_ELLIPSIS | DT_EDITCONTROL | DT_NOPREFIX);
    OffsetRect(&text, -1, -1);
    SetTextColor(dc, RGB(255, 255, 255));
    DrawTextW(dc, it->label, -1, &text, DT_CENTER | DT_WORDBREAK | DT_END_ELLIPSIS | DT_EDITCONTROL | DT_NOPREFIX);
}

static void paint(HWND hwnd) {
    PAINTSTRUCT ps;
    RECT rc;
    HDC dc = BeginPaint(hwnd, &ps), mem;
    HBITMAP buffer, oldBuffer;
    HFONT oldFont;
    int i;
    GetClientRect(hwnd, &rc);
    mem = CreateCompatibleDC(dc);
    buffer = CreateCompatibleBitmap(dc, rc.right, rc.bottom);
    oldBuffer = (HBITMAP)SelectObject(mem, buffer);
    if (wallpaper) {
        HDC wdc = CreateCompatibleDC(dc);
        HBITMAP old = (HBITMAP)SelectObject(wdc, wallpaper);
        SetStretchBltMode(mem, HALFTONE);
        StretchBlt(mem, 0, 0, rc.right, rc.bottom, wdc, 0, 0, wallW, wallH, SRCCOPY);
        SelectObject(wdc, old);
        DeleteDC(wdc);
    }
    else FillRect(mem, &rc, GetSysColorBrush(COLOR_DESKTOP));
    SetBkMode(mem, TRANSPARENT);
    oldFont = (HFONT)SelectObject(mem, font);
    for (i = 0; i < itemCount; i++) {
        RECT r;
        if (dragging && i == dragIdx) continue;
        cellRect(items[i].col, items[i].row, &r);
        drawItem(mem, &items[i], r.left, r.top);
    }
    if (dragging && dragIdx >= 0) drawItem(mem, &items[dragIdx], dragNow.x - dragOffset.x, dragNow.y - dragOffset.y);
    SelectObject(mem, oldFont);
    BitBlt(dc, 0, 0, rc.right, rc.bottom, mem, 0, 0, SRCCOPY);
    SelectObject(mem, oldBuffer);
    DeleteObject(buffer);
    DeleteDC(mem);
    EndPaint(hwnd, &ps);
}

/* ------------------------------------------------------------------ actions */
static void openBinWindow(void);

static void openItem(int idx) {
    Item *it;
    if (idx < 0) return;
    it = &items[idx];
    if (it->special == SP_BIN) { openBinWindow(); return; }
    if (it->isDir) {
        WCHAR args[MAX_PATH + 4];
        _snwprintf(args, MAX_PATH + 4, L"\"%s\"", it->path);
        ShellExecuteW(hDesk, NULL, L"C:\\windows\\wfm.exe", args, L"C:\\windows", SW_SHOWNORMAL);
        return;
    }
    {
        WCHAR dir[MAX_PATH];
        wcsncpy(dir, it->path, MAX_PATH);
        *(WCHAR *)fileName(dir) = 0;
        if ((INT_PTR)ShellExecuteW(hDesk, NULL, it->path, NULL, dir, SW_SHOWNORMAL) <= 32)
            MessageBoxW(hDesk, L"This item could not be opened. Its program may have been moved or deleted.", it->label, MB_OK | MB_ICONWARNING);
    }
}

static void deleteItem(int idx) {
    WCHAR msg[MAX_PATH + 64];
    if (idx < 0) return;
    if (items[idx].special) { MessageBoxW(hDesk, L"This icon is part of Windows and can't be deleted.", items[idx].label, MB_OK | MB_ICONINFORMATION); return; }
    _snwprintf(msg, MAX_PATH + 64, L"Move \"%s\" to the Recycle Bin?", items[idx].label);
    if (MessageBoxW(hDesk, msg, L"Delete", MB_YESNO | MB_ICONQUESTION) != IDYES) return;
    if (!recycle(items[idx].path)) {
        _snwprintf(msg, MAX_PATH + 64, L"\"%s\" can't go to the Recycle Bin. Delete it for good?", items[idx].label);
        if (MessageBoxW(hDesk, msg, L"Delete", MB_YESNO | MB_ICONWARNING) != IDYES) return;
        deleteForever(items[idx].path);
    }
    refresh(FALSE);
}

static LRESULT CALLBACK renameProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_KEYDOWN && (wp == VK_RETURN || wp == VK_ESCAPE)) {
        if (wp == VK_ESCAPE) renameIdx = -1;
        SetFocus(hDesk);
        return 0;
    }
    if (msg == WM_CHAR && (wp == L'\r' || wp == 27)) return 0;
    if (msg == WM_KILLFOCUS) {
        WCHAR name[MAX_PATH], newPath[MAX_PATH], dir[MAX_PATH];
        int idx = renameIdx;
        renameIdx = -1;
        GetWindowTextW(hwnd, name, MAX_PATH);
        if (idx >= 0 && idx < itemCount && name[0] && wcscmp(name, items[idx].label)) {
            if (wcspbrk(name, L"\\/:*?\"<>|")) MessageBoxW(hDesk, L"A name can't have any of these: \\ / : * ? \" < > |", L"Rename", MB_OK | MB_ICONWARNING);
            else {
                if (endsWithI(items[idx].name, L".lnk")) wcsncat(name, L".lnk", MAX_PATH - wcslen(name) - 1);
                else if (endsWithI(items[idx].name, L".url")) wcsncat(name, L".url", MAX_PATH - wcslen(name) - 1);
                wcsncpy(dir, items[idx].path, MAX_PATH);
                *(WCHAR *)fileName(dir) = 0;
                joinPath(newPath, dir, name);
                if (MoveFileW(items[idx].path, newPath)) {
                    WCHAR pos[32];
                    _snwprintf(pos, 32, L"%d,%d", items[idx].col, items[idx].row);
                    WritePrivateProfileStringW(L"Positions", name, pos, iniPath);
                }
                else MessageBoxW(hDesk, L"Could not rename (the name may be in use).", L"Rename", MB_OK | MB_ICONWARNING);
            }
        }
        PostMessageW(hwnd, WM_CLOSE, 0, 0);
        PostMessageW(hDesk, WM_DESK_REFRESH, 0, 0);
    }
    if (msg == WM_CLOSE) { DestroyWindow(hwnd); hRename = NULL; return 0; }
    return CallWindowProcW(editProc, hwnd, msg, wp, lp);
}

static void renameItem(int idx) {
    RECT r;
    if (idx < 0 || items[idx].special) return;
    if (hRename) DestroyWindow(hRename);
    cellRect(items[idx].col, items[idx].row, &r);
    renameIdx = idx;
    hRename = CreateWindowExW(0, L"EDIT", items[idx].label, WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL | ES_CENTER,
                              r.left - 10, r.top + 42, cellW + 18, 22, hDesk, NULL, hInst, NULL);
    SendMessageW(hRename, WM_SETFONT, (WPARAM)font, TRUE);
    editProc = (WNDPROC)SetWindowLongPtrW(hRename, GWLP_WNDPROC, (LONG_PTR)renameProc);
    SendMessageW(hRename, EM_SETSEL, 0, -1);
    SetFocus(hRename);
}

static void newFolder(void) {
    WCHAR path[MAX_PATH];
    int k, i;
    joinPath(path, userDesktop, L"New Folder");
    for (k = 2; exists(path) && k < 100; k++) {
        WCHAR name[64];
        _snwprintf(name, 64, L"New Folder (%d)", k);
        joinPath(path, userDesktop, name);
    }
    if (!CreateDirectoryW(path, NULL)) return;
    refresh(FALSE);
    for (i = 0; i < itemCount; i++) if (!_wcsicmp(items[i].path, path)) { selectOnly(i); renameItem(i); }
}

static void emptyBin(HWND owner) {
    static BinEntry list[1024];
    int n = listBin(list, 1024), i;
    if (!n) { MessageBoxW(owner, L"The Recycle Bin is empty.", L"Recycle Bin", MB_OK | MB_ICONINFORMATION); return; }
    {
        WCHAR msg[128];
        _snwprintf(msg, 128, L"Delete these %d items for good?", n);
        if (MessageBoxW(owner, msg, L"Empty Recycle Bin", MB_YESNO | MB_ICONWARNING) != IDYES) return;
    }
    for (i = 0; i < n; i++) if (deleteForever(list[i].stored)) forgetBinEntry(list[i].stored);
    notifyDesktop();
}

static void contextMenu(HWND hwnd, int x, int y) {
    HMENU menu = CreatePopupMenu();
    POINT pt = {x, y};
    int idx = hitTest(x, y), cmd;
    if (idx >= 0) {
        selectOnly(idx);
        AppendMenuW(menu, MF_STRING, ID_OPEN, L"Open");
        if (items[idx].special == SP_BIN) AppendMenuW(menu, MF_STRING | (binWasFull ? 0 : MF_GRAYED), ID_EMPTYBIN, L"Empty Recycle Bin");
        AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
        AppendMenuW(menu, MF_STRING | (items[idx].special ? MF_GRAYED : 0), ID_RENAME, L"Rename");
        AppendMenuW(menu, MF_STRING | (items[idx].special ? MF_GRAYED : 0), ID_DELETE, L"Delete");
        AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
        AppendMenuW(menu, MF_STRING, ID_PROPS, L"Properties");
        SetMenuDefaultItem(menu, ID_OPEN, FALSE);
    }
    else {
        selectOnly(-1);
        AppendMenuW(menu, MF_STRING, ID_REFRESH, L"Refresh");
        AppendMenuW(menu, MF_STRING, ID_ARRANGE, L"Arrange icons");
        AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
        AppendMenuW(menu, MF_STRING, ID_NEWFOLDER, L"New folder");
        AppendMenuW(menu, MF_STRING, ID_BIN, L"Recycle Bin");
        AppendMenuW(menu, MF_SEPARATOR, 0, NULL);
        AppendMenuW(menu, MF_STRING, ID_PROPS, L"Properties");
    }
    ClientToScreen(hwnd, &pt);
    SetForegroundWindow(hwnd);
    cmd = TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON, pt.x, pt.y, 0, hwnd, NULL);
    DestroyMenu(menu);
    switch (cmd) {
        case ID_OPEN: openItem(idx); break;
        case ID_RENAME: renameItem(idx); break;
        case ID_DELETE: deleteItem(idx); break;
        case ID_PROPS:
            if (idx < 0 || items[idx].special == SP_COMPUTER) systemProperties(hwnd);
            else if (items[idx].special == SP_BIN) binProperties(hwnd);
            else showProperties(hwnd, items[idx].path);
            break;
        case ID_REFRESH: refresh(TRUE); break;
        case ID_ARRANGE: computeGrid(hwnd); layout(FALSE); savePositions(); InvalidateRect(hwnd, NULL, FALSE); break;
        case ID_NEWFOLDER: newFolder(); break;
        case ID_BIN: openBinWindow(); break;
        case ID_EMPTYBIN: emptyBin(hwnd); refresh(FALSE); break;
    }
}

static void dropItem(int idx, int x, int y) {
    int c = (x - 4) / cellW, r = (y - 4) / cellH, i;
    if (c < 0) c = 0;
    if (r < 0) r = 0;
    if (c >= cols) c = cols - 1;
    if (r >= rows) r = rows - 1;
    for (i = 0; i < itemCount; i++) {
        if (i != idx && items[i].col == c && items[i].row == r) {   /* swap places */
            items[i].col = items[idx].col;
            items[i].row = items[idx].row;
        }
    }
    items[idx].col = c;
    items[idx].row = r;
    savePositions();
}

/* ------------------------------------------------------------------ desktop window */
static void placeDesktop(HWND hwnd) {
    RECT work, tray;
    HWND trayWnd = FindWindowW(L"Shell_TrayWnd", NULL);
    SetRect(&work, 0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
    if (trayWnd && IsWindowVisible(trayWnd) && GetWindowRect(trayWnd, &tray) && tray.top > work.top + 100 && tray.top < work.bottom)
        work.bottom = tray.top;
    {
        RECT now;
        GetWindowRect(hwnd, &now);
        if (!EqualRect(&now, &work))
            SetWindowPos(hwnd, HWND_BOTTOM, work.left, work.top, work.right - work.left, work.bottom - work.top, SWP_NOACTIVATE);
    }
}

static LRESULT CALLBACK deskProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case WM_CREATE:
            SetTimer(hwnd, 1, 2000, NULL);
            return 0;
        case WM_WINDOWPOSCHANGING: {
            WINDOWPOS *pos = (WINDOWPOS *)lp;
            if (!(pos->flags & SWP_NOZORDER)) pos->hwndInsertAfter = HWND_BOTTOM;
            return 0;
        }
        case WM_SIZE:
            if (itemCount) { computeGrid(hwnd); layout(TRUE); InvalidateRect(hwnd, NULL, FALSE); }
            return 0;
        case WM_DISPLAYCHANGE:
            placeDesktop(hwnd);
            refresh(TRUE);
            return 0;
        case WM_ERASEBKGND:
            return 1;
        case WM_PAINT:
            paint(hwnd);
            return 0;
        case WM_TIMER:
            placeDesktop(hwnd);
            if (!dragging && renameIdx < 0 && signature() != lastSignature) refresh(FALSE);
            return 0;
        case WM_DESK_REFRESH:
            if (renameIdx < 0) refresh(FALSE);
            return 0;
        case WM_DESK_OPENBIN:
            openBinWindow();
            return 0;
        case WM_LBUTTONDOWN: {
            int x = (short)LOWORD(lp), y = (short)HIWORD(lp), idx = hitTest(x, y);
            if (hRename) SetFocus(hwnd);
            SetFocus(hwnd);
            selectOnly(idx);
            dragIdx = idx;
            dragging = FALSE;
            dragStart.x = x; dragStart.y = y;
            if (idx >= 0) {
                RECT r;
                cellRect(items[idx].col, items[idx].row, &r);
                dragOffset.x = x - r.left; dragOffset.y = y - r.top;
                SetCapture(hwnd);
            }
            return 0;
        }
        case WM_MOUSEMOVE:
            if (dragIdx >= 0 && (wp & MK_LBUTTON)) {
                int x = (short)LOWORD(lp), y = (short)HIWORD(lp);
                if (!dragging && (abs(x - dragStart.x) > 6 || abs(y - dragStart.y) > 6)) dragging = TRUE;
                if (dragging) { dragNow.x = x; dragNow.y = y; InvalidateRect(hwnd, NULL, FALSE); }
            }
            return 0;
        case WM_LBUTTONUP:
            if (dragging && dragIdx >= 0) {
                int x = (short)LOWORD(lp) - dragOffset.x + cellW / 2, y = (short)HIWORD(lp) - dragOffset.y + cellH / 2;
                dropItem(dragIdx, x, y);
            }
            dragging = FALSE;
            dragIdx = -1;
            if (GetCapture() == hwnd) ReleaseCapture();
            InvalidateRect(hwnd, NULL, FALSE);
            return 0;
        case WM_LBUTTONDBLCLK:
            openItem(hitTest((short)LOWORD(lp), (short)HIWORD(lp)));
            return 0;
        case WM_RBUTTONUP:
            contextMenu(hwnd, (short)LOWORD(lp), (short)HIWORD(lp));
            return 0;
        case WM_KEYDOWN: {
            int idx = selectedIndex();
            if (wp == VK_DELETE) deleteItem(idx);
            else if (wp == VK_RETURN) openItem(idx);
            else if (wp == VK_F2) renameItem(idx);
            else if (wp == VK_F5) refresh(TRUE);
            return 0;
        }
        case WM_CLOSE:
            return 0;   /* the desktop stays (Winlator menu -> Exit closes the computer) */
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

/* ------------------------------------------------------------------ recycle bin window */
static BinEntry *binEntries;
static int binCount;

static void binFill(void) {
    int i;
    if (!binEntries) binEntries = (BinEntry *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(BinEntry) * 1024);
    if (!binEntries) return;
    binCount = listBin(binEntries, 1024);
    ListView_DeleteAllItems(hBinList);
    for (i = 0; i < binCount; i++) {
        LVITEMW li;
        WCHAR where[MAX_PATH];
        SHFILEINFOW sfi;
        ZeroMemory(&li, sizeof(li));
        li.mask = LVIF_TEXT | LVIF_PARAM | LVIF_IMAGE;
        li.iItem = i;
        li.pszText = (LPWSTR)shownName(&binEntries[i]);
        li.lParam = i;
        li.iImage = 0;
        if (SHGetFileInfoW(binEntries[i].stored, 0, &sfi, sizeof(sfi), SHGFI_SYSICONINDEX | SHGFI_SMALLICON)) li.iImage = sfi.iIcon;
        ListView_InsertItem(hBinList, &li);
        wcsncpy(where, binEntries[i].origin, MAX_PATH);
        *(WCHAR *)fileName(where) = 0;
        ListView_SetItemText(hBinList, i, 1, where[0] ? where : (LPWSTR)L"(unknown)");
        ListView_SetItemText(hBinList, i, 2, binEntries[i].deleted);
    }
    {
        WCHAR title[64];
        _snwprintf(title, 64, L"Recycle Bin - %d item%s", binCount, binCount == 1 ? L"" : L"s");
        SetWindowTextW(hBin, title);
    }
}

static void binAction(int action) {
    int i = -1, done = 0, failed = 0;
    if (action == ID_BINEMPTY) { emptyBin(hBin); binFill(); return; }
    if (ListView_GetSelectedCount(hBinList) == 0) {
        MessageBoxW(hBin, L"Select something first.", L"Recycle Bin", MB_OK | MB_ICONINFORMATION);
        return;
    }
    if (action == ID_BINDELETE && MessageBoxW(hBin, L"Delete the selected items for good?", L"Recycle Bin", MB_YESNO | MB_ICONWARNING) != IDYES) return;
    while ((i = ListView_GetNextItem(hBinList, i, LVNI_SELECTED)) >= 0) {
        BinEntry *e = &binEntries[i];
        BOOL ok = action == ID_RESTORE ? restoreEntry(e) : deleteForever(e->stored);
        if (ok && action == ID_BINDELETE) forgetBinEntry(e->stored);
        if (ok) done++; else failed++;
    }
    if (failed) MessageBoxW(hBin, action == ID_RESTORE ? L"Some items could not be restored (their old place is not there any more)." : L"Some items could not be deleted.", L"Recycle Bin", MB_OK | MB_ICONWARNING);
    binFill();
    notifyDesktop();
}

static LRESULT CALLBACK binProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
        case WM_CREATE: {
            static const WCHAR *labels[] = {L"Restore", L"Delete", L"Empty Recycle Bin", L"Close"};
            LVCOLUMNW col;
            HIMAGELIST small;
            int i;
            SHFILEINFOW sfi;
            hBinList = CreateWindowExW(WS_EX_CLIENTEDGE, WC_LISTVIEWW, L"", WS_CHILD | WS_VISIBLE | LVS_REPORT | LVS_SHOWSELALWAYS | LVS_SHAREIMAGELISTS,
                                       0, 0, 10, 10, hwnd, (HMENU)ID_LIST, hInst, NULL);
            ListView_SetExtendedListViewStyle(hBinList, LVS_EX_FULLROWSELECT);
            small = (HIMAGELIST)SHGetFileInfoW(L"C:\\", 0, &sfi, sizeof(sfi), SHGFI_SYSICONINDEX | SHGFI_SMALLICON);
            if (small) ListView_SetImageList(hBinList, small, LVSIL_SMALL);
            ZeroMemory(&col, sizeof(col));
            col.mask = LVCF_TEXT | LVCF_WIDTH;
            col.cx = 190; col.pszText = (LPWSTR)L"Name"; ListView_InsertColumn(hBinList, 0, &col);
            col.cx = 220; col.pszText = (LPWSTR)L"Original location"; ListView_InsertColumn(hBinList, 1, &col);
            col.cx = 120; col.pszText = (LPWSTR)L"Date deleted"; ListView_InsertColumn(hBinList, 2, &col);
            for (i = 0; i < 4; i++) {
                HWND b = CreateWindowExW(0, L"BUTTON", labels[i], WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON, 0, 0, 10, 10, hwnd, (HMENU)(INT_PTR)(ID_RESTORE + i), hInst, NULL);
                SendMessageW(b, WM_SETFONT, (WPARAM)font, TRUE);
            }
            SendMessageW(hBinList, WM_SETFONT, (WPARAM)font, TRUE);
            return 0;
        }
        case WM_SIZE: {
            int w = LOWORD(lp), h = HIWORD(lp), i, bw = 120;
            MoveWindow(hBinList, 6, 6, w - 12, h - 50, TRUE);
            for (i = 0; i < 4; i++) MoveWindow(GetDlgItem(hwnd, ID_RESTORE + i), 6 + i * (bw + 6), h - 38, bw, 30, TRUE);
            return 0;
        }
        case WM_COMMAND:
            if (LOWORD(wp) == ID_BINCLOSE) DestroyWindow(hwnd);
            else if (LOWORD(wp) >= ID_RESTORE && LOWORD(wp) <= ID_BINEMPTY) binAction(LOWORD(wp));
            return 0;
        case WM_DESTROY:
            hBin = NULL;
            if (!hDesk) PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

static void openBinWindow(void) {
    int w = 560, h = 360, sw = GetSystemMetrics(SM_CXSCREEN), sh = GetSystemMetrics(SM_CYSCREEN);
    if (hBin) { binFill(); SetForegroundWindow(hBin); return; }
    if (w > sw - 20) w = sw - 20;
    if (h > sh - 60) h = sh - 60;
    hBin = CreateWindowExW(WS_EX_APPWINDOW, BIN_CLASS, L"Recycle Bin", WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                           (sw - w) / 2, (sh - h) / 3, w, h, NULL, NULL, hInst, NULL);
    binFill();
    SetForegroundWindow(hBin);
}

/* ------------------------------------------------------------------ entry */
static void registerClasses(void) {
    WNDCLASSEXW wc;
    ZeroMemory(&wc, sizeof(wc));
    wc.cbSize = sizeof(wc);
    wc.hInstance = hInst;
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.style = CS_DBLCLKS;
    wc.lpfnWndProc = deskProc;
    wc.lpszClassName = DESK_CLASS;
    RegisterClassExW(&wc);
    wc.style = 0;
    wc.lpfnWndProc = binProc;
    wc.lpszClassName = BIN_CLASS;
    wc.hbrBackground = GetSysColorBrush(COLOR_BTNFACE);
    wc.hIcon = binIcon(FALSE);
    RegisterClassExW(&wc);
}

static void runLoop(void) {
    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE prev, LPWSTR cmd, int show) {
    int argc = 0;
    LPWSTR *argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    INITCOMMONCONTROLSEX icc = {sizeof(icc), ICC_LISTVIEW_CLASSES};
    WCHAR appdata[MAX_PATH] = L"";
    (void)prev; (void)cmd; (void)show;
    hInst = instance;
    CoInitialize(NULL);
    InitCommonControlsEx(&icc);
    font = CreateFontW(-12, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                       ANTIALIASED_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Tahoma");
    registerClasses();

    if (argc >= 2 && !_wcsicmp(argv[1], L"/recycle")) {
        int i, failed = 0;
        for (i = 2; i < argc; i++) {
            WCHAR msg[MAX_PATH + 64];
            _snwprintf(msg, MAX_PATH + 64, L"Move \"%s\" to the Recycle Bin?", fileName(argv[i]));
            if (MessageBoxW(NULL, msg, L"Recycle Bin", MB_YESNO | MB_ICONQUESTION) != IDYES) continue;
            if (!recycle(argv[i])) failed++;
        }
        if (failed) MessageBoxW(NULL, L"This could not go to the Recycle Bin.", L"Recycle Bin", MB_OK | MB_ICONWARNING);
        notifyDesktop();
        return 0;
    }
    if (argc >= 3 && !_wcsicmp(argv[1], L"/properties")) {
        showProperties(NULL, argv[2]);
        return 0;
    }
    if (argc >= 2 && !_wcsicmp(argv[1], L"/recyclebin")) {
        HWND desk = FindWindowW(DESK_CLASS, NULL);
        if (desk) { PostMessageW(desk, WM_DESK_OPENBIN, 0, 0); return 0; }
        openBinWindow();
        runLoop();
        return 0;
    }

    /* the desktop (only one) */
    if (FindWindowW(DESK_CLASS, NULL)) return 0;
    SHGetFolderPathW(NULL, CSIDL_DESKTOPDIRECTORY, NULL, 0, userDesktop);
    SHGetFolderPathW(NULL, CSIDL_COMMON_DESKTOPDIRECTORY, NULL, 0, commonDesktop);
    if (!_wcsicmp(userDesktop, commonDesktop)) commonDesktop[0] = 0;
    SHGetFolderPathW(NULL, CSIDL_APPDATA, NULL, 0, appdata);
    joinPath(iniPath, appdata, L"Windroid");
    CreateDirectoryW(iniPath, NULL);
    joinPath(iniPath, iniPath, L"desktop.ini");

    {
        /* an owned tool window: no button on the taskbar */
        HWND owner = CreateWindowExW(WS_EX_TOOLWINDOW, L"STATIC", L"", WS_POPUP, 0, 0, 0, 0, NULL, NULL, hInst, NULL);
        hDesk = CreateWindowExW(WS_EX_TOOLWINDOW, DESK_CLASS, L"Windroid Desktop", WS_POPUP | WS_CLIPCHILDREN,
                                0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN), owner, NULL, hInst, NULL);
    }
    placeDesktop(hDesk);
    /* wallpaper on screen at once, the icons right after (they take longer) */
    loadWallpaper();
    ShowWindow(hDesk, SW_SHOWNOACTIVATE);
    SetWindowPos(hDesk, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    UpdateWindow(hDesk);
    PostMessageW(hDesk, WM_DESK_REFRESH, 0, 0);
    runLoop();
    return 0;
}
'''

WINDESK_EXE = """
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
Q4qTMMrdcXOgyFJ3gvH+QpuTPlMysrjrN0F+97xesBjfH2e8b8B4zmqY9ZHTKId7rjMrasL3j9d5d1UWB7bf5h61gefDjQ3bM+Cd
j8UVHyeynfYv8TQf+HG0e/fc9vkTjpm5KLKMF5qHrb52sYwfFLE+20ld/3qk96Elb1iHL2bubgz1u4H1E651HNK7/6uzmdyL8yG/
AJcPPN67lgV9A8y3PwX5kr395lYmy374spuaR78HuHN6w26M8Y6R75vq6VPulhD/ao9s0rXAutLotMUD3rrEnB0WuMLx8w+juS5a
73dxrief3bk/oLDgr94WluUbjKIHbx/y6fKjYtMlrzoMXJ75M1+2q6iN5yfZFxNp2qkJT692dVpl5PHl7iXbTnNPX1lY0vCp2yFe
RoLnnKvjUiWd2mcOSXeOnzpvSLsl0nYt1AXxSRGLJcfPdDGrf3jWErdhdk3u/dw55PAyRWRy27m97xnarGjm+3xwTKcT57yHH+YO
3VouPvjtk1g1qp/dQZfv003iFzh29+rqvEPQ+mafiOiB5jMG5W+o38b5yOCpHc1cPo/Zbe3cWDfqmOScz/XiDJCC3QpenLBU7Co6
Uuu1UVP/S4G+isvvGxtxBas8nKMn7CtJmPQzcmCnHXdc9vYfNit2wzXP1y3inZIjPIRxJ0Nbbmp54FH6lbaBeT3KXTb9fL2od618
O17/NO+Aw0ulqzI9aqu/9Sm+LFzlaH05UZCkic9K3bbUKWB6oc2bLteGxI9qvmDl2927sk43j/3wXSrdneOy9uDVIO27UUJON9em
ki0xF8K+SAee+pkx+NBHn5tDNg6dvHaTYWCt001sBYV1S1w27xmtG3Tz9bN6l98UTJ3Uye3iDQdz9oF8g6ms4YEewvWC/WMONRrx
6/b4S4Yvz8SnLpep5vbxm3Y5ntf2+iXT/L6msi3n3/fxuzuolfWJglrvn1k5RuUMbD64ybNjmQ+PjZ3fbaso8bZj6jGTad8DVh7Z
7NKnvnSnu9nE2T123ffeEXnVxyrAXfk4YNzADWOmGXPjFnab/UW4f7HJ4bldOq5s4XT4vefM3kM2J884qEk5rrlkVTLGefwN8amu
ixVr7m2700cwK2lmvyuuR/txth8y8Nt6+FSHzA2x94ec5W//GdZx6zXl5Q0/1IfeC9avP+czONv8e3MGfrbb/Wx2XOJB56VfA1hn
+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
GzL4+9aM51mM89tsBmzKoO+NGeuDESN/4eefI6b/zOKujoP+vJaYsIx7ot/Pp/bSHeKtJ+9dbPLrwclXHZdVo9+JWXW+vXh9Q3Sy
yYsxW1X8Hr3bCN9MCRwmW/W046+cyR/P1Feas5RL+gsOnRd/Pck9fqTFE1Fw9PA5ovMNOz5oWs/uvfm+UlXF3gWi9Vt3XTc/sTdG
ktb3IE/r7Lx7TO85V3s8Mc1y6O0x3u2n2/GzDxZ2l9UrXpzgsX/fWFu3ZatHbe5f+0Scd+mI2Do9gF5Oo9ZPJn5KPrXL0HjZSVeO
H/lq3uGHYa1XpKZYJU0XJB4c5jDjlMNX+0f1vATGOdxN+1gTk94NcDiy/lLmzAdZ3E3muD5uWrrUPP69xDmHu3wnni8HaD9fnGZ3
5+wy56Tas0+3nTdAHB6h6HTrm7vLHpG4S9YJ+coyt0kTI3YeHRy3tO8Q63VW7bTnLB9JV+fKkr7YnDxTt7Frv7avZQuXa1ySdm5+
f+fx/IKAzBYD40eskW4e7SIUyPPvxRY2VL5mnXdZ6m6xZ/ELv20mZklmZp6P3VeJ2vbcsnttjMXk4vkyb2P3VbEzAsdsW9WrVanH
j8c7UiWqS7Ue3R05K98ydK6lTOnnGp2/P/WRydFp/RLWsA2PWYn3fS5aOnlCa0Gg0w3P7l0qZPu3Hf5W7+C4wgJZxPWDdmmuq64f
fDc90HxHnFuDoTm7Gso2vlmw9+zmvgntZPfzZw9Ig2jR9sI1feN+xK0sONJikqfjuY5dXLjSg4MuJW4pPn2ojvPZhNcdwxq+eT85
ZWHT9MRc7plo6K/OYVf8GbAfA/ZlwAEMeNHmMSGZM+9JTr85GBv6mN1/CuP5uZv7S0+llbstmT2y9tGZxsMeaTfe/2S20C25fcDO
/F5fBpTKiu5a9XggWu3dbc/Uw52eNr3LHePWZZjw/CXT4m2NzFLziuaYN/loLT2wd/I2n9oDGlqnDwzu2fumU5SP383+x/0bsQ61
ulhgmOASFTG4uwtvY6Trl31vkrx9RFt2+uTsuPrLf4Gg3Qe78X7uKQXN2540OXStwYSAxfV7GMm25q4Y/rSbfOIY1foDo5z2CbcW
rnq9dvfZw1vjBO/rsR+5b3i5wa+nWt1ZLr33UXvtvmCXTpf0cusO652M9m1nwNsYcCID3sGAC9YnJ0zqazw49ri6yLWd8O1HSfrO
zKD94mixx55tjSZ8L6nd2yVrW4xoyXTF/ukTk7csZHwfxYBXMeDlDDiBAddi0J8rjPmZxoC3M9aHWgx6nldL8GuDQxZ3ZzxFn5nf
J1ru6bHEL4u7Ygh8n35Q2m5n2cAu7WB/A/KukjkRix795DYaU2299P0X/GTiLxO/p/wL/v63+JP4L+O9/V/GmzleC/9lfJb/y/hm
MeAjitPRhtl1XKMt3zo4CTiuTrMaJ8oe7nJa6DpxyqEn6l3JfqPmrVj/01GdNO1TbuPSdZ2LJk9PSjV3PXnG6t670iUTXfae3ZSh
UDstWhA50edXLV7wuXv9TYIniY7xX+WXz9lyouzN+0tDe3Dct8x4vsmujsvIWG9dH5uPA12WX+8bsSJt05G64r6x+/pudlr96iFI
yYqezm4X7Jsrbu2qNHCF+A/jPo/g3vv6Zl6KZG+vFQFP3q3gdByhiVg8t6Xrlvv9Pz4KdnP+XKtYdBOcde47U/78zKIH223yU1KP
33wvWz+GKwsa0M5uY9eH+zsaxg5Z07zZ19mjWvSwLFzE2d4mVrKi8bNG7T+06xA++rTqeuJCSbLVknJ/nQcQ8ebnlTc+iXatyOtn
cng250FBx0mPWwwYcuB8SituxZSTI97dqNvjwlzXrXfbjk4Yv+OJ6rHuxNkeDm4nbzbadqGjoNmUUfKHE67PHLL81tdt/B9JM1mN
taHvXk50udimf7+5vrG1Ol363nL/h43O54b2PhN8b5+zqvSAc7Ky0+Azt99sXMQvsm41reuN77bJTnGmnvVa7+zfJdunPzjbayxN
sW7V723Tl36yZ+f9asvayRR7mpTvfD7/6d424TnF13qIt9V6Hqv8Ket9e8Qvv19jL7seipvz8lfksnkZu4z8FndcIjs8t8mFJwvN
SsVuf7XbExMgO5B4xHKmOavD9o/Gh7NL45wUbsN3XemyUZVYz37NgWr6XC1V6m78iHLX1W4JHbptHpFUX3Urspdm45BVXPcL/mE3
L72yPnj4MAQoOHP63OI5Kfnvu7s23ljhmMPdHon6oiYztjVPtujJ7ipd8zDw4rXJTdZvY/B7iQx4wamZ4wZsPCc8ddj2kcwnbnLn
3jtGbLqdw91aH/iXq4u/9WDkn9AsQNI4son5vma437i1b/dUH7sBq3O4J+9R8g/7T7anPw5uYr7rk8HE+C2FB3syvo/ybFe86Pty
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
Fwf5TXuA5/EdwMcApt97k2ICGQMFX8HXh3rrn+DGthAWM1b6tka8P570XmUCZ5dqwLIYpL4PJ/gp0eBboFBPeuRH/P7s8b/+4p9a
BV1hdfj9MNt/989U8a+PDL1lQcS8lDZ2PK0bfZT3nRXHnQyNjiStUqG6eUIUlX/NYJoDUvXq1cMyblNDe8D+6UnnISWiWjmNchXS
D7etjW97JodXJAVNYTscRVQX4iKqiJYOO5yL8OvBLf+3fgxgSvpDbHAlXr8B+ef9p8QhgP037x3dPT4DtO/+9Wl8DGuix90nPM+u
vdIoNJWZF469zkz+g64yg4ELE7NH1M4763cHCchvCPSnQ/jHfc4sNCqkf3IdF8xPBJl5VpNRYJDZVrT7zxkdq89//ld/adzprPvW
Vg6mniF8PiaoYSLT++2YsfAGNPMcipF5HfQlSI3iRnWYPDSx/zXTTnuV2y6pa4r3sSLCh/nmcs7kQ4NeQH85AOA+APcA+DWAP0wo
Pi++UYvLe/QjvOzGyvgkwD6cmYn7sbSJaiw9lSiWM6qjHGzQ7ZElQrYJWGZd73O4+x6f/vRf6X06q37Wh7Nh4tGsjK+onZTe3I72
PJmhR/lJxz8hdF1Rvcx4X1PFJhaV46h/HJyqoTJmQBbAyfsNnEg/aeOhd6jgk0xnWwQVwSUdh/5YEvggLgtor22TXQ5PHd8iCrok
pLrnufUtERONFCSj6oWclPegMu1ptzucvNzPlNAFAy+XsXx6kHqJ5d4Iz2N4wwKta63G07WMOr6mMh4zSFloytWN09te7e+sVG44
0Gt4M2c2fPh+O7sEJ2SFwq+/hbv97/teF9DFaE2lNQKPrxT6lP/kRDTWb35fCv99Dk/5O94QdKyf5FVOwMR1oUXfaffqgADXyw3g
JcDzBeqpNzIu5YoVjWhka+qk7mzLlTZ4H9y6PYwfv177q9++CUi/BmDLyOIBenoxdPbgIMXykT7JFsC+CuDPAN4D8A6A97ct9l+8
pcGlxsvyCPD3xsUSfd5PKGSCRFKI6lA6lpluA9KvA3gDwLsAvinTk0caeQ2W9uOlAzu5DkrfpXvbeAGJitwN22oxUOvE1JxrRy7n
qNZNbQ2vu6TkULmqro/e9IWVSs6e3Zax49t/v8fxqEZII4yeYUWaKP/1y8rCW3Jp1NCi1SNPpHNesOPsSlhJoKpG4zPpt3nU9szR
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
6AnzJdg//vov/vvrztb/9/xK+OtTuO+x49fXDgriF+7r3m8fHXRi4eNVjy/i/ZOq8jz1OfsxPb+u0Es59poLnu9RLOZpXt5hv9PV
13jNxGNTiOo3jIBXJOi/Q/D9a93rIb6fLqsUQ8N/0Hr5Ct/+ZvK9D3voKyixicXzOl9VcYj8U8Ovfyy7RF3WL23TstH91B+6KYd8
Cfo3nsd/7x7//+T6oY/7279cs8+6kbTEJjk6UoKgfpIE8cGfHt7JuutfPoRn35AhNXeBI/kS3j/rx88sJ6VUU5KPnnXeXaY2iWh+
wsd/6mfX2zvUg2yqSLJt7yNsm4niwyKI/yiC9Q18fChPFow1bOZYx86edEEjbruONMH6lTqOH7DlFVsFbzM/Yv1co0dVddD6XeRX
7qGzM2fabpAxeLCLYTXo+M8boadrvtjXZtu03M+5f2UdH7S+mDkv+WVTnEbedOWpD1T7nuP5MwsD1rldrrA8rJV0efu58GmD1l9X
BAaumJBoVeig9afJ4/NxeF52o3LpXblQ2o6BwG25gcv8fQnqp0LA4+e/ty+39EaZtJoXkC92b5StGFS/8QHHBl426Tpun16UO25k
/yc8PzZ6tOGx1o30ghOCT0kx1hvxfIZdecXoWXkODTprbYONSgYd/+l3yoUqn+bbF0nfWi/r7z5i0PVBJeebT9/Nsd4TK9Fd6ZFm
hOdrjns+8jLUNk9P2T92c6/XoPxkventZ8NO0vPOl6VM+hy5etD9DUohN0pPvrA5uKAx0rmnI5hofOCPX8KiLas95jXTEnnyk293
K/CI7p+QIji+ahIcP7Xx5zfXXsqRDpygbUvrIEu8/mzlS5BfkYBXIuDVCfhRBPwwAl6DgB9NwBPFD3/8VfS1mzrKqcsqMcaNyjhx
dtD5rcF56p0gdpp5neB94dRpxoPub7IcXXJphXMu/bDFwnUxrtNKfQnubyET+KdLwOsR8Pj9p+L4IQT5lQl4FQJ+BAE/joCfQMDr
E/ATCfixBDyLgJ+EPz7OLlmcf/GKSqGS+P2deP8jqp/nWWSvs6mczApJeBmiQTQ+pxHwRgS8MQE/nYAfT8AbEPA6BPxIgvjh58e1
R2nGFdGuNonR9x+Sklo6iOZnNQJegoAnE/CSBDze/5bo1Ntj9yWZJ9TPHxhNn5PhS8CzCMofTsCr4vjHBVMq/M8Oo2Wv1Fl9scJp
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
kdOldQpSxqm1Tywaa1WVkZrh0Z+5aOPyB380cn0sq05WVMo4z6o4HnIk7ouBkW3CvUk+oZ+VuQ1nTUK+zHtNLUi4z0w+MqIg7lii
iePLzYztVbPsF3XFRyV9fcv+uCyEkUn5647BVMt0WbLCMJ0XjQ75ubn+F3bWsm4LcqqNr8o5HtFeH/jpTaR8cXg8XWf5Fov6h77C
tA3SuSveqG14tO6zRVn45NI6L5OKWO0ZtnHv2m32qFTY0VZOit95MyX9QFA1PYcafqTx6tK3oRWafOUH1+3rLcLXO1YXqx51q8qt
mceyi+NOLVFsHqnllUNVeHf/Ky3ZM2vJacPFT51vm+1v0+Ewdrx8365jXXBnUYN0auy9XIfETJ1417nrLr4OCtSv1K2np+TczK0j
Hb7wNcdu4e2pYyybS7eWqG9ZTr588k+p2eMCrHOfBb+fFjTjrczngU3skjsWuZunRb0rbKxIe7Lk7eJyd1p+2Qa+4Ye3MRqF918V
v1tut4e19VLmRJONoat3m9dcPOvQOInzyXPngOyI85OFl21lHLK/1Oqc7NlvaB8bMnqz9l3H5gu97x4JtRx33c49rMHopJb2PT82
0ZcabbNdRpluyrPek21R6RFP+eMWr053/dJeer5t19PNfnaRh76c8RlIDbMpKc2uMTL2UM+f4R1CvQLfa5Y9+Cb9SI/KjPY2oyTZ
LYzcFZX96kY1lUjoetXgH94v2d2xBPlJ36Wl9KPeiqTJ/qjrlr1OeXp5uUVWg/Dvi1N3aqTtf765w7lDpeGd+H2Xj/R6WfcilW2a
dlwJOk2b/OCFbe6Lj0VPrdO0gqjL/GYsx6+HGg2Ve864v826XEpRN7J19oeCvZ9Ghp5ebn3IJNREP7x+tu9Kz6eFExJsm7ZRMo4/
M9iwYKTy+6CpTy3LHvn0vYxNusZK0Oj5o+qGVQHfYVO8dqe2TvJ288T0IXYbzffUHE1oQxa+/+q7gnmMunXIuWV3j0x8oGc1ryHR
Pceurq3sCzfs9Elzwdx7Pu/sHauPuezfwpmelhHg8PXQ7LOOCdO/9ghffHl5NWHd69lyPvQMav14y78o1Jkj0/S9TmXR96q4j+qR
rlX+QO196f9Jx+Fwf5aDVPDK+6UTXjq6SRY77tdsvzml9mu+9JgnVy3vTHPMNrlTIPE3a59nWoOt15MFliXyfbSxK6quWdNoc7Un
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
"""


def windesk_exe():
    if os.environ.get("WINDROID_BUILD_WINDESK"):
        import subprocess, tempfile
        tmp = tempfile.mkdtemp()
        with open(os.path.join(tmp, "windesk.c"), "w", encoding="utf-8") as f:
            f.write(WINDESK_C)
        subprocess.run(["x86_64-w64-mingw32-gcc", "-municode", "-mwindows", "-Os", "-s", "windesk.c", "-o", "windesk.exe",
                        "-lshell32", "-lole32", "-luuid", "-lcomctl32", "-lversion", "-lgdi32", "-luser32", "-ladvapi32", "-lmsimg32"],
                       cwd=tmp, check=True)
        with open(os.path.join(tmp, "windesk.exe"), "rb") as f:
            return f.read()
    return zlib.decompress(base64.b64decode("".join(WINDESK_EXE.split())))


def patch_desktop():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidDesktop.java"), "w", encoding="utf-8") as f:
        f.write(DESKTOP_JAVA)
    assets = os.path.join(MAIN, "assets", "windroid")
    os.makedirs(assets, exist_ok=True)
    with open(os.path.join(assets, "windesk.exe"), "wb") as f:
        f.write(windesk_exe())
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        "        WineStartMenuCreator.create(this, container);\n",
        "        WineStartMenuCreator.create(this, container);\n"
        "        com.winlator.core.WindroidDesktop.setup(this, container);\n",
    )])
    log("desktop: windesk.exe (icon grid, drag, right click, Recycle Bin) + Computer / Recycle Bin icons")


# ---------------------------------------------------------------------
# 13) Touch: 3 quick taps = right click (context menu).
#     1st tap clicks at once; a 2nd tap waits a moment for a 3rd one, so
#     a double tap is still a normal double click.
# ---------------------------------------------------------------------
def patch_triple_tap():
    path = os.path.join(MAIN, "java", "com", "winlator", "widget", "TouchpadView.java")
    edit(path, [
        ("    private Runnable fourFingersTapCallback;\n",
         "    private Runnable fourFingersTapCallback;\n"
         "    private static final short WINDROID_TAP_WINDOW = 300;\n"
         "    private static final short WINDROID_SECOND_TAP_WAIT = 180;\n"
         "    private long windroidLastTapTime = 0;\n"
         "    private int windroidTapCount = 0;\n"
         "    private int windroidTapToken = 0;\n"),
        ("                if (finger1.isTap()) {\n"
         "                    if (moveCursorToTouchpoint) xServer.injectPointerMove(finger1.x, finger1.y);\n"
         "                    pressPointerButtonLeft(finger1);\n"
         "                }\n",
         "                if (finger1.isTap()) {\n"
         "                    if (moveCursorToTouchpoint) xServer.injectPointerMove(finger1.x, finger1.y);\n"
         "                    long windroidNow = android.os.SystemClock.uptimeMillis();\n"
         "                    windroidTapCount = windroidNow - windroidLastTapTime < WINDROID_TAP_WINDOW ? windroidTapCount + 1 : 1;\n"
         "                    windroidLastTapTime = windroidNow;\n"
         "                    if (windroidTapCount == 2) {\n"
         "                        final int token = ++windroidTapToken;\n"
         "                        postDelayed(() -> {\n"
         "                            if (token != windroidTapToken) return;\n"
         "                            windroidClick(Pointer.Button.BUTTON_LEFT);\n"
         "                        }, WINDROID_SECOND_TAP_WAIT);\n"
         "                    }\n"
         "                    else if (windroidTapCount >= 3) {\n"
         "                        windroidTapCount = 0;\n"
         "                        windroidTapToken++;\n"
         "                        windroidClick(Pointer.Button.BUTTON_RIGHT);\n"
         "                    }\n"
         "                    else pressPointerButtonLeft(finger1);\n"
         "                }\n"),
        ("    private void pressPointerButtonLeft(Finger finger) {\n",
         "    private void windroidClick(final Pointer.Button button) {\n"
         "        boolean enabled = button == Pointer.Button.BUTTON_LEFT ? pointerButtonLeftEnabled : pointerButtonRightEnabled;\n"
         "        if (!isEnabled() || !enabled || xServer.pointer.isButtonPressed(button)) return;\n"
         "        xServer.injectPointerButtonPress(button);\n"
         "        postDelayed(() -> xServer.injectPointerButtonRelease(button), 30);\n"
         "    }\n\n"
         "    private void pressPointerButtonLeft(Finger finger) {\n"),
    ])
    log("touch: 3 quick taps = right click")


# ---------------------------------------------------------------------
# 14) Windroid logo in the side menu header + About
# ---------------------------------------------------------------------
def _font(size):
    from PIL import ImageFont
    for name in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size)
    except Exception:
        return ImageFont.load_default()


def patch_logo():
    res = os.path.join(MAIN, "res")
    # header logo: icon + "Windroid Gaming" (same size as Winlator's logo.png)
    for dirpath, _, files in os.walk(res):
        if "logo.png" not in files:
            continue
        path = os.path.join(dirpath, "logo.png")
        w, h = Image.open(path).size
        s = 3
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        icon = _rounded_logo(h * s)
        img.paste(icon, (0, 0), icon)
        d = ImageDraw.Draw(img)
        x = h * s + int(h * s * 0.12)
        room = w * s - x - 4 * s
        size = int(h * s * 0.42)
        big = _font(size)
        while size > 10 and d.textlength("Windroid", font=big) > room:
            size -= 2
            big = _font(size)
        small = _font(int(size * 0.62))
        d.text((x, int(h * s * 0.04)), "Windroid", font=big, fill=(255, 255, 255, 255))
        d.text((x + 2, int(h * s * 0.56)), "GAMING", font=small, fill=(76, 175, 80, 255))
        img.resize((w, h), Image.LANCZOS).save(path)
        log(f"logo replaced: {os.path.relpath(path, ROOT)}")

    # About: our page (the GitHub project that builds this APK) + credit to the original Winlator
    page = "https://github.com/" + os.environ.get("GITHUB_REPOSITORY", "AhmedElmhorSoniyur")
    edit(os.path.join(MAIN, "java", "com", "winlator", "contentdialog", "AboutDialog.java"), [
        ('"<a href=\\"https://www.winlator.org\\">winlator.org</a>"',
         f'"<a href=\\"{page}\\">Windroid Gaming on GitHub</a>"'),
        ('            String creditsAndThirdPartyAppsHTML = String.join("<br />",\n',
         '            String creditsAndThirdPartyAppsHTML = String.join("<br />",\n'
         '                "Based on Winlator 11.0 by brunodev85 (<a href=\\"https://www.winlator.org\\">winlator.org</a>)",\n'
         '                "Windroid Gaming by Ahmed Elmhor - Made in Egypt",\n'),
    ])


# ---------------------------------------------------------------------
# 15) Windroid words and look in the app:
#     Shortcuts  -> "Games" (gamepad icon)      Containers -> "Computers"
#     container icon -> computer screen         new names  -> "Computer 1, 2..."
#     dark theme: black screens and black menus instead of grey
# ---------------------------------------------------------------------
GAMEPAD_PATH = ("M21.58,16.09l-1.09,-7.66C20.21,6.46 18.52,5 16.53,5H7.47C5.48,5 3.79,6.46 3.51,8.43l-1.09,7.66"
                "C2.2,17.63 3.39,19 4.94,19h0c0.68,0 1.32,-0.27 1.8,-0.75L9,16h6l2.25,2.25c0.48,0.48 1.13,0.75 1.8,0.75h0"
                "C20.61,19 21.8,17.63 21.58,16.09zM11,11H9v2H8v-2H6v-1h2V8h1v2h2V11zM15,10c-0.55,0 -1,-0.45 -1,-1"
                "c0,-0.55 0.45,-1 1,-1s1,0.45 1,1C16,9.55 15.55,10 15,10zM17,13c-0.55,0 -1,-0.45 -1,-1c0,-0.55 0.45,-1 1,-1"
                "s1,0.45 1,1C18,12.55 17.55,13 17,13z")
COMPUTER_PATH = ("M21,2H3C1.9,2 1,2.9 1,4v12c0,1.1 0.9,2 2,2h7v2H8v2h8v-2h-2v-2h7c1.1,0 2,-0.9 2,-2V4C23,2.9 22.1,2 21,2z"
                 "M21,16H3V4h18V16z")


def _vector(path_data, size=64):
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="{size}dp" android:height="{size}dp"\n'
            '    android:viewportWidth="24" android:viewportHeight="24">\n'
            f'    <path android:fillColor="#FF000000" android:pathData="{path_data}" />\n'
            '</vector>\n')


def patch_ui_identity():
    res = os.path.join(MAIN, "res")
    java = os.path.join(MAIN, "java", "com", "winlator")
    # icons: PNGs are replaced by vector drawables with the same name
    for name, path_data, size in (("icon_shortcut", GAMEPAD_PATH, 27), ("icon_container", COMPUTER_PATH, 64)):
        for d in os.listdir(res):
            png = os.path.join(res, d, name + ".png")
            if d.startswith("drawable") and os.path.isfile(png):
                os.remove(png)
        with open(os.path.join(res, "drawable", name + ".xml"), "w", encoding="utf-8") as f:
            f.write(_vector(path_data, size))

    # words (English; the other languages keep their own words)
    edit(os.path.join(res, "values", "strings.xml"), [
        ('<string name="shortcuts">Shortcuts</string>', '<string name="shortcuts">Games</string>'),
        ('<string name="containers">Containers</string>', '<string name="containers">Computers</string>'),
        ('<string name="container">Container</string>', '<string name="container">Computer</string>'),
    ])
    edit(os.path.join(java, "ContainerDetailFragment.java"), [(
        'etName.setText(getString(R.string.container)+"-"+manager.getNextContainerId());',
        'etName.setText(getString(R.string.container)+" "+manager.getNextContainerId());',
    )])
    edit(os.path.join(java, "container", "Container.java"), [(
        'this.name = "Container-"+id;', 'this.name = "Computer "+id;')])

    # black instead of grey (dark theme)
    with open(os.path.join(res, "drawable", "windroid_popup_dark.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">\n'
                '    <solid android:color="#0d0f11" />\n'
                '    <stroke android:width="1dp" android:color="#2d3238" />\n'
                '    <corners android:radius="6dp" />\n'
                '    <padding android:left="4dp" android:top="4dp" android:right="4dp" android:bottom="4dp" />\n'
                '</shape>\n')
    edit(os.path.join(res, "values", "styles.xml"), [
        ('<item name="colorPrimarySurface">#1b1e21</item>', '<item name="colorPrimarySurface">#000000</item>'),
        ('<item name="colorSecondarySurface">#2d3238</item>', '<item name="colorSecondarySurface">#0d0f11</item>'),
        ('<item name="colorPrimary">#505963</item>', '<item name="colorPrimary">#1c1f24</item>'),
        ('<item name="popupMenuBackground">@drawable/content_dialog_background_dark</item>',
         '<item name="popupMenuBackground">@drawable/windroid_popup_dark</item>'),
    ])
    edit(os.path.join(java, "ContainerDetailFragment.java"), [(
        'registryEditor.getStringValue("Software\\\\Wine\\\\DirectInput", "MouseWarpOverride", "disable")',
        'registryEditor.getStringValue("Software\\\\Wine\\\\DirectInput", "MouseWarpOverride", "force")',
    )])
    log("app look: Games / Computers, gamepad + computer icons, black dark theme")


# ---------------------------------------------------------------------
# 16) Computer menu (the ⋮ button of a computer):
#     Gaming (game icons, + to add a game) / Edit / Copy Container /
#     Remove Container / Storage Info - icons in navy blue
# ---------------------------------------------------------------------
GAMING_JAVA = r'''package com.winlator.core;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.winlator.XServerDisplayActivity;
import com.winlator.container.Container;
import com.winlator.container.Drive;
import com.winlator.container.Shortcut;
import com.winlator.win32.PEParser;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Locale;

// =====================================================================
//  Windroid Gaming - "Gaming" (computer menu, first item)
//  The games of one computer as big icons, like a Windows desktop:
//    +            pick a game .exe from the computer's drives
//    tap icon     start the game
//    hold icon    game settings / tested settings / remove
//  Each game is saved as a normal Winlator shortcut (.desktop, so it is
//  also in "Games") + a Windows shortcut (.lnk, so it is also on the
//  Windows desktop) + the game's own icon taken from the .exe.
// =====================================================================
public abstract class WindroidGaming {
    private static final int NAVY = 0xff2a4bb5;

    public static void show(final Activity activity, final Container container) {
        final float density = activity.getResources().getDisplayMetrics().density;
        final AlertDialog[] dialog = {null};

        GridLayout grid = new GridLayout(activity);
        grid.setColumnCount(3);
        int pad = dp(8, density);
        grid.setPadding(pad, pad, pad, pad);

        // "+" tile
        grid.addView(tile(activity, null, "+", "Add game", density, (v) -> {
            if (dialog[0] != null) dialog[0].dismiss();
            pickExe(activity, container, null);
        }, null));

        for (final Shortcut shortcut : games(container)) {
            grid.addView(tile(activity, shortcut.icon, null, (WindroidTurbo.isOn(shortcut) ? "\u26A1" : "") + (WindroidGameDB.find(activity, shortcut) != null ? "\u2B50 " : (WindroidTurbo.isOn(shortcut) ? " " : "")) + shortcut.name, density, (v) -> {
                if (dialog[0] != null) dialog[0].dismiss();
                // the game's remembered settings (if any) are used by the shortcut
                Intent intent = new Intent(activity, XServerDisplayActivity.class);
                intent.putExtra("container_id", container.id);
                intent.putExtra("shortcut_path", shortcut.file.getPath());
                activity.startActivity(intent);
            }, (v) -> {
                gameMenu(activity, container, shortcut, dialog[0]);
                return true;
            }));
        }

        ScrollView scrollView = new ScrollView(activity);
        scrollView.setBackgroundColor(Color.BLACK);
        scrollView.addView(grid);

        AlertDialog.Builder builder = new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Gaming - " + container.getName())
            .setView(scrollView)
            .setPositiveButton(android.R.string.ok, null);
        // for testers (Debug Logs on): all saved game settings in one file for GitHub
        if (androidx.preference.PreferenceManager.getDefaultSharedPreferences(activity).getBoolean(WindroidDebugLogs.PREF_KEY, false))
            builder.setNeutralButton("\uD83D\uDCE4 Export settings", (d, w) -> exportSettings(activity));
        dialog[0] = builder.show();
    }

    // ------------------------------------------------------------- export (GitHub)
    private static void exportSettings(final Activity activity) {
        try {
            final File file = WindroidGameDB.exportAll(activity);
            int count = WindroidGameDB.count(file);
            new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle("\uD83D\uDCE4 Settings exported")
                .setMessage(count + " game(s) saved in:\n\nDownload/Windroid/GitHub/game_settings.json\n\n" +
                    "Upload this file to the GitHub project (Add file > Upload files, same name game_settings.json). " +
                    "The next build carries these settings for everyone (\u2B50 Default settings).")
                .setPositiveButton(android.R.string.ok, null)
                .setNeutralButton("Share", (d, w) -> {
                    try {
                        android.net.Uri uri = androidx.core.content.FileProvider.getUriForFile(activity, activity.getPackageName() + ".FileProvider", file);
                        Intent intent = new Intent(Intent.ACTION_SEND);
                        intent.setType("application/json");
                        intent.putExtra(Intent.EXTRA_STREAM, uri);
                        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        activity.startActivity(Intent.createChooser(intent, "game_settings.json"));
                    }
                    catch (Exception e) {
                        AppUtils.showToast(activity, "Unable to share: " + e.getMessage());
                    }
                })
                .show();
        }
        catch (Exception e) {
            AppUtils.showToast(activity, "Could not export: " + e.getMessage());
        }
    }

    // ------------------------------------------------------------- all files access
    // Android 11+ shows an app only the files it made itself, unless the user
    // allows "All files access". Without it, games copied with the phone's own
    // file manager look like empty folders inside Windroid.
    public static void checkAllFilesAccess(final Activity activity) {
        if (android.os.Build.VERSION.SDK_INT < 30) return;
        try {
            if (android.os.Environment.isExternalStorageManager()) return;
        }
        catch (Throwable e) {
            return;
        }
        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Allow access to your games")
            .setMessage("Windroid Gaming needs \"All files access\" to see the games you copy into Download or other folders.\n\nWithout it, folders can look empty.")
            .setPositiveButton("Allow", (d, w) -> {
                try {
                    Intent intent = new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                    intent.setData(android.net.Uri.parse("package:" + activity.getPackageName()));
                    activity.startActivity(intent);
                }
                catch (Exception e) {
                    activity.startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                }
            })
            .setNegativeButton("Later", null)
            .show();
    }

    // ------------------------------------------------------------- games list
    private static ArrayList<Shortcut> games(Container container) {
        ArrayList<Shortcut> list = new ArrayList<>();
        File[] files = new File(container.getUserDir(), "Desktop").listFiles();
        if (files == null) return list;
        Arrays.sort(files, (a, b) -> a.getName().compareToIgnoreCase(b.getName()));
        for (File file : files) {
            if (!file.getName().endsWith(".desktop")) continue;
            try {
                Shortcut shortcut = new Shortcut(container, file);
                if (shortcut.path != null && !shortcut.path.isEmpty()) list.add(shortcut);
            }
            catch (Exception e) {}
        }
        return list;
    }

    // ------------------------------------------------------------- per-game settings
    // Each game has its own settings (Game settings), separate from the
    // computer. Tested settings come from the game database (WindroidGameDB).
    private static void gameMenu(final Activity activity, final Container container, final Shortcut shortcut, final AlertDialog parent) {
        final boolean tested = WindroidGameDB.find(activity, shortcut) != null;
        final String[] items = tested
            ? new String[]{"\u2699  Game settings", "\u2B50  Default settings (tested)", "\uD83D\uDDD1  Remove game"}
            : new String[]{"\u2699  Game settings", "\uD83D\uDDD1  Remove game"};
        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle(shortcut.name)
            .setItems(items, (d, which) -> {
                String item = items[which];
                if (parent != null) parent.dismiss();
                if (item.contains("Game settings")) {
                    com.winlator.contentdialog.ShortcutSettingsDialog settings = new com.winlator.contentdialog.ShortcutSettingsDialog(activity, shortcut);
                    settings.setOnDismissListener((x) -> show(activity, container));
                    settings.show();
                }
                else if (item.contains("Default settings")) {
                    WindroidGameDB.apply(activity, shortcut);
                    AppUtils.showToast(activity, shortcut.name + ": tested settings applied");
                    show(activity, container);
                }
                else {
                    remove(shortcut);
                    show(activity, container);
                }
            })
            .setNegativeButton(android.R.string.cancel, (d, w) -> {})
            .show();
    }

    private static void remove(Shortcut shortcut) {
        shortcut.file.delete();
        shortcut.getLinkFile().delete();
        if (shortcut.iconFile != null && shortcut.iconFile.getName().startsWith("windroid_")) shortcut.iconFile.delete();
    }

    // ------------------------------------------------------------- exe picker
    private static void pickExe(final Activity activity, final Container container, final File dir) {
        final ArrayList<String> labels = new ArrayList<>();
        final ArrayList<File> targets = new ArrayList<>();

        if (dir == null) {
            labels.add("💽  C:  (Windows)");
            targets.add(new File(container.getRootDir(), ".wine/drive_c"));
            for (Drive drive : container.drivesIterator()) {
                labels.add("💽  " + drive.letter + ":  " + drive.path);
                targets.add(new File(drive.path));
            }
        }
        else {
            labels.add("⬆  ..");
            targets.add(isRoot(container, dir) ? null : dir.getParentFile());
            File[] files = dir.listFiles();
            if (files != null) {
                Arrays.sort(files, (a, b) -> a.getName().compareToIgnoreCase(b.getName()));
                for (File file : files) {
                    if (file.isDirectory() && !file.getName().startsWith(".")) {
                        labels.add("📁  " + file.getName());
                        targets.add(file);
                    }
                }
                for (File file : files) {
                    if (file.isFile() && file.getName().toLowerCase(Locale.ENGLISH).endsWith(".exe")) {
                        labels.add("🎮  " + file.getName());
                        targets.add(file);
                    }
                }
            }
        }

        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle(dir == null ? "Choose a drive" : dir.getPath())
            .setItems(labels.toArray(new String[0]), (d, which) -> {
                File target = targets.get(which);
                if (target != null && target.isFile()) addGame(activity, container, target);
                else pickExe(activity, container, target);
            })
            .setNegativeButton(android.R.string.cancel, (d, w) -> show(activity, container))
            .show();
    }

    private static boolean isRoot(Container container, File dir) {
        String path = dir.getPath();
        if (path.equals(new File(container.getRootDir(), ".wine/drive_c").getPath())) return true;
        for (Drive drive : container.drivesIterator()) if (path.equals(new File(drive.path).getPath())) return true;
        return false;
    }

    // ------------------------------------------------------------- add a game
    private static void addGame(Activity activity, Container container, File exe) {
        try {
            String name = exe.getName().substring(0, exe.getName().length() - 4);
            String dosPath = WineUtils.unixToDOSPath(exe.getPath(), container);
            String dosDir = dosPath.substring(0, dosPath.lastIndexOf('\\'));
            if (dosDir.length() == 2) dosDir += "\\";
            File desktopDir = new File(container.getUserDir(), "Desktop");
            if (!desktopDir.isDirectory()) desktopDir.mkdirs();

            // the game's own icon
            String iconName = "windroid_" + name.toLowerCase(Locale.ENGLISH).replaceAll("[^a-z0-9]+", "_");
            Bitmap icon = null;
            try {
                icon = PEParser.extractIcon(exe);
            }
            catch (Throwable e) {}
            if (icon != null) {
                File iconsDir = container.getIconsDir(64);
                if (!iconsDir.isDirectory()) iconsDir.mkdirs();
                try (FileOutputStream out = new FileOutputStream(new File(iconsDir, iconName + ".png"))) {
                    Bitmap.createScaledBitmap(icon, 64, 64, true).compress(Bitmap.CompressFormat.PNG, 100, out);
                }
            }

            String wrapper = null;   // games use the computer's own settings

            // Winlator shortcut ("Games" list + this screen)
            String desktop = "[Desktop Entry]\n" +
                "Name=" + name + "\n" +
                "Exec=env WINEPREFIX=\"/home/xuser/.wine\" wine " + dosPath.replace("\\", "\\\\\\\\").replace(" ", "\\ ") + "\n" +
                "Type=Application\n" +
                "StartupNotify=true\n" +
                "Path=" + dosDir + "\n" +
                (icon != null ? "Icon=" + iconName + "\n" : "") +
                "StartupWMClass=" + exe.getName().toLowerCase(Locale.ENGLISH) + "\n" +
                (wrapper != null ? "\n[Extra Data]\ndxwrapper=" + wrapper + "\n" : "");
            File desktopFile = new File(desktopDir, name + ".desktop");
            FileUtils.writeString(desktopFile, desktop);
            boolean tested = false;
            try {
                tested = WindroidGameDB.apply(activity, new Shortcut(container, desktopFile));
            }
            catch (Exception e) {}

            // Windows shortcut (icon on the Windows desktop)
            if (dosPath.matches("\\A\\p{ASCII}*\\z")) {
                try (FileOutputStream out = new FileOutputStream(new File(desktopDir, name + ".lnk"))) {
                    out.write(WindroidDesktop.link(dosPath, dosDir, "", dosPath, 0));
                }
            }
            String badEnd = null;
            for (String part : dosPath.split("\\\\")) {
                if (part.length() > 2 && (part.endsWith(".") || part.endsWith(" "))) {
                    badEnd = part;
                    break;
                }
            }
            if (!dosPath.matches("\\A\\p{ASCII}*\\z")) {
                new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                    .setTitle("Folder name in Arabic")
                    .setMessage(name + " was added, but its folder has non-English letters:\n\n" + dosPath +
                        "\n\nOld games can't read such folders and close at start. Rename the folder(s) with English letters (for example D:\\Games\\" + name + ") and add the game again.")
                    .setPositiveButton(android.R.string.ok, null)
                    .show();
            }
            else if (badEnd != null) {
                new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                    .setTitle("Folder name ends with a dot")
                    .setMessage(name + " was added, but this folder name ends with a dot or a space:\n\n\"" + badEnd + "\"\n\n" +
                        "Windows can't open such folders (they look empty and the game closes). Rename it without the dot at the end " +
                        "(for example \"" + badEnd.replaceAll("[. ]+$", "") + "\") and add the game again.")
                    .setPositiveButton(android.R.string.ok, null)
                    .show();
            }
            else AppUtils.showToast(activity, name + " added" + (tested ? " \u2B50 with tested settings" : ""));
        }
        catch (Exception e) {
            AppUtils.showToast(activity, "Could not add the game: " + e.getMessage());
        }
        show(activity, container);
    }

    // ------------------------------------------------------------- DX wrapper per game
    // Old 2D games (DirectDraw only, e.g. Feeding Frenzy) crash with Wine's own
    // DirectDraw on Mali: they get CNC DDraw. DirectX 8/9/11 games keep the
    // computer's setting (DXVK).
    private static String pickWrapper(File exe) {
        java.util.Set<String> dlls = importedDlls(exe);
        if (!dlls.contains("ddraw.dll")) return null;
        for (String dll : new String[]{"d3d8.dll", "d3d9.dll", "d3d10.dll", "d3d11.dll", "dxgi.dll", "opengl32.dll", "d3dim.dll", "d3dim700.dll"}) {
            if (dlls.contains(dll)) return null;
        }
        return "cnc-ddraw";
    }

    // names of the DLLs listed in the .exe import table
    public static java.util.Set<String> importedDlls(File exe) {
        java.util.HashSet<String> result = new java.util.HashSet<>();
        try (java.io.RandomAccessFile file = new java.io.RandomAccessFile(exe, "r")) {
            int peOffset = readInt(file, 0x3c);
            if (readInt(file, peOffset) != 0x4550) return result;
            int sectionCount = readShort(file, peOffset + 6);
            int optionalSize = readShort(file, peOffset + 20);
            int optional = peOffset + 24;
            int magic = readShort(file, optional);
            int importRva = readInt(file, optional + (magic == 0x20b ? 120 : 104));
            if (importRva == 0) return result;
            int sections = optional + optionalSize;
            int[][] table = new int[sectionCount][];
            for (int i = 0; i < sectionCount; i++) {
                int at = sections + i * 40;
                table[i] = new int[]{readInt(file, at + 12), Math.max(readInt(file, at + 8), readInt(file, at + 16)), readInt(file, at + 20)};
            }
            long descriptor = rvaToOffset(table, importRva);
            for (int i = 0; descriptor > 0 && i < 256; i++, descriptor += 20) {
                int nameRva = readInt(file, descriptor + 12);
                if (nameRva == 0) break;
                long nameOffset = rvaToOffset(table, nameRva);
                if (nameOffset <= 0) continue;
                StringBuilder name = new StringBuilder();
                file.seek(nameOffset);
                for (int c; (c = file.read()) > 0 && name.length() < 64; ) name.append((char)c);
                result.add(name.toString().toLowerCase(Locale.ENGLISH));
            }
        }
        catch (Exception e) {}
        return result;
    }

    private static long rvaToOffset(int[][] sections, int rva) {
        for (int[] s : sections) if (rva >= s[0] && rva < s[0] + s[1]) return (long)rva - s[0] + s[2];
        return -1;
    }

    private static int readInt(java.io.RandomAccessFile file, long at) throws java.io.IOException {
        file.seek(at);
        int b0 = file.read(), b1 = file.read(), b2 = file.read(), b3 = file.read();
        return b0 | (b1 << 8) | (b2 << 16) | (b3 << 24);
    }

    private static int readShort(java.io.RandomAccessFile file, long at) throws java.io.IOException {
        file.seek(at);
        return file.read() | (file.read() << 8);
    }

    // ------------------------------------------------------------- tile
    private static View tile(Activity activity, Bitmap icon, String symbol, String label, float density,
                             View.OnClickListener onClick, View.OnLongClickListener onLongClick) {
        LinearLayout item = new LinearLayout(activity);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setGravity(Gravity.CENTER_HORIZONTAL);
        item.setPadding(dp(6, density), dp(8, density), dp(6, density), dp(8, density));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0xff0d0f11);
        bg.setStroke(dp(1, density), 0xff1f2a44);
        bg.setCornerRadius(dp(8, density));
        item.setBackground(bg);

        if (icon != null) {
            ImageView image = new ImageView(activity);
            image.setImageBitmap(icon);
            item.addView(image, new LinearLayout.LayoutParams(dp(52, density), dp(52, density)));
        }
        else {
            TextView sym = new TextView(activity);
            sym.setText(symbol != null ? symbol : "🎮");
            sym.setTextSize(symbol != null ? 34 : 30);
            sym.setTextColor(NAVY);
            sym.setTypeface(Typeface.DEFAULT_BOLD);
            sym.setGravity(Gravity.CENTER);
            item.addView(sym, new LinearLayout.LayoutParams(dp(52, density), dp(52, density)));
        }

        TextView text = new TextView(activity);
        text.setText(label);
        text.setTextColor(Color.WHITE);
        text.setTextSize(11);
        text.setGravity(Gravity.CENTER);
        text.setMaxLines(2);
        text.setEllipsize(TextUtils.TruncateAt.END);
        item.addView(text, new LinearLayout.LayoutParams(dp(78, density), LinearLayout.LayoutParams.WRAP_CONTENT));

        item.setOnClickListener(onClick);
        if (onLongClick != null) item.setOnLongClickListener(onLongClick);

        GridLayout.LayoutParams params = new GridLayout.LayoutParams();
        params.setMargins(dp(4, density), dp(4, density), dp(4, density), dp(4, density));
        item.setLayoutParams(params);
        return item;
    }

    private static int dp(int value, float density) {
        return Math.round(value * density);
    }
}
'''
NAVY = "#2a4bb5"


def patch_gaming_menu():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidGaming.java"), "w", encoding="utf-8") as f:
        f.write(GAMING_JAVA)
    edit(os.path.join(MAIN, "res", "menu", "container_popup_menu.xml"), [
        ('android:id="@+id/menu_item_file_manager" android:title="@string/file_manager" android:icon="@drawable/icon_popup_menu_file_manager"',
         'android:id="@+id/menu_item_file_manager" android:title="Gaming" android:icon="@drawable/icon_shortcut"'),
        ('android:title="@string/duplicate" android:icon="@drawable/icon_popup_menu_duplicate"',
         'android:title="Copy Container" android:icon="@drawable/icon_popup_menu_duplicate"'),
        ('android:id="@+id/menu_item_remove" android:title="@string/remove"',
         'android:id="@+id/menu_item_remove" android:title="Remove Container"'),
    ])
    edit(os.path.join(java, "ContainersFragment.java"), [(
        "                        activity.showFragment(new ContainerFileManagerFragment(container.id));\n",
        "                        com.winlator.core.WindroidGaming.show(activity, container);\n",
    )])
    # navy blue icons / accents (dark theme)
    edit(os.path.join(MAIN, "res", "values", "styles.xml"), [(
        '    <style name="AppThemeDark" parent="@style/AppThemeBase">\n        <item name="colorAccent">#0288d1</item>',
        f'    <style name="AppThemeDark" parent="@style/AppThemeBase">\n        <item name="colorAccent">{NAVY}</item>',
    )])
    log("computer menu: Gaming / Edit / Copy Container / Remove Container / Storage Info (navy)")


# ---------------------------------------------------------------------
# 17) Debug Logs also show DXVK's own messages (Winlator hides them)
# ---------------------------------------------------------------------
def patch_dxvk_logs():
    edit(os.path.join(MAIN, "java", "com", "winlator", "XServerDisplayActivity.java"), [(
        '        if (!enableWineDebug && preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false)) envVars.put("WINEDEBUG", "err+all,fixme-all");\n',
        '        if (!enableWineDebug && preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false)) envVars.put("WINEDEBUG", "err+all,fixme-all");\n'
        '        if (preferences.getBoolean(com.winlator.core.WindroidDebugLogs.PREF_KEY, false)) {\n'
        '            envVars.put("DXVK_LOG_LEVEL", "info");\n'
        '            envVars.put("DXVK_LOG_PATH", "C:/windroid_logs");\n'
        '        }\n',
    )])
    log("debug logs: DXVK messages on")


# ---------------------------------------------------------------------
# 18) "Controls" button with every on-screen gamepad: change what any
#     button does while playing (mouse first, then keys)
# ---------------------------------------------------------------------
CONTROLS_JAVA = r'''package com.winlator.core;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.TextView;

import com.winlator.inputcontrols.Binding;
import com.winlator.inputcontrols.ControlElement;
import com.winlator.inputcontrols.ControlsProfile;
import com.winlator.widget.InputControlsView;

import java.util.ArrayList;
import java.util.List;

// =====================================================================
//  Windroid Gaming - "Controls" button
//  Shown with every on-screen gamepad. Tap it, pick one of the gamepad's
//  buttons, then pick what it does: mouse first (1 = left click,
//  2 = wheel click, 3 = right click, wheel up / down), then every key.
//  The change is saved into the gamepad profile right away.
// =====================================================================
public abstract class WindroidControls {
    public static void attach(final Activity activity, FrameLayout rootView, final InputControlsView inputControlsView) {
        final float density = activity.getResources().getDisplayMetrics().density;
        final TextView button = new TextView(activity);
        button.setText("🎮 Controls");
        button.setTextColor(Color.WHITE);
        button.setTextSize(12);
        button.setPadding(dp(10, density), dp(4, density), dp(10, density), dp(4, density));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0x992a4bb5);
        bg.setCornerRadius(dp(12, density));
        button.setBackground(bg);
        button.setVisibility(View.GONE);
        button.setOnClickListener((v) -> chooseButton(activity, inputControlsView));

        FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        params.topMargin = dp(4, density);
        rootView.addView(button, params);

        // visible only while a gamepad is on the screen
        final Handler handler = new Handler(Looper.getMainLooper());
        handler.post(new Runnable() {
            @Override
            public void run() {
                if (activity.isFinishing()) return;
                boolean visible = inputControlsView.getProfile() != null && inputControlsView.isShowTouchscreenControls() && inputControlsView.getVisibility() == View.VISIBLE;
                button.setVisibility(visible ? View.VISIBLE : View.GONE);
                if (visible) button.bringToFront();
                handler.postDelayed(this, 1000);
            }
        });
    }

    // step 1: which button of the gamepad
    private static void chooseButton(final Activity activity, final InputControlsView inputControlsView) {
        final ControlsProfile profile = inputControlsView.getProfile();
        if (profile == null) return;
        final List<ControlElement> buttons = new ArrayList<>();
        ArrayList<String> labels = new ArrayList<>();
        for (ControlElement element : profile.getElements()) {
            if (element.getType() != ControlElement.Type.BUTTON) continue;
            buttons.add(element);
            Binding binding = element.getBindingAt(0);
            String name = element.getText() != null && !element.getText().isEmpty() ? element.getText() : binding.toString();
            labels.add(name + "   →   " + describe(binding));
        }
        if (buttons.isEmpty()) {
            AppUtils.showToast(activity, "This gamepad has no buttons to change");
            return;
        }
        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Controls - pick a button")
            .setItems(labels.toArray(new String[0]), (d, which) -> chooseAction(activity, inputControlsView, profile, buttons.get(which)))
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }

    // step 2: what the button does (mouse first, then keys)
    private static void chooseAction(final Activity activity, final InputControlsView inputControlsView, final ControlsProfile profile, final ControlElement element) {
        final List<Binding> actions = new ArrayList<>();
        actions.add(Binding.MOUSE_LEFT_BUTTON);
        actions.add(Binding.MOUSE_MIDDLE_BUTTON);
        actions.add(Binding.MOUSE_RIGHT_BUTTON);
        actions.add(Binding.MOUSE_SCROLL_UP);
        actions.add(Binding.MOUSE_SCROLL_DOWN);
        for (Binding binding : Binding.values()) {
            if (binding == Binding.NONE || binding.isMouse() || binding.name().startsWith("GAMEPAD_")) continue;
            actions.add(binding);
        }
        for (Binding binding : Binding.values()) if (binding.name().startsWith("GAMEPAD_")) actions.add(binding);
        actions.add(Binding.NONE);

        String[] labels = new String[actions.size()];
        for (int i = 0; i < labels.length; i++) labels[i] = (i + 1) + "   " + describe(actions.get(i));

        String name = element.getText() != null && !element.getText().isEmpty() ? element.getText() : element.getBindingAt(0).toString();
        new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Button " + name + " does...")
            .setItems(labels, (d, which) -> {
                element.setBindingAt(0, actions.get(which));
                profile.save();
                inputControlsView.invalidate();
                AppUtils.showToast(activity, name + " = " + describe(actions.get(which)));
            })
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }

    private static String describe(Binding binding) {
        switch (binding) {
            case MOUSE_LEFT_BUTTON: return "Mouse: left click";
            case MOUSE_MIDDLE_BUTTON: return "Mouse: wheel click";
            case MOUSE_RIGHT_BUTTON: return "Mouse: right click";
            case MOUSE_SCROLL_UP: return "Mouse: wheel up";
            case MOUSE_SCROLL_DOWN: return "Mouse: wheel down";
            case NONE: return "Nothing";
            default:
                return (binding.name().startsWith("GAMEPAD_") ? "Gamepad: " : "Key: ") + binding.toString();
        }
    }

    private static int dp(int value, float density) {
        return Math.round(value * density);
    }
}
'''


def patch_controls_button():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidControls.java"), "w", encoding="utf-8") as f:
        f.write(CONTROLS_JAVA)
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        "            com.winlator.core.WindroidTaskbar.attach(",
        "            com.winlator.core.WindroidControls.attach(this, rootView, inputControlsView);\n"
        "            com.winlator.core.WindroidTaskbar.attach(",
    )])
    log("Controls button on every on-screen gamepad")


# ---------------------------------------------------------------------
# 19) "Extra DXVK options" box in the computer settings: lines written at
#     the top of dxvk.conf (e.g. d3d9.floatEmulation = True), so DXVK fixes
#     can be tried without a new build
# ---------------------------------------------------------------------
def patch_dxvk_options():
    java = os.path.join(MAIN, "java", "com", "winlator")
    edit(os.path.join(MAIN, "res", "layout", "container_detail_fragment.xml"), [(
        '                        </RadioGroup>\n',
        '                        </RadioGroup>\n\n'
        '                        <TextView\n'
        '                            android:layout_width="wrap_content"\n'
        '                            android:layout_height="wrap_content"\n'
        '                            android:layout_marginTop="8dp"\n'
        '                            android:text="Extra DXVK options (one per line)" />\n\n'
        '                        <EditText\n'
        '                            android:id="@+id/ETWindroidDxvkOptions"\n'
        '                            android:layout_width="match_parent"\n'
        '                            android:layout_height="wrap_content"\n'
        '                            android:minLines="2"\n'
        '                            android:gravity="top|left"\n'
        '                            android:inputType="textMultiLine|textNoSuggestions"\n'
        '                            android:textSize="13sp"\n'
        '                            android:hint="d3d9.floatEmulation = True" />\n',
    )])
    edit(os.path.join(java, "ContainerDetailFragment.java"), [
        ("        final ImagePickerView ipvDesktopBackgroundImage = view.findViewById(R.id.IPVDesktopBackgroundImage);\n",
         "        ((android.widget.EditText)view.findViewById(R.id.ETWindroidDxvkOptions)).setText(isEditMode() ? container.getExtra(\"windroidDxvkOptions\", \"\") : \"\");\n"
         "        final ImagePickerView ipvDesktopBackgroundImage = view.findViewById(R.id.IPVDesktopBackgroundImage);\n"),
        ("                String desktopTheme = getDesktopTheme(view);\n",
         "                String desktopTheme = getDesktopTheme(view);\n"
         "                final String windroidDxvkOptions = ((android.widget.EditText)view.findViewById(R.id.ETWindroidDxvkOptions)).getText().toString().trim();\n"),
        ("                    container.setDesktopTheme(desktopTheme);\n                    container.saveData();\n",
         "                    container.setDesktopTheme(desktopTheme);\n"
         "                    container.putExtra(\"windroidDxvkOptions\", windroidDxvkOptions);\n"
         "                    container.saveData();\n"),
        ("                            this.container = container;\n",
         "                            this.container = container;\n"
         "                            container.putExtra(\"windroidDxvkOptions\", windroidDxvkOptions);\n"
         "                            container.saveData();\n"),
    ])
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        "                DXVKConfigDialog.setEnvVars(this, dxwrapperConfig, envVars);\n",
        "                DXVKConfigDialog.setEnvVars(this, dxwrapperConfig, envVars);\n"
        "                try {\n"
        "                    String windroidOptions = container.getExtra(\"windroidDxvkOptions\", \"\").trim();\n"
        "                    File windroidConf = new File(rootDir, RootFS.USER_CONFIG_PATH+\"/dxvk.conf\");\n"
        "                    if (!windroidOptions.isEmpty() && windroidConf.isFile()) {\n"
        "                        FileUtils.writeString(windroidConf, \"# Windroid: extra DXVK options\\n\" + windroidOptions + \"\\n\\n\" + FileUtils.readString(windroidConf));\n"
        "                        envVars.put(\"DXVK_CONFIG_FILE\", RootFS.getDosUserConfigPath()+\"\\\\dxvk.conf\");\n"
        "                    }\n"
        "                }\n"
        "                catch (Exception e) {}\n",
    )])
    log("computer settings: Extra DXVK options box")


# ---------------------------------------------------------------------
# 20) DXVK-Sarek (DXVK for older GPUs, Direct3D 3-11, zlib license) as a
#     built-in DXVK version "1.14.1", and "All files access" for games
# ---------------------------------------------------------------------
SAREK_VERSION = "1.14.1"
SAREK_URL = f"https://github.com/pythonlover02/dxvk-sarek/releases/download/v{SAREK_VERSION}/dxvk-sarek-{SAREK_VERSION}.tar.gz"
SAREK_SHA256 = "07a6d5d889e9810ce856511e853cd72d2f547ec12c0dc5d7049b32e4bfa05c25"


def patch_sarek():
    import hashlib, tarfile, urllib.request
    data = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(SAREK_URL, timeout=120) as r:
                data = r.read()
            break
        except Exception as e:
            log(f"Sarek download failed ({e}), retry {attempt + 1}")
    if data is None:
        sys.exit("[windroid] ERROR: could not download DXVK-Sarek")
    if hashlib.sha256(data).hexdigest() != SAREK_SHA256:
        sys.exit("[windroid] ERROR: DXVK-Sarek download has a wrong checksum")

    src = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    out = io.BytesIO()
    dst = tarfile.open(fileobj=out, mode="w", format=tarfile.GNU_FORMAT)
    for folder in ("system32", "syswow64"):
        info = tarfile.TarInfo("./" + folder)
        info.type, info.mode = tarfile.DIRTYPE, 0o755
        dst.addfile(info)
    count = 0
    for member in src.getmembers():
        parts = member.name.split("/")
        if member.isfile() and len(parts) == 4 and parts[1] == "build" and parts[3].endswith(".dll") and parts[3] != "ddraw.dll":
            folder = {"x64": "system32", "x32": "syswow64"}.get(parts[2])
            if not folder:
                continue
            payload = src.extractfile(member).read()
            info = tarfile.TarInfo(f"./{folder}/{parts[3]}")
            info.size, info.mode = len(payload), 0o644
            dst.addfile(info, io.BytesIO(payload))
            count += 1
    dst.close()
    if count < 8:   # 5 x64 + 5 x32 (ddraw.dll left out: D7VK must sit next to the game)
        sys.exit("[windroid] ERROR: DXVK-Sarek archive has an unexpected layout")
    target = os.path.join(MAIN, "assets", "dxwrapper", f"dxvk-{SAREK_VERSION}.tzst")
    proc = subprocess.run(["zstd", "-q", "-19", "-c"], input=out.getvalue(), stdout=subprocess.PIPE, check=True)
    with open(target, "wb") as f:
        f.write(proc.stdout)
    edit(os.path.join(MAIN, "java", "com", "winlator", "core", "GeneralComponents.java"), [(
        "items = new String[]{DefaultVersion.MINOR_DXVK, DefaultVersion.MAJOR_DXVK};",
        f'items = new String[]{{DefaultVersion.MINOR_DXVK, "{SAREK_VERSION}", DefaultVersion.MAJOR_DXVK}};',
    )])
    edit(os.path.join(MAIN, "java", "com", "winlator", "contentdialog", "AboutDialog.java"), [(
        '                "Windroid Gaming by Ahmed Elmhor - Made in Egypt",\n',
        '                "Windroid Gaming by Ahmed Elmhor - Made in Egypt",\n'
        '                "DXVK-Sarek (<a href=\\"https://github.com/pythonlover02/DXVK-Sarek\\">github.com/pythonlover02/DXVK-Sarek</a>)",\n',
    )])
    log(f"DXVK-Sarek {SAREK_VERSION} added as DXVK version {SAREK_VERSION} ({count} DLLs)")


def patch_storage_access():
    edit(os.path.join(MAIN, "AndroidManifest.xml"), [(
        '    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE"/>\n',
        '    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE"/>\n'
        '    <uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE"/>\n',
    )])
    edit(os.path.join(MAIN, "java", "com", "winlator", "MainActivity.java"), [(
        "        com.winlator.core.WindroidDebugLogs.installCrashHandler(this);\n",
        "        com.winlator.core.WindroidDebugLogs.installCrashHandler(this);\n"
        "        com.winlator.core.WindroidGaming.checkAllFilesAccess(this);\n",
    )])
    log("All files access asked at start (Android 11+)")


# ---------------------------------------------------------------------
# 21) DX Wrapper chooser (names + what each is for + blue check, DXVK-Sarek
#     as its own choice) and a calmer Desktop box: theme and wallpaper
#     pickers hidden (Dark + Windroid wallpaper stay the default)
# ---------------------------------------------------------------------
DXCHOOSER_JAVA = r'''package com.winlator.core;

import android.app.AlertDialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.SpinnerAdapter;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.Locale;

// =====================================================================
//  Windroid Gaming - DX Wrapper chooser
//  Tapping "DX Wrapper" opens a list with every translator, what it is
//  for, and a blue check on the one in use. DXVK-Sarek (DXVK for older
//  GPUs like Mali) is its own choice here: inside it is DXVK, version
//  SAREK. The name in use is written under the box.
// =====================================================================
public abstract class WindroidDXChooser {
    public static final String SAREK = "1.14.1";
    private static final int BLUE = 0xff2a4bb5;

    private static final String[][] CHOICES = {
        {"dxvk", "DXVK", "Direct3D 8 - 11 to Vulkan. The best choice for most games (GTA, PES)."},
        {"sarek", "DXVK-Sarek", "DXVK made for older GPUs like Mali. Direct3D 3 - 11, old games too. Try it when a game shows a black screen or closes."},
        {"wined3d", "WineD3D", "DirectX 1 - 11 to OpenGL. For old 3D games when DXVK does not work."},
        {"cnc-ddraw", "CNC DDraw", "DirectDraw for classic 2D games."},
        {"vkd3d", "VKD3D", "Direct3D 12 to Vulkan. New games only."},
    };

    public static void attach(final Spinner spinner, final View configView) {
        final Context context = spinner.getContext();
        final float density = context.getResources().getDisplayMetrics().density;

        // "In use: ..." under the box
        final TextView info = new TextView(context);
        info.setTextColor(BLUE);
        info.setTextSize(13);
        info.setTypeface(Typeface.DEFAULT_BOLD);
        info.setPadding(dp(4, density), dp(2, density), 0, dp(6, density));
        View row = (View)spinner.getParent();
        ViewGroup parent = (ViewGroup)row.getParent();
        parent.addView(info, parent.indexOfChild(row) + 1);
        spinner.postDelayed(() -> updateInfo(spinner, configView, info), 300);

        spinner.setOnTouchListener((v, event) -> {
            if (event.getAction() == MotionEvent.ACTION_UP) show(spinner, configView, info);
            return true;
        });
    }

    private static String current(Spinner spinner, View configView) {
        Object item = spinner.getSelectedItem();
        if (item == null) return "";
        String id = StringUtils.parseIdentifier(item);
        if (id.equals("dxvk") && SAREK.equals(new KeyValueSet(configView.getTag()).get("version"))) return "sarek";
        return id;
    }

    private static void updateInfo(Spinner spinner, View configView, TextView info) {
        String id = current(spinner, configView);
        for (String[] choice : CHOICES) {
            if (choice[0].equals(id)) {
                info.setText("✔ In use: " + choice[1] + (id.equals("sarek") ? " " + SAREK : ""));
                return;
            }
        }
        info.setText("");
    }

    private static void show(final Spinner spinner, final View configView, final TextView info) {
        final Context context = spinner.getContext();
        final float density = context.getResources().getDisplayMetrics().density;

        // only the wrappers this graphics driver offers (+ Sarek when DXVK is there)
        ArrayList<String> available = new ArrayList<>();
        SpinnerAdapter adapter = spinner.getAdapter();
        for (int i = 0; i < adapter.getCount(); i++) available.add(StringUtils.parseIdentifier(adapter.getItem(i)));
        if (available.contains("dxvk")) available.add("sarek");

        final AlertDialog[] dialog = {null};
        LinearLayout list = new LinearLayout(context);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(8, density), dp(8, density), dp(8, density), dp(8, density));
        String selected = current(spinner, configView);

        for (final String[] choice : CHOICES) {
            if (!available.contains(choice[0])) continue;
            boolean isSelected = choice[0].equals(selected);

            LinearLayout item = new LinearLayout(context);
            item.setOrientation(LinearLayout.HORIZONTAL);
            item.setGravity(Gravity.CENTER_VERTICAL);
            item.setPadding(dp(10, density), dp(10, density), dp(10, density), dp(10, density));

            LinearLayout texts = new LinearLayout(context);
            texts.setOrientation(LinearLayout.VERTICAL);
            TextView title = new TextView(context);
            title.setText(choice[1]);
            title.setTextSize(17);
            title.setTypeface(Typeface.DEFAULT_BOLD, Typeface.BOLD_ITALIC);
            title.setTextColor(isSelected ? BLUE : Color.WHITE);
            TextView description = new TextView(context);
            description.setText(choice[2]);
            description.setTextSize(13);
            description.setTextColor(0xffbbbbbb);
            texts.addView(title);
            texts.addView(description);
            item.addView(texts, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

            TextView check = new TextView(context);
            check.setText(isSelected ? "✔" : "");
            check.setTextSize(22);
            check.setTextColor(BLUE);
            check.setGravity(Gravity.CENTER);
            item.addView(check, new LinearLayout.LayoutParams(dp(36, density), ViewGroup.LayoutParams.WRAP_CONTENT));

            item.setOnClickListener((v) -> {
                select(spinner, configView, choice[0]);
                spinner.postDelayed(() -> updateInfo(spinner, configView, info), 400);
                if (dialog[0] != null) dialog[0].dismiss();
            });
            list.addView(item);

            View line = new View(context);
            line.setBackgroundColor(0xff2d3238);
            list.addView(line, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1));
        }

        ScrollView scrollView = new ScrollView(context);
        scrollView.addView(list);
        dialog[0] = new AlertDialog.Builder(context, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("DX Wrapper")
            .setView(scrollView)
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }

    private static void select(final Spinner spinner, final View configView, final String id) {
        final boolean sarek = id.equals("sarek");
        String target = sarek ? "dxvk" : id;
        final boolean wasSarek = SAREK.equals(new KeyValueSet(configView.getTag()).get("version"));
        SpinnerAdapter adapter = spinner.getAdapter();
        for (int i = 0; i < adapter.getCount(); i++) {
            if (StringUtils.parseIdentifier(adapter.getItem(i)).equals(target)) {
                spinner.setSelection(i);
                break;
            }
        }
        // the spinner's own listener resets the settings when the wrapper changes,
        // so the DXVK version is written a moment later
        spinner.postDelayed(() -> {
            if (!target.equals("dxvk")) return;
            KeyValueSet config = new KeyValueSet(configView.getTag());
            if (sarek) config.put("version", SAREK);
            else if (wasSarek) config.put("version", "");
            configView.setTag(config.toString());
        }, 250);
    }

    private static int dp(int value, float density) {
        return Math.round(value * density);
    }
}
'''


def patch_dx_chooser():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidDXChooser.java"), "w", encoding="utf-8") as f:
        f.write(DXCHOOSER_JAVA.replace('SAREK = "1.14.1"', f'SAREK = "{SAREK_VERSION}"'))
    edit(os.path.join(java, "ContainerDetailFragment.java"), [(
        '        vDXWrapperConfig.setTag(isEditMode() ? container.getDXWrapperConfig() : "");\n',
        '        vDXWrapperConfig.setTag(isEditMode() ? container.getDXWrapperConfig() : "");\n'
        '        com.winlator.core.WindroidDXChooser.attach(sDXWrapper, vDXWrapperConfig);\n',
    )])
    layout = os.path.join(MAIN, "res", "layout", "container_detail_fragment.xml")
    edit(layout, [
        ('                            android:layout_height="wrap_content"\n'
         '                            android:text="@string/theme" />\n',
         '                            android:layout_height="wrap_content"\n'
         '                            android:visibility="gone"\n'
         '                            android:text="@string/theme" />\n'),
        ('                            android:id="@+id/SWindroidTheme"\n',
         '                            android:id="@+id/SWindroidTheme"\n'
         '                            android:visibility="gone"\n'),
        ('                            android:layout_height="wrap_content"\n'
         '                            android:text="@string/background" />\n\n'
         '                        <LinearLayout\n'
         '                            android:layout_width="match_parent"\n',
         '                            android:layout_height="wrap_content"\n'
         '                            android:visibility="gone"\n'
         '                            android:text="@string/background" />\n\n'
         '                        <LinearLayout\n'
         '                            android:visibility="gone"\n'
         '                            android:layout_width="match_parent"\n'),
    ])
    log("DX Wrapper chooser with DXVK-Sarek; theme + wallpaper pickers hidden")


# ---------------------------------------------------------------------
# 22) Computer settings: tabs at the very top (black bar, selected tab in
#     navy), a new first tab "General" holds name / screen / drivers
# ---------------------------------------------------------------------
def patch_settings_tabs():
    layout = os.path.join(MAIN, "res", "layout", "container_detail_fragment.xml")
    with open(layout, encoding="utf-8") as f:
        text = f.read()
    tab_start = text.index("            <com.google.android.material.tabs.TabLayout")
    tab_end = text.index("            </com.google.android.material.tabs.TabLayout>\n") + len("            </com.google.android.material.tabs.TabLayout>\n")
    tabs = text[tab_start:tab_end]
    # first child of the page's main LinearLayout
    first = text.index("            <TextView", 0)
    general = text[first:tab_start]
    if "@string/name" not in general or "@string/show_fps" not in general:
        sys.exit("[windroid] ERROR: settings layout changed (General block)")
    tabs = (tabs.replace('android:background="@drawable/tab_layout_background"', 'android:background="#000000"')
                .replace('app:tabTextColor="?attr/tabTextColor"',
                         'app:tabTextColor="#9aa3ad"\n                app:tabSelectedTextColor="' + NAVY + '"\n                app:tabIndicatorColor="' + NAVY + '"')
                .replace('app:tabGravity="center"', 'app:tabGravity="start"')
                .replace('app:tabMode="auto"', 'app:tabMode="scrollable"')
                .replace('android:layout_marginTop="8dp"\n', ''))
    tabs = tabs.replace(">\n\n                <com.google.android.material.tabs.TabItem",
                        ">\n\n                <com.google.android.material.tabs.TabItem\n"
                        "                    android:layout_width=\"match_parent\"\n"
                        "                    android:layout_height=\"wrap_content\"\n"
                        "                    android:text=\"General\" />\n\n"
                        "                <com.google.android.material.tabs.TabItem", 1)
    wrapped = ("            <LinearLayout\n"
               "                android:id=\"@+id/LLTabGeneral\"\n"
               "                android:layout_width=\"match_parent\"\n"
               "                android:layout_height=\"wrap_content\"\n"
               "                android:orientation=\"vertical\">\n\n"
               + "\n".join(("    " + line) if line.strip() else line for line in general.rstrip("\n").split("\n"))
               + "\n            </LinearLayout>\n\n")
    text = text[:first] + tabs + "\n" + wrapped + text[tab_end:]
    with open(layout, "w", encoding="utf-8") as f:
        f.write(text)
    # fewer tabs, no empty pages: General + Wine Configuration on one page,
    # Environment Variables + Drives on one page
    for item in ('@string/wine_configuration', '@string/drives'):
        tab = ("                <com.google.android.material.tabs.TabItem\n"
               "                    android:layout_width=\"match_parent\"\n"
               "                    android:layout_height=\"wrap_content\"\n"
               f"                    android:text=\"{item}\" />\n")
        if text.count(tab) != 1:
            sys.exit(f"[windroid] ERROR: settings tab {item} changed")
        text = text.replace(tab, "").replace("\n\n\n", "\n\n")
    text = text.replace('android:text="@string/environment_variables" />', 'android:text="Variables &amp; Drives" />', 1)
    for layout_id, title in (("LLTabWineConfiguration", "Wine Configuration"), ("LLTabDrives", "Drives")):
        at = text.index(f'android:id="@+id/{layout_id}"')
        at = text.index(">\n", at) + 2
        text = text[:at] + ("\n                <TextView\n"
                            "                    android:layout_width=\"match_parent\"\n"
                            "                    android:layout_height=\"wrap_content\"\n"
                            "                    android:layout_marginTop=\"16dp\"\n"
                            "                    android:paddingLeft=\"16dp\"\n"
                            "                    android:paddingBottom=\"4dp\"\n"
                            "                    android:textStyle=\"bold\"\n"
                            "                    android:textSize=\"15sp\"\n"
                            f"                    android:textColor=\"{NAVY}\"\n"
                            f"                    android:text=\"{title}\" />\n") + text[at:]
    with open(layout, "w", encoding="utf-8") as f:
        f.write(text)
    edit(os.path.join(MAIN, "java", "com", "winlator", "ContainerDetailFragment.java"), [(
        "            if (tabResId == R.id.LLTabAdvanced) if ((byte)sWinVersion.getTag() == -1) WinVersions.loadSpinner(container, sWinVersion);\n"
        "        }, R.id.LLTabWineConfiguration, R.id.LLTabWinComponents, R.id.LLTabEnvVars, R.id.LLTabDrives, R.id.LLTabAdvanced);",
        "            view.findViewById(R.id.LLTabWineConfiguration).setVisibility(tabResId == R.id.LLTabGeneral ? View.VISIBLE : View.GONE);\n"
        "            view.findViewById(R.id.LLTabDrives).setVisibility(tabResId == R.id.LLTabEnvVars ? View.VISIBLE : View.GONE);\n"
        "            if (tabResId == R.id.LLTabAdvanced) if ((byte)sWinVersion.getTag() == -1) WinVersions.loadSpinner(container, sWinVersion);\n"
        "        }, R.id.LLTabGeneral, R.id.LLTabWinComponents, R.id.LLTabEnvVars, R.id.LLTabAdvanced);",
    )])
    log("computer settings: 4 tabs on top (General + Wine, Components, Variables & Drives, Advanced)")


# ---------------------------------------------------------------------
# 23) Game settings: every game keeps its own settings (separate from the
#     computer). In the game settings: DX Wrapper chooser (with
#     DXVK-Sarek) + a card "Save settings" / "Default settings".
#     Saved settings go to Download/Windroid/game_settings.json; put that
#     file in the GitHub project as game_settings.json and every build
#     carries the tested settings for everyone.
# ---------------------------------------------------------------------
GAMEDB_JAVA = r'''package com.winlator.core;

import android.app.Dialog;
import android.content.Context;
import android.os.Environment;
import android.text.format.DateFormat;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.winlator.container.Container;
import com.winlator.container.Shortcut;
import com.winlator.inputcontrols.InputControlsManager;

import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.util.Iterator;
import java.util.Locale;

// =====================================================================
//  Windroid Gaming - game settings database
//  "Save settings" (game settings) writes the game's working settings to
//      Download/Windroid/game_settings.json
//  Upload that file to the GitHub project (game_settings.json) and every
//  next build carries it: then any user taps "Default settings" (or just
//  adds the game in Gaming) and gets the same settings at once.
//  Games are matched by the name of their .exe file.
// =====================================================================
public abstract class WindroidGameDB {
    private static final String ASSET = "windroid/game_settings.json";
    private static final String[] KEYS = {"screenSize", "graphicsDriver", "graphicsDriverConfig", "dxwrapper", "dxwrapperConfig",
        "audioDriver", "audioDriverConfig", "forceFullscreen", "wincomponents", "envVars", "box64Preset", "controlsProfile",
        "dinputMapperType", "preferredInputApi", "execArgs", "windroidTurbo", "windroidTurboCpu", "windroidTurboRam", "windroidNoVideos", "box64Version", "windroidWinVersion", "windroidTexture16", "windroidRamGuard", "windroidTexHalf", "windroidFastExe", "windroidFps", "windroidOldGame", "windroidSpecial", "windroidTexStore", "windroidBox64Store"};

    public static File localFile() {
        File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "Windroid");
        return new File(dir, "game_settings.json");
    }

    public static String key(Shortcut shortcut) {
        String path = shortcut.path != null ? shortcut.path : "";
        int slash = Math.max(path.lastIndexOf('\\'), path.lastIndexOf('/'));
        return path.substring(slash + 1).trim().toLowerCase(Locale.ENGLISH);
    }

    private static JSONObject read(Context context) {
        JSONObject all = new JSONObject();
        try (InputStream in = context.getAssets().open(ASSET)) {
            byte[] data = new byte[in.available()];
            int n = 0;
            while (n < data.length) {
                int r = in.read(data, n, data.length - n);
                if (r < 0) break;
                n += r;
            }
            merge(all, new JSONObject(new String(data, 0, n, "UTF-8")));
        }
        catch (Exception e) {}
        try {
            File local = localFile();
            if (local.isFile()) merge(all, new JSONObject(FileUtils.readString(local)));
        }
        catch (Exception e) {}
        return all;
    }

    private static void merge(JSONObject into, JSONObject from) throws Exception {
        Iterator<String> keys = from.keys();
        while (keys.hasNext()) {
            String k = keys.next();
            into.put(k, from.get(k));
        }
    }

    // everything saved on this phone + what the app already carries, in one file
    public static File exportAll(Context context) throws Exception {
        JSONObject all = read(context);
        File dir = new File(localFile().getParentFile(), "GitHub");
        dir.mkdirs();
        File file = new File(dir, "game_settings.json");
        if (!FileUtils.writeString(file, all.toString(2))) throw new Exception("no access to Download");
        return file;
    }

    public static int count(File file) {
        try {
            return new JSONObject(FileUtils.readString(file)).length();
        }
        catch (Exception e) {
            return 0;
        }
    }

    public static JSONObject find(Context context, Shortcut shortcut) {
        String key = key(shortcut);
        if (key.isEmpty()) return null;
        return read(context).optJSONObject(key);
    }

    // ------------------------------------------------------------- save
    public static boolean save(Context context, Shortcut shortcut) {
        try {
            Container c = shortcut.container;
            JSONObject settings = new JSONObject();
            settings.put("screenSize", shortcut.getExtra("screenSize", c.getScreenSize()));
            settings.put("graphicsDriver", shortcut.getExtra("graphicsDriver", c.getGraphicsDriver()));
            settings.put("graphicsDriverConfig", shortcut.getExtra("graphicsDriverConfig", c.getGraphicsDriverConfig()));
            settings.put("dxwrapper", shortcut.getExtra("dxwrapper", c.getDXWrapper()));
            settings.put("dxwrapperConfig", shortcut.getExtra("dxwrapperConfig", c.getDXWrapperConfig()));
            settings.put("audioDriver", shortcut.getExtra("audioDriver", c.getAudioDriver()));
            settings.put("audioDriverConfig", shortcut.getExtra("audioDriverConfig", c.getAudioDriverConfig()));
            settings.put("wincomponents", shortcut.getExtra("wincomponents", c.getWinComponents()));
            settings.put("box64Preset", shortcut.getExtra("box64Preset", c.getBox64Preset()));
            for (String k : new String[]{"forceFullscreen", "envVars", "controlsProfile", "dinputMapperType", "preferredInputApi", "execArgs",
                                         "windroidTurbo", "windroidTurboCpu", "windroidTurboRam", "windroidNoVideos", "box64Version", "windroidWinVersion", "windroidTexture16", "windroidRamGuard", "windroidTexHalf", "windroidFastExe", "windroidFps", "windroidOldGame", "windroidSpecial", "windroidTexStore", "windroidBox64Store"}) {
                String value = shortcut.getExtra(k);
                if (!value.isEmpty()) settings.put(k, value);
            }

            JSONObject entry = new JSONObject();
            entry.put("game", shortcut.name);
            entry.put("tested", DateFormat.format("yyyy-MM-dd", System.currentTimeMillis()).toString());
            entry.put("phone", android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL);
            entry.put("settings", settings);

            File file = localFile();
            file.getParentFile().mkdirs();
            JSONObject local = file.isFile() ? new JSONObject(FileUtils.readString(file)) : new JSONObject();
            local.put(key(shortcut), entry);
            return FileUtils.writeString(file, local.toString(2));
        }
        catch (Exception e) {
            return false;
        }
    }

    // ------------------------------------------------------------- apply
    public static boolean apply(Context context, Shortcut shortcut) {
        JSONObject entry = find(context, shortcut);
        if (entry == null) return false;
        JSONObject settings = entry.optJSONObject("settings");
        if (settings == null) return false;
        InputControlsManager controls = null;
        for (String k : KEYS) {
            String value = settings.has(k) ? settings.optString(k, null) : null;
            if (k.equals("controlsProfile") && value != null) {
                try {
                    if (controls == null) controls = new InputControlsManager(context);
                    if (controls.getProfile(Integer.parseInt(value)) == null) value = null;
                }
                catch (Exception e) {
                    value = null;
                }
            }
            shortcut.putExtra(k, value);
        }
        shortcut.saveData();
        return true;
    }

    // ------------------------------------------------------------- the card in game settings
    public static void addCard(final Dialog dialog, ViewGroup content, final Shortcut shortcut, final Runnable confirm, final Runnable reopen) {
        final Context context = dialog.getContext();
        float density = context.getResources().getDisplayMetrics().density;
        LinearLayout card = new LinearLayout(context);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(Math.round(8 * density), Math.round(8 * density), Math.round(8 * density), Math.round(8 * density));
        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
        bg.setColor(0xff0d0f11);
        bg.setStroke(Math.round(density), 0xff2a4bb5);
        bg.setCornerRadius(8 * density);
        card.setBackground(bg);

        final JSONObject entry = find(context, shortcut);
        TextView info = new TextView(context);
        info.setTextColor(0xffbbbbbb);
        info.setTextSize(12);
        info.setText(entry != null
            ? "⭐ Tested settings found for " + key(shortcut) + " (" + entry.optString("tested") + ", " + entry.optString("phone") + ")"
            : "No tested settings for " + key(shortcut) + " yet. When the game works, tap Save settings.");
        card.addView(info);

        LinearLayout row = new LinearLayout(context);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);

        Button save = new Button(context);
        save.setText("💾 Save settings");
        save.setAllCaps(false);
        save.setOnClickListener((v) -> {
            confirm.run();
            boolean ok = save(context, shortcut);
            AppUtils.showToast(context, ok ? "Saved to Download/Windroid/game_settings.json" : "Could not save the settings");
            dialog.dismiss();
        });
        row.addView(save, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        Button defaults = new Button(context);
        defaults.setText("⭐ Default settings");
        defaults.setAllCaps(false);
        defaults.setEnabled(entry != null);
        defaults.setOnClickListener((v) -> {
            if (apply(context, shortcut)) {
                AppUtils.showToast(context, "Tested settings applied");
                dialog.dismiss();
                if (reopen != null) reopen.run();
            }
        });
        row.addView(defaults, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        card.addView(row);

        // Turbo (saved with the game, and with "Save settings")
        final Button turbo = new Button(context);
        turbo.setText(WindroidTurbo.label(shortcut));
        turbo.setAllCaps(false);
        turbo.setTextColor(WindroidTurbo.isOn(shortcut) ? 0xffffd54f : 0xffffffff);
        turbo.setOnClickListener((v) -> WindroidTurbo.showDialog(context, shortcut, () -> {
            turbo.setText(WindroidTurbo.label(shortcut));
            turbo.setTextColor(WindroidTurbo.isOn(shortcut) ? 0xffffd54f : 0xffffffff);
        }));
        card.addView(turbo, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // game videos on / off (for videos Wine can't play)
        final Button videos = new Button(context);
        final Runnable showVideos = () -> videos.setText(WindroidTurbo.videosOff(shortcut) ? "\uD83C\uDFAC Game videos: OFF (skipped)" : "\uD83C\uDFAC Game videos: ON");
        showVideos.run();
        videos.setAllCaps(false);
        videos.setOnClickListener((v) -> {
            shortcut.putExtra(WindroidTurbo.KEY_NO_VIDEOS, WindroidTurbo.videosOff(shortcut) ? null : "1");
            shortcut.saveData();
            showVideos.run();
        });
        card.addView(videos, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // Box64 version for this game (the translator of the game's code)
        final Button box64 = new Button(context);
        final Runnable showBox64 = () -> {
            String v = shortcut.getExtra(WindroidTurbo.KEY_BOX64_VERSION);
            box64.setText("\uD83E\uDDE9 Box64 version: " + (v.isEmpty() ? "same as Settings" : v));
        };
        showBox64.run();
        box64.setAllCaps(false);
        box64.setOnClickListener((v) -> {
            final String[] versions = {"", com.winlator.core.DefaultVersion.BOX64, "0.4.5"};
            final String[] names = {"Same as Settings", "0.3.6 (Winlator 11, tested)", "0.4.5 (newer: faster from the 2nd start)"};
            String current = shortcut.getExtra(WindroidTurbo.KEY_BOX64_VERSION);
            int checked = 0;
            for (int i = 0; i < versions.length; i++) if (versions[i].equals(current)) checked = i;
            new android.app.AlertDialog.Builder(context, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle("\uD83E\uDDE9 Box64 version for " + shortcut.name)
                .setSingleChoiceItems(names, checked, (d, which) -> {
                    shortcut.putExtra(WindroidTurbo.KEY_BOX64_VERSION, versions[which].isEmpty() ? null : versions[which]);
                    shortcut.saveData();
                    showBox64.run();
                    d.dismiss();
                })
                .show();
        });
        card.addView(box64, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // Windows version for this game
        final Button windows = new Button(context);
        final Runnable showWindows = () -> windows.setText("\uD83E\uDE9F Windows version: " + WindroidTurbo.winName(shortcut));
        showWindows.run();
        windows.setAllCaps(false);
        windows.setOnClickListener((v) -> {
            String current = shortcut.getExtra(WindroidTurbo.KEY_WIN_VERSION);
            int checked = 0;
            for (int i = 0; i < WindroidTurbo.WIN_VERSIONS.length; i++) if (WindroidTurbo.WIN_VERSIONS[i].equals(current)) checked = i;
            new android.app.AlertDialog.Builder(context, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle("\uD83E\uDE9F Windows version for " + shortcut.name)
                .setSingleChoiceItems(WindroidTurbo.WIN_NAMES, checked, (d, which) -> {
                    shortcut.putExtra(WindroidTurbo.KEY_WIN_VERSION, WindroidTurbo.WIN_VERSIONS[which].isEmpty() ? null : WindroidTurbo.WIN_VERSIONS[which]);
                    shortcut.saveData();
                    showWindows.run();
                    d.dismiss();
                })
                .show();
        });
        card.addView(windows, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = Math.round(8 * density);
        card.setTag("windroid");   // goes to the Special Settings tab
        content.addView(card, 0, params);
    }
}
'''


def patch_game_settings():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidGameDB.java"), "w", encoding="utf-8") as f:
        f.write(GAMEDB_JAVA)
    path = os.path.join(java, "contentdialog", "ShortcutSettingsDialog.java")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    n = text.count("final Context context = fragment.getContext();")
    if n != 2:
        sys.exit(f"[windroid] ERROR: ShortcutSettingsDialog changed ({n} context lines)")
    text = text.replace("final Context context = fragment.getContext();", "final Context context = getContext();")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    edit(path, [
        ("        createContentView();\n    }\n",
         "        createContentView();\n    }\n\n"
         "    // Windroid: game settings opened from Gaming (no Shortcuts screen behind)\n"
         "    public ShortcutSettingsDialog(Context context, Shortcut shortcut) {\n"
         "        super(context, R.layout.shortcut_settings_dialog);\n"
         "        this.fragment = null;\n"
         "        this.shortcut = shortcut;\n"
         "        setTitle(shortcut.name);\n"
         "        setIcon(R.drawable.icon_settings);\n"
         "        createContentView();\n"
         "    }\n"),
        ("        fragment.refreshContent();", "        if (fragment != null) fragment.refreshContent();"),
        ("        setOnConfirmCallback(() -> {\n            String name = etName.getText().toString().trim();",
         "        final Runnable windroidConfirm = () -> {\n            String name = etName.getText().toString().trim();"),
        ("                shortcut.saveData();\n            }\n        });\n    }\n",
         "                shortcut.saveData();\n            }\n        };\n"
         "        setOnConfirmCallback(windroidConfirm);\n"
         "        com.winlator.core.WindroidGameDB.addCard(this, findViewById(R.id.LLContent), shortcut, windroidConfirm,\n"
         "            () -> (fragment != null ? new ShortcutSettingsDialog(fragment, shortcut) : new ShortcutSettingsDialog(getContext(), shortcut)).show());\n"
         "        com.winlator.core.WindroidDXChooser.attach(sDXWrapper, vDXWrapperConfig);\n"
         "    }\n"),
    ])
    # tested settings shipped with the app
    assets = os.path.join(MAIN, "assets", "windroid")
    os.makedirs(assets, exist_ok=True)
    src = os.path.join(HERE, "game_settings.json")
    data = {}
    if os.path.isfile(src):
        with open(src, encoding="utf-8") as f:
            data = json.load(f)
    with open(os.path.join(assets, "game_settings.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    log(f"game settings: Save / Default card + DX chooser; {len(data)} tested game(s) built in")


# ---------------------------------------------------------------------
# 24) Turbo (per game): fastest cores (CPU %), RAM target, Box64
#     Performance, bigger graphics memory, background apps closed,
#     Android game mode + performance hint, screen on.
# ---------------------------------------------------------------------
TURBO_JAVA = r'''package com.winlator.core;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

import com.winlator.box64.Box64Preset;
import com.winlator.container.Shortcut;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

// =====================================================================
//  Windroid Gaming - Turbo (per game)
//  Nothing can add processor or RAM to a phone. Turbo gives the game
//  as much of the phone as it can:
//    - the processor: the game runs on the fastest cores (the share you
//      choose, 80% by default; the rest keeps Android smooth), Box64 on
//      "Performance", and Android is asked for full speed (performance
//      hint) and keeps the CPU awake
//    - the RAM: apps in the background are closed before the game starts,
//      32-bit games may use up to 4 GB (large address aware), and the
//      game sees a bigger graphics memory (half of the RAM you choose)
//    - Android knows Windroid is a game (game mode / XArena) and the
//      screen stays on
// =====================================================================
public abstract class WindroidTurbo {
    public static final String KEY = "windroidTurbo";
    public static final String KEY_CPU = "windroidTurboCpu";
    public static final String KEY_RAM = "windroidTurboRam";
    private static final int[] RAM_CHOICES = {2, 3, 4, 6};

    private static PowerManager.WakeLock wakeLock;
    private static Object hintSession;
    private static volatile boolean running;

    // ------------------------------------------------------------- Special Settings (per game)
    // The blue switch on top of the "Special Settings" tab: when it is off, nothing
    // Windroid adds is used for this game (it runs like plain Winlator).
    // Games set up before the switch existed keep working: they count as on.
    public static final String KEY_SPECIAL = "windroidSpecial";
    public static final String KEY_TEX_STORE = "windroidTexStore";      // blue dot: keep decoded textures for this game
    public static final String KEY_BOX64_STORE = "windroidBox64Store";  // blue dot: keep Box64 translations for this game

    public static boolean special(Shortcut shortcut) {
        if (shortcut == null) return false;
        String v = shortcut.getExtra(KEY_SPECIAL);
        if ("1".equals(v)) return true;
        if ("0".equals(v)) return false;
        for (String k : new String[]{KEY, KEY_TEXTURE16, KEY_NO_VIDEOS, KEY_BOX64_VERSION, KEY_WIN_VERSION})
            if (!shortcut.getExtra(k).isEmpty()) return true;
        return false;
    }

    // what the checkbox says (without the master switch)
    public static boolean raw(Shortcut shortcut, String key, boolean onByDefault) {
        if (shortcut == null) return false;
        String v = shortcut.getExtra(key);
        return onByDefault ? !"0".equals(v) : "1".equals(v);
    }

    public static boolean texStore(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_TEX_STORE, false);
    }

    public static boolean box64Store(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_BOX64_STORE, false);
    }

    // this game's own texture store (Android may empty the app's cache folder,
    // so it lives with the app's files, one folder per game)
    public static File texStoreDir(Context context, Shortcut shortcut) {
        String exe = shortcut != null && shortcut.path != null ? new File(shortcut.path.replace('\\', '/')).getName().toLowerCase(Locale.ENGLISH) : "game";
        return new File(context.getFilesDir(), "texstore/" + exe.replaceAll("[^a-z0-9._-]", "_"));
    }

    public static boolean isOn(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY, false);
    }

    public static int cpuPercent(Shortcut shortcut) {
        try {
            return Math.max(30, Math.min(100, Integer.parseInt(shortcut.getExtra(KEY_CPU, "80"))));
        }
        catch (Exception e) {
            return 80;
        }
    }

    public static int ramGB(Shortcut shortcut) {
        try {
            return Math.max(1, Math.min(16, Integer.parseInt(shortcut.getExtra(KEY_RAM, "4"))));
        }
        catch (Exception e) {
            return 4;
        }
    }

    public static String label(Shortcut shortcut) {
        return isOn(shortcut) ? "⚡ Turbo: ON  (" + cpuPercent(shortcut) + "% CPU, " + ramGB(shortcut) + " GB)" : "⚡ Turbo: OFF";
    }

    // ------------------------------------------------------------- processor
    public static int coreCount() {
        int count = 0;
        while (new File("/sys/devices/system/cpu/cpu" + count).isDirectory()) count++;
        return Math.max(count, Runtime.getRuntime().availableProcessors());
    }

    private static long maxFreq(int cpu) {
        try {
            return Long.parseLong(FileUtils.readString(new File("/sys/devices/system/cpu/cpu" + cpu + "/cpufreq/cpuinfo_max_freq")).trim());
        }
        catch (Exception e) {
            return 0;
        }
    }

    public static int coresFor(int percent) {
        int total = coreCount();
        return Math.max(1, Math.min(total, Math.round(total * percent / 100f)));
    }

    // the fastest cores first (big cores), e.g. "2,3,4,5,6,7"
    public static String cpuList(int percent) {
        int total = coreCount();
        Integer[] cpus = new Integer[total];
        final long[] freq = new long[total];
        for (int i = 0; i < total; i++) {
            cpus[i] = i;
            freq[i] = maxFreq(i);
        }
        Arrays.sort(cpus, (a, b) -> freq[a] != freq[b] ? Long.compare(freq[b], freq[a]) : Integer.compare(b, a));
        List<Integer> chosen = new ArrayList<>(Arrays.asList(cpus).subList(0, coresFor(percent)));
        java.util.Collections.sort(chosen);
        StringBuilder sb = new StringBuilder();
        for (int cpu : chosen) sb.append(sb.length() > 0 ? "," : "").append(cpu);
        return sb.toString();
    }

    // ------------------------------------------------------------- launch hooks
    public static String box64Preset(Shortcut shortcut, String preset) {
        return isOn(shortcut) ? Box64Preset.PERFORMANCE : preset;
    }

    public static final String KEY_FPS = "windroidFps";

    public static boolean fpsCounter(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_FPS, true);
    }

    // Old games (1995-2002, Road Rash...): Box64 runs them exactly like a real old PC
    // instead of fast: real x87 rounding and precision (fast rounding turns a float
    // into a wrong whole number -> a wrong address -> "page fault"), a 1 GHz time
    // counter (old games measure the CPU with it), one CPU core, careful flags.
    public static final String KEY_OLD_GAME = "windroidOldGame";

    public static boolean oldGame(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_OLD_GAME, false);
    }

    public static void envVars(Shortcut shortcut, EnvVars envVars) {
        if (oldGame(shortcut)) {
            String[][] fixes = {{"BOX64_DYNAREC_FASTROUND", "0"}, {"BOX64_DYNAREC_FASTNAN", "0"}, {"BOX64_DYNAREC_X87DOUBLE", "1"},
                                {"BOX64_DYNAREC_SAFEFLAGS", "2"}, {"BOX64_DYNAREC_STRONGMEM", "1"}, {"BOX64_DYNAREC_BIGBLOCK", "0"},
                                {"BOX64_DYNAREC_CALLRET", "0"}, {"BOX64_RDTSC_1GHZ", "1"}, {"BOX64_MAXCPU", "1"},
                                {"WINE_CPU_TOPOLOGY", "1:0"}, {"WINE_LARGE_ADDRESS_AWARE", "0"}};
            for (String[] f : fixes) envVars.put(f[0], f[1]);
            WindroidDebugLogs.note("old game fixes ON (exact x87 math, 1 GHz timer, one CPU core)");
        }
        if (fpsCounter(shortcut) && !envVars.has("DXVK_HUD")) envVars.put("DXVK_HUD", "fps");   // the game's own frame counter
        if (!isOn(shortcut)) return;
        if (ramGB(shortcut) >= 3 && !envVars.has("WINE_LARGE_ADDRESS_AWARE")) envVars.put("WINE_LARGE_ADDRESS_AWARE", "1");
    }

    // the decoded-texture store, for every game (not only Turbo): as big as the
    // phone allows, up to 8 GB (Winlator: 256 MB, PES 2021 filled 3 GB)
    private static void textureStore(Activity activity, Shortcut shortcut, KeyValueSet graphicsDriverConfig) {
        if (graphicsDriverConfig == null) return;
        if (!texStore(shortcut)) {
            graphicsDriverConfig.put("imageCacheSize", "0");   // this game keeps nothing
            try { android.system.Os.unsetenv("WINDROID_TEXSTORE_DIR"); } catch (Throwable e) {}
            return;
        }
        File dir = texStoreDir(activity, shortcut);
        dir.mkdirs();
        try { android.system.Os.setenv("WINDROID_TEXSTORE_DIR", dir.getPath(), true); } catch (Throwable e) {}
        long freeMB = 0;
        try {
            android.os.StatFs fs = new android.os.StatFs(activity.getCacheDir().getPath());
            freeMB = fs.getAvailableBytes() >> 20;
        }
        catch (Throwable e) {}
        long cacheMB = Math.max(256, Math.min(8192, freeMB / 4));   // half-size textures are stored apart: room for both
        graphicsDriverConfig.put("imageCacheSize", String.valueOf(cacheMB));
        WindroidDebugLogs.note("texture store up to " + cacheMB + " MB (phone storage free " + freeMB + " MB)");
    }

    // Quick exit (red X on the taskbar): no waiting for the game to close itself.
    // If this game keeps its Box64 translations they are written first (2 seconds).
    public static void quickExit(final Activity activity, final Runnable exit) {
        if (box64StoreOn && quietSave() && gameExe != null) {
            android.widget.Toast.makeText(activity, "Saving translations...", android.widget.Toast.LENGTH_SHORT).show();
            new Thread(() -> {
                saveTranslations("quick exit");
                try { Thread.sleep(2000); } catch (InterruptedException e) {}
                activity.runOnUiThread(exit);
            }).start();
        }
        else exit.run();
    }

    // Exit from the side menu: Windows programs are closed the normal way first,
    // so Box64 writes its translations (DynaCache) to the phone; a hard stop
    // (or a crash) loses them
    public static void exitCleanly(final Activity activity, final com.winlator.winhandler.WinHandler winHandler,
                                   final com.winlator.xserver.XServer xServer, final Runnable exit) {
        final Handler handler = new Handler(Looper.getMainLooper());
        final Runnable endSession = () -> {
            try {
                winHandler.exec("wineboot -e -f");
            }
            catch (Throwable e) {}
            handler.postDelayed(exit, 5000);
        };
        try {
            final String exe = gameExe;
            if (exe == null || gameThreads(exe).length == 0) {
                AppUtils.showToast(activity, "Saving translations...");
                endSession.run();
                return;
            }
            // 1) save the translations now (the game may not close by itself)
            AppUtils.showToast(activity, "Saving translations... (8 seconds)");
            new Thread(() -> saveTranslations("Exit")).start();
            // 2) Alt+F4: the game closes itself the normal way
            final Runnable altF4 = () -> {
                xServer.injectKeyPress(com.winlator.xserver.XKeycode.KEY_ALT_L);
                xServer.injectKeyPress(com.winlator.xserver.XKeycode.KEY_F4);
                xServer.injectKeyRelease(com.winlator.xserver.XKeycode.KEY_F4);
                xServer.injectKeyRelease(com.winlator.xserver.XKeycode.KEY_ALT_L);
            };
            // 3) wait until the game is gone (20 s at most), 4) end the Windows session
            final long start = System.currentTimeMillis() + 8000;
            handler.postDelayed(altF4, 8000);
            handler.postDelayed(new Runnable() {
                @Override
                public void run() {
                    boolean alive = gameThreads(exe).length > 0;
                    if (alive && System.currentTimeMillis() - start < 20000) handler.postDelayed(this, 1000);
                    else {
                        WindroidDebugLogs.note(alive ? "exit: the game did not close with Alt+F4 (it is stopped; translations were saved before)" : "exit: the game closed itself");
                        endSession.run();
                    }
                }
            }, 9500);
        }
        catch (Throwable e) {
            exit.run();
        }
    }

    // ------------------------------------------------------------- saving Box64 translations
    // Box64 writes its translations (DynaCache) when a program ends normally, or
    // when it gets the signal SIGQUIT (3). A game that crashes or is stopped
    // loses them - so it never got past the same point. Windroid sends SIGQUIT:
    //   - when the game crashes (Wine starts its debugger): progress is kept
    //   - when you press Exit, before closing the game
    // so every run continues from where the last one stopped.
    private static volatile boolean watching;
    private static volatile boolean savedAfterCrash;

    private static int[] gamePids(String exe) {
        ArrayList<Integer> pids = new ArrayList<>();
        int uid = android.os.Process.myUid(), self = android.os.Process.myPid();
        File[] procs = new File("/proc").listFiles();
        if (procs == null || exe == null) return new int[0];
        for (File proc : procs) {
            String name = proc.getName();
            if (!name.matches("\\d+") || Integer.parseInt(name) == self) continue;
            try {
                String status = FileUtils.readString(new File(proc, "status"));
                if (status == null || !status.matches("(?s).*\\nUid:\\s+" + uid + "\\s.*")) continue;
                String cmdline = FileUtils.readString(new File(proc, "cmdline"));
                if (cmdline == null) continue;
                String lower = cmdline.toLowerCase(Locale.ENGLISH);
                if (lower.contains(exe) && !lower.contains("winedbg")) pids.add(Integer.parseInt(name));
            }
            catch (Throwable e) {}
        }
        int[] result = new int[pids.size()];
        for (int i = 0; i < result.length; i++) result[i] = pids.get(i);
        return result;
    }

    private static boolean winedbgRunning() {
        int uid = android.os.Process.myUid();
        File[] procs = new File("/proc").listFiles();
        if (procs == null) return false;
        for (File proc : procs) {
            if (!proc.getName().matches("\\d+")) continue;
            try {
                String cmdline = FileUtils.readString(new File(proc, "cmdline"));
                if (cmdline == null || !cmdline.toLowerCase(Locale.ENGLISH).contains("winedbg")) continue;
                String status = FileUtils.readString(new File(proc, "status"));
                if (status != null && status.matches("(?s).*\\nUid:\\s+" + uid + "\\s.*")) return true;
            }
            catch (Throwable e) {}
        }
        return false;
    }

    // SIGQUIT to the game: Box64 writes everything it translated so far
    public static boolean saveTranslations(String why) {
        int[] pids = gamePids(gameExe);
        for (int pid : pids) {
            try {
                android.os.Process.sendSignal(pid, 3);
            }
            catch (Throwable e) {}
        }
        if (pids.length > 0 && why != null) WindroidDebugLogs.note("Box64 translations saved (" + why + ")");
        return pids.length > 0;
    }

    // which parts of the game's .exe are read from the file (Box64 can only save those)
    private static void noteExeMapping() {
        try {
            int[] pids = gamePids(gameExe);
            for (int pid : pids) {
                String maps = FileUtils.readString(new File("/proc/" + pid + "/maps"));
                if (maps == null) continue;
                StringBuilder sb = new StringBuilder();
                int n = 0;
                for (String l : maps.split("\n")) {
                    if (!l.toLowerCase(Locale.ENGLISH).contains(gameExe)) continue;
                    if (n++ < 12) sb.append("\n      ").append(l.replaceAll("\\s+", " "));
                }
                if (n > 0) {
                    WindroidDebugLogs.note("game .exe in memory (pid " + pid + ", " + n + " parts from the file):" + sb);
                    return;
                }
            }
            WindroidDebugLogs.note("game .exe in memory: no part comes from the file (" + pids.length + " processes)");
        }
        catch (Throwable e) {}
    }

    private static final int AUTOSAVE_TICKS = 30;   // 30 x 2 s = every minute
    private static volatile int watchTicks, autoSaves;
    private static volatile boolean autosaveTold;
    private static volatile int guardTicks;

    private static void startCrashWatch() {
        watching = gameExe != null;
        savedAfterCrash = false;
        watchTicks = 0;
        autoSaves = 0;
        autosaveTold = false;
        quietState = -1;
        if (!watching) return;
        final Handler handler = new Handler(Looper.getMainLooper());
        handler.postDelayed(new Runnable() {
            @Override
            public void run() {
                if (!watching) return;
                if (watchTicks == 0 && !autosaveTold && box64StoreOn) {
                    autosaveTold = true;
                    final boolean on = quietSave();
                    new Thread(() -> WindroidDebugLogs.note(on
                        ? "Box64 autosave ON: translations are written every minute (game processes now: " + gamePids(gameExe).length + ")"
                        : "Box64 autosave OFF: needs Box64 0.4.5 (Windroid build) - now: " + (usedBox64.isEmpty() ? "unknown" : usedBox64))).start();
                }
                final boolean autosave = box64StoreOn && quietSave() && (++watchTicks % AUTOSAVE_TICKS == 0);
                final boolean guard = (++guardTicks % 15 == 0);
                new Thread(() -> {
                    if (guard) guardTick();
                    if (!savedAfterCrash && winedbgRunning() && saveTranslations("the game crashed - its progress is kept for the next start")) savedAfterCrash = true;
                    else if (autosave && !savedAfterCrash) {
                        // every minute: Box64 writes what it translated so far, the game keeps running
                        int minute = watchTicks / AUTOSAVE_TICKS;
                        if (saveTranslations(minute == 1 || minute % 5 == 0 ? "auto, minute " + minute : null)) autoSaves++;
                        if (minute == 1) noteExeMapping();
                        else if (minute == 1) WindroidDebugLogs.note("Box64 autosave: the game process was not found (" + gameExe + ")");
                    }
                }).start();
                handler.postDelayed(this, 2000);
            }
        }, 10000);
    }

    // ------------------------------------------------------------- the panel in Game settings
    // [x] Special settings (heavy game)  +  two store bars (Box64 translations, decoded textures)
    // Game settings: tabs  General | Special Settings | Win Components | Environment Variables | Advanced
    //   General          = name, screen size, graphics, DX wrapper, audio (the settings above the tabs)
    //   Special Settings = everything Windroid adds (Save/Default, Turbo, videos, Box64, Windows, the panel)
    private static LinearLayout arrangeTabs(Context context, android.view.ViewGroup content, final com.google.android.material.tabs.TabLayout tabLayout) {
        LinearLayout specialPage = null;
        try {
            final int[] oldTabs = {com.winlator.R.id.LLTabWinComponents, com.winlator.R.id.LLTabEnvVars, com.winlator.R.id.LLTabAdvanced};
            final LinearLayout general = new LinearLayout(context), special = new LinearLayout(context);
            general.setOrientation(LinearLayout.VERTICAL);
            special.setOrientation(LinearLayout.VERTICAL);
            List<android.view.View> move = new ArrayList<>();
            for (int i = 0; i < content.getChildCount(); i++) {
                android.view.View child = content.getChildAt(i);
                int id = child.getId();
                if (child == tabLayout || id == oldTabs[0] || id == oldTabs[1] || id == oldTabs[2]) continue;
                move.add(child);
            }
            for (android.view.View child : move) {
                android.view.ViewGroup.LayoutParams lp = child.getLayoutParams();
                content.removeView(child);
                ("windroid".equals(child.getTag()) ? special : general).addView(child, lp);
            }
            content.removeView(tabLayout);
            content.addView(tabLayout, 0);
            content.addView(general, 1, new LinearLayout.LayoutParams(-1, -2));
            content.addView(special, 2, new LinearLayout.LayoutParams(-1, -2));
            specialPage = special;

            tabLayout.addTab(tabLayout.newTab().setText("General"), 0);
            tabLayout.addTab(tabLayout.newTab().setText("Special Settings"), 1);
            tabLayout.setTabMode(com.google.android.material.tabs.TabLayout.MODE_SCROLLABLE);
            final android.view.View[] pages = {general, special, content.findViewById(oldTabs[0]), content.findViewById(oldTabs[1]), content.findViewById(oldTabs[2])};
            tabLayout.clearOnTabSelectedListeners();
            tabLayout.addOnTabSelectedListener(new com.google.android.material.tabs.TabLayout.OnTabSelectedListener() {
                @Override
                public void onTabSelected(com.google.android.material.tabs.TabLayout.Tab tab) {
                    for (int i = 0; i < pages.length; i++)
                        if (pages[i] != null) pages[i].setVisibility(i == tab.getPosition() ? android.view.View.VISIBLE : android.view.View.GONE);
                }

                @Override
                public void onTabUnselected(com.google.android.material.tabs.TabLayout.Tab tab) {}

                @Override
                public void onTabReselected(com.google.android.material.tabs.TabLayout.Tab tab) {
                    onTabSelected(tab);
                }
            });
            tabLayout.getTabAt(0).select();
            for (int i = 0; i < pages.length; i++) if (pages[i] != null) pages[i].setVisibility(i == 0 ? android.view.View.VISIBLE : android.view.View.GONE);
        }
        catch (Throwable e) {
            android.util.Log.e("Windroid", "arrangeTabs", e);
        }
        return specialPage;
    }

    private static void setTreeEnabled(android.view.View v, boolean on) {
        v.setEnabled(on);
        if (v instanceof android.view.ViewGroup) {
            android.view.ViewGroup g = (android.view.ViewGroup)v;
            for (int i = 0; i < g.getChildCount(); i++) setTreeEnabled(g.getChildAt(i), on);
        }
    }

    private static void tint(android.widget.CompoundButton b, int color) {
        android.content.res.ColorStateList c = android.content.res.ColorStateList.valueOf(color);
        try {
            if (b instanceof android.widget.Switch) {
                ((android.widget.Switch)b).setThumbTintList(c);
                ((android.widget.Switch)b).setTrackTintList(android.content.res.ColorStateList.valueOf(0x882f6bff));
            }
            else b.setButtonTintList(c);
        }
        catch (Throwable e) {}
    }

    // a round blue choice (the "blue dot")
    private static android.widget.CheckBox blueDot(Context context, String text, boolean checked, final Callback<Boolean> onChange) {
        android.widget.CheckBox dot = new android.widget.CheckBox(context);
        try {
            dot.setButtonDrawable(android.R.drawable.btn_radio);
        }
        catch (Throwable e) {}
        tint(dot, 0xff2f6bff);
        dot.setText(text);
        dot.setTextColor(Color.WHITE);
        dot.setChecked(checked);
        dot.setOnCheckedChangeListener((b, c) -> onChange.call(c));
        return dot;
    }

    public static void addPanel(final Context context, android.view.View root, final Shortcut shortcut) {
        try {
            android.view.View tabs = root.findViewById(com.winlator.R.id.TabLayout);
            if (tabs == null || !(tabs.getParent() instanceof android.view.ViewGroup)) return;
            android.view.ViewGroup parent = (android.view.ViewGroup)tabs.getParent();
            final float density = context.getResources().getDisplayMetrics().density;
            int pad = Math.round(8 * density);
            LinearLayout panel = new LinearLayout(context);
            panel.setOrientation(LinearLayout.VERTICAL);
            panel.setPadding(pad, pad, pad, pad);
            android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
            bg.setColor(0xff0d0f11);
            bg.setStroke(Math.round(density), 0xff2a4bb5);
            bg.setCornerRadius(8 * density);
            panel.setBackground(bg);

            final android.widget.CheckBox texDot = blueDot(context, "\uD83D\uDD35 Keep decoded textures (stadiums, players) for this game",
                raw(shortcut, KEY_TEX_STORE, false), (checked) -> { shortcut.putExtra(KEY_TEX_STORE, checked ? "1" : null); shortcut.saveData(); });
            panel.addView(texDot);
            final android.widget.CheckBox boxDot = blueDot(context, "\uD83D\uDD35 Keep Box64 translations for this game (needs Box64 0.4.5)",
                raw(shortcut, KEY_BOX64_STORE, false), (checked) -> { shortcut.putExtra(KEY_BOX64_STORE, checked ? "1" : null); shortcut.saveData(); });
            panel.addView(boxDot);

            final android.widget.CheckBox special = new android.widget.CheckBox(context);
            special.setText("\u26A1 Turbo (heavy game)\nAndroid gives this game the most RAM and processor from the start");
            special.setTextColor(Color.WHITE);
            special.setChecked(raw(shortcut, KEY, false));
            special.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY, checked ? "1" : null);
                if (checked && shortcut.getExtra(KEY_RAM).isEmpty()) {
                    long total = totalRam(context);
                    shortcut.putExtra(KEY_RAM, String.valueOf(total >= 7L * 1073741824L ? 6 : 4));
                }
                shortcut.saveData();
            });
            panel.addView(special);

            final android.widget.CheckBox saver = new android.widget.CheckBox(context);
            saver.setText("\uD83D\uDDDC Texture memory saver\nStadiums and players use half the RAM (colors a little less smooth)");
            saver.setTextColor(Color.WHITE);
            saver.setChecked(raw(shortcut, KEY_TEXTURE16, false));
            saver.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY_TEXTURE16, checked ? "1" : null);
                shortcut.saveData();
            });
            panel.addView(saver);

            final android.widget.CheckBox half = new android.widget.CheckBox(context);
            half.setText("\uD83D\uDCD0 Lighter big textures\nBig stadium/player textures at half size: 4x less graphics memory (a little softer)");
            half.setTextColor(Color.WHITE);
            half.setChecked(raw(shortcut, KEY_TEXHALF, true));
            half.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY_TEXHALF, checked ? null : "0");
                shortcut.saveData();
            });
            panel.addView(half);

            final android.widget.CheckBox fast = new android.widget.CheckBox(context);
            fast.setText("\uD83D\uDE80 Save Box64 translations of the game itself\nRuns a copy of the game's .exe from inside Windroid (the game files stay where they are)");
            fast.setTextColor(Color.WHITE);
            fast.setChecked(raw(shortcut, KEY_FAST_EXE, true));
            fast.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY_FAST_EXE, checked ? null : "0");
                shortcut.saveData();
            });
            panel.addView(fast);

            final android.widget.CheckBox fps = new android.widget.CheckBox(context);
            fps.setText("\uD83D\uDCCA FPS counter\nThe game's own frame counter, top left, from the first picture");
            fps.setTextColor(Color.WHITE);
            fps.setChecked(raw(shortcut, KEY_FPS, true));
            fps.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY_FPS, checked ? null : "0");
                shortcut.saveData();
            });
            panel.addView(fps);

            final android.widget.CheckBox old = new android.widget.CheckBox(context);
            old.setText("\uD83D\uDD79 Old game fixes (1995-2002)\nExact math and timing like an old PC, one CPU core (Road Rash, ...)");
            old.setTextColor(Color.WHITE);
            old.setChecked(raw(shortcut, KEY_OLD_GAME, false));
            old.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY_OLD_GAME, checked ? "1" : null);
                shortcut.saveData();
            });
            panel.addView(old);

            final android.widget.CheckBox guard = new android.widget.CheckBox(context);
            guard.setText("\uD83D\uDEE1 RAM guard\nGraphics can't eat the game's RAM; background apps are closed when RAM runs low");
            guard.setTextColor(Color.WHITE);
            guard.setChecked(raw(shortcut, KEY_RAM_GUARD, true));
            guard.setOnCheckedChangeListener((b, checked) -> {
                shortcut.putExtra(KEY_RAM_GUARD, checked ? null : "0");
                shortcut.saveData();
            });
            panel.addView(guard);

            final TextView box64Text = storeText(context, panel, "\uD83E\uDDE0 Box64 translations: ...");
            final android.widget.ProgressBar box64Bar = storeBar(context, panel);
            final TextView texText = storeText(context, panel, "\uD83D\uDDBC Decoded textures: ...");
            final android.widget.ProgressBar texBar = storeBar(context, panel);

            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.setMargins(0, pad, 0, 0);
            panel.setTag("windroid");
            parent.addView(panel, parent.indexOfChild(tabs), lp);
            final com.google.android.material.tabs.TabLayout tabLayout = (com.google.android.material.tabs.TabLayout)tabs;
            final LinearLayout page = arrangeTabs(context, parent, tabLayout);

            // the blue mark on top of the Special Settings page: tap = off (mark goes away,
            // the whole page is greyed out and not used), tap again = blue, the page works
            final TextView master = new TextView(context);
            master.setTextSize(17);
            master.setTypeface(null, android.graphics.Typeface.BOLD);
            master.setGravity(android.view.Gravity.CENTER_VERTICAL);
            master.setPadding(pad, pad, pad, pad);
            final boolean[] state = {special(shortcut)};
            final Runnable refresh = () -> {
                boolean on = state[0];
                android.graphics.drawable.GradientDrawable mbg = new android.graphics.drawable.GradientDrawable();
                mbg.setCornerRadius(8 * density);
                mbg.setColor(on ? 0xff1d4fd8 : 0xff2b2f36);
                master.setBackground(mbg);
                master.setTextColor(on ? Color.WHITE : 0xff9aa3ad);
                master.setText(on ? "\uD83D\uDD35  Special Settings: ON\n      tap to turn off (the game runs like plain Winlator)"
                                  : "\u26AA  Special Settings: OFF\n      tap to turn on");
                if (page != null) {
                    for (int i = 0; i < page.getChildCount(); i++) {
                        android.view.View c = page.getChildAt(i);
                        if (c == master) continue;
                        c.setAlpha(on ? 1f : 0.35f);
                        setTreeEnabled(c, on);
                    }
                }
                com.google.android.material.tabs.TabLayout.Tab t = tabLayout.getTabAt(1);
                if (t != null) t.setText(on ? "Special Settings \uD83D\uDD35" : "Special Settings \u26AA");
            };
            master.setOnClickListener((v) -> {
                state[0] = !state[0];
                shortcut.putExtra(KEY_SPECIAL, state[0] ? "1" : "0");
                shortcut.saveData();
                refresh.run();
            });
            if (page != null) {
                LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(-1, -2);
                mlp.setMargins(0, pad, 0, pad);
                page.addView(master, 0, mlp);
            }
            refresh.run();

            final String exe = shortcut.path != null ? new File(shortcut.path.replace('\\', '/')).getName().toLowerCase(Locale.ENGLISH) : "";
            new Thread(() -> {
                File rootfs = new File(context.getFilesDir(), "rootfs");
                File[] caches = new File(rootfs, "home/xuser/.cache/box64").listFiles();
                long all = 0, game = 0;
                if (caches != null) for (File f : caches) {
                    all += f.length();
                    if (!exe.isEmpty() && f.getName().toLowerCase(Locale.ENGLISH).startsWith(exe)) game += f.length();
                }
                long textures = 0;
                File[] tex = texStoreDir(context, shortcut).listFiles();
                if (tex != null) for (File f : tex) textures += f.length();
                long free = 0;
                try {
                    free = new android.os.StatFs(context.getCacheDir().getPath()).getAvailableBytes() >> 20;
                }
                catch (Throwable e) {}
                final long gameKB = game >> 10, allMB = all >> 20, texMB = textures >> 20;
                final long gameMB = game > 0 ? Math.max(1, game >> 20) : 0;
                final String gameSize = gameKB < 1024 ? gameKB + " KB" : String.format(Locale.ENGLISH, "%.1f MB", gameKB / 1024.0);
                final long texLimit = Math.max(256, Math.min(8192, (free + texMB) / 4));
                new Handler(Looper.getMainLooper()).post(() -> {
                    box64Text.setText("\uD83E\uDDE0 Box64 translations: " + gameSize + " for this game  (" + allMB + " MB of 2048 MB in all)\n"
                        + (gameMB == 0 ? "   nothing saved yet: with Box64 0.4.5 it is saved every minute while you play" : "   saved: every start continues from here (saved every minute while you play)"));
                    box64Bar.setMax(2048);
                    box64Bar.setSecondaryProgress((int)allMB);
                    box64Bar.setProgress((int)gameMB);
                    texText.setText("\uD83D\uDDBC Decoded textures (stadiums, players): " + texMB + " MB of up to " + texLimit + " MB");
                    texBar.setMax((int)texLimit);
                    texBar.setProgress((int)Math.min(texMB, texLimit));
                });
            }, "WindroidStores").start();
        }
        catch (Throwable e) {}
    }

    private static TextView storeText(Context context, LinearLayout panel, String text) {
        TextView t = new TextView(context);
        t.setText(text);
        t.setTextColor(0xffdddddd);
        t.setTextSize(12);
        t.setPadding(0, Math.round(8 * context.getResources().getDisplayMetrics().density), 0, 0);
        panel.addView(t);
        return t;
    }

    private static android.widget.ProgressBar storeBar(Context context, LinearLayout panel) {
        android.widget.ProgressBar bar = new android.widget.ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal);
        bar.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff2a4bb5));
        bar.setSecondaryProgressTintList(android.content.res.ColorStateList.valueOf(0xff8c7556));
        panel.addView(bar, new LinearLayout.LayoutParams(-1, Math.round(10 * context.getResources().getDisplayMetrics().density)));
        return bar;
    }

    public static final String KEY_TEXTURE16 = "windroidTexture16";
    public static final String KEY_TEXHALF = "windroidTexHalf";

    public static boolean textureHalf(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_TEXHALF, true);
    }

    public static boolean textureSaver(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_TEXTURE16, false);
    }

    // ------------------------------------------------------------- the game's .exe on C:
    // PES 2021 log: "game .exe in memory: no part comes from the file". Android's
    // shared storage (where games live, drive D:) does not allow running code from
    // files, so Wine READS the .exe into memory instead of mapping the file, and
    // Box64 can only save translations of code that comes from a file. That is why
    // Wine's own files (on C:) were saved and PES2021.exe never was.
    // Fix: a copy of the .exe (and its .dll files) on C:, inside Windroid, next to
    // links to everything else in the game folder. The game sees its normal folder;
    // its data is still read from the original place (nothing big is copied).
    public static final String KEY_FAST_EXE = "windroidFastExe";
    private static final String COPY_VERSION = "aligned1";

    // Test (Wine 10.10): the original windesk.exe (sections every 512 bytes in the file)
    // -> only 2 pages come from the file, the code is read into memory: the same as
    // PES2021.exe in the phone log. The aligned copy -> every section, the code too
    // (r-xp), is mapped from the file, and the program runs the same.
    // Copies a Windows .exe so every section starts on a 4 KB page in the file.
    // Wine then maps the code straight from the file (instead of reading it into
    // memory), and Box64 can save its translations. The program in memory is
    // exactly the same; only where the bytes sit inside the file changes.
    // Returns false (and writes nothing) when the file can't or needn't be aligned.
    static boolean copyAligned(File src, File dst) throws java.io.IOException {
        final int PAGE = 4096;
        try (java.io.RandomAccessFile in = new java.io.RandomAccessFile(src, "r")) {
            long fileLen = in.length();
            if (fileLen < 1024) return false;
            byte[] head = new byte[(int)Math.min(PAGE, fileLen)];
            in.readFully(head);
            java.nio.ByteBuffer h = java.nio.ByteBuffer.wrap(head).order(java.nio.ByteOrder.LITTLE_ENDIAN);
            if ((h.getShort(0) & 0xffff) != 0x5a4d) return false;
            int pe = h.getInt(0x3c);
            if (pe < 0x40 || pe + 24 > head.length || h.getInt(pe) != 0x4550) return false;
            int nsec = h.getShort(pe + 6) & 0xffff, optSize = h.getShort(pe + 20) & 0xffff, opt = pe + 24;
            int magic = h.getShort(opt) & 0xffff;
            boolean pe64 = magic == 0x20b;
            if (!pe64 && magic != 0x10b) return false;
            int secAlign = h.getInt(opt + 32), fileAlign = h.getInt(opt + 36), sizeHeaders = h.getInt(opt + 60);
            if (secAlign <= 0 || secAlign % PAGE != 0 || fileAlign % PAGE == 0) return false;
            int ndd = h.getInt(opt + (pe64 ? 108 : 92)), ddir = opt + (pe64 ? 112 : 96);
            int secTab = opt + optSize;
            if (sizeHeaders <= 0 || sizeHeaders > PAGE || secTab + nsec * 40 > head.length) return false;

            long[] oldPtr = new long[nsec], size = new long[nsec], newPtr = new long[nsec], va = new long[nsec], vsize = new long[nsec];
            Integer[] order = new Integer[nsec];
            long rawEnd = sizeHeaders;
            for (int i = 0; i < nsec; i++) {
                int s = secTab + i * 40;
                vsize[i] = h.getInt(s + 8) & 0xffffffffL;
                va[i] = h.getInt(s + 12) & 0xffffffffL;
                size[i] = h.getInt(s + 16) & 0xffffffffL;
                oldPtr[i] = h.getInt(s + 20) & 0xffffffffL;
                if (size[i] > 0 && oldPtr[i] + size[i] > fileLen) size[i] = Math.max(0, fileLen - oldPtr[i]);
                if (size[i] > 0) rawEnd = Math.max(rawEnd, oldPtr[i] + size[i]);
                order[i] = i;
            }
            java.util.Arrays.sort(order, (a, b) -> Long.compare(oldPtr[a], oldPtr[b]));
            long cur = (sizeHeaders + PAGE - 1) / PAGE * PAGE;
            for (int i : order) {
                if (size[i] == 0 || oldPtr[i] == 0) continue;
                newPtr[i] = cur;
                cur = (cur + size[i] + PAGE - 1) / PAGE * PAGE;
            }
            long overlay = fileLen > rawEnd ? fileLen - rawEnd : 0, newOverlay = cur;

            // new headers
            h.putInt(opt + 36, PAGE);                                         // FileAlignment
            h.putInt(opt + 60, (int)((sizeHeaders + PAGE - 1) / PAGE * PAGE)); // SizeOfHeaders
            h.putInt(opt + 64, 0);                                            // CheckSum (only drivers use it)
            if (ndd > 4) { h.putInt(ddir + 32, 0); h.putInt(ddir + 36, 0); } // signature: it points into the file, drop it
            for (int i = 0; i < nsec; i++) h.putInt(secTab + i * 40 + 20, (int)newPtr[i]);

            File tmp = new File(dst.getPath() + ".part");
            try (java.io.RandomAccessFile out = new java.io.RandomAccessFile(tmp, "rw")) {
                out.setLength(0);
                out.write(head, 0, sizeHeaders);
                java.nio.channels.FileChannel ic = in.getChannel(), oc = out.getChannel();
                for (int i = 0; i < nsec; i++) {
                    if (newPtr[i] == 0) continue;
                    long done = 0;
                    while (done < size[i]) done += ic.transferTo(oldPtr[i] + done, size[i] - done, oc.position(newPtr[i] + done));
                }
                if (overlay > 0) {
                    long done = 0;
                    while (done < overlay) done += ic.transferTo(rawEnd + done, overlay - done, oc.position(newOverlay + done));
                }
                out.setLength(Math.max(cur, newOverlay + overlay));

                // debug directory entries hold file offsets: move them too
                if (ndd > 6) {
                    long dbgRva = h.getInt(ddir + 48) & 0xffffffffL, dbgSize = h.getInt(ddir + 52) & 0xffffffffL;
                    for (int i = 0; i < nsec && dbgRva > 0; i++) {
                        if (newPtr[i] == 0 || dbgRva < va[i] || dbgRva + dbgSize > va[i] + size[i]) continue;
                        long at = newPtr[i] + (dbgRva - va[i]);
                        for (long e = 0; e + 28 <= dbgSize; e += 28) {
                            out.seek(at + e + 24);
                            long p = Integer.reverseBytes(out.readInt()) & 0xffffffffL, np = 0;
                            for (int j = 0; j < nsec; j++)
                                if (newPtr[j] != 0 && p >= oldPtr[j] && p < oldPtr[j] + size[j]) np = p - oldPtr[j] + newPtr[j];
                            if (np == 0 && p >= rawEnd && overlay > 0) np = p - rawEnd + newOverlay;
                            if (np != 0) { out.seek(at + e + 24); out.writeInt(Integer.reverseBytes((int)np)); }
                        }
                        break;
                    }
                }
            }
            if (!tmp.renameTo(dst)) { dst.delete(); if (!tmp.renameTo(dst)) throw new java.io.IOException("rename failed"); }
            return true;
        }
    }

    public static boolean fastExe(Shortcut shortcut) {
        // only useful (and only done) when this game's Box64 translations are kept
        return special(shortcut) && raw(shortcut, KEY_FAST_EXE, true) && box64Store(shortcut);
    }

    public static String fastExePath(Context context, Shortcut shortcut, com.winlator.container.Container container) {
        String original = shortcut.path;
        if (!fastExe(shortcut) || container == null || original == null) return original;
        try {
            File exe = new File(com.winlator.core.WineUtils.dosToUnixPath(original, container));
            File gameDir = exe.getParentFile();
            File driveC = new File(container.getRootDir(), ".wine/drive_c");
            if (!exe.isFile() || gameDir == null) return original;
            if (exe.getCanonicalPath().startsWith(container.getRootDir().getCanonicalPath())) return original;   // already inside Windroid
            String folder = gameDir.getName().replaceAll("[^A-Za-z0-9._-]", "_");
            File mirror = new File(driveC, "WindroidFast/" + folder);
            mirror.mkdirs();
            File[] entries = gameDir.listFiles();
            if (entries == null) return original;
            long copied = 0;
            int aligned = 0;
            for (File entry : entries) {
                File target = new File(mirror, entry.getName());
                String lower = entry.getName().toLowerCase(Locale.ENGLISH);
                boolean code = entry.isFile() && (lower.endsWith(".exe") || lower.endsWith(".dll"));
                if (code) {
                    if (java.nio.file.Files.isSymbolicLink(target.toPath())) target.delete();
                    // a small note next to the copy says which original (and which copy method) it came from
                    File stamp = new File(mirror, "." + entry.getName() + ".windroid");
                    String want = COPY_VERSION + ":" + entry.length() + ":" + entry.lastModified();
                    String have = stamp.isFile() ? FileUtils.readString(stamp) : null;
                    if (!target.isFile() || have == null || !want.equals(have.trim())) {
                        if (copyAligned(entry, target)) aligned++;
                        else java.nio.file.Files.copy(entry.toPath(), target.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                        FileUtils.writeString(stamp, want);
                        copied += entry.length();
                    }
                }
                else if (!target.exists() && !java.nio.file.Files.isSymbolicLink(target.toPath())) {
                    android.system.Os.symlink(entry.getAbsolutePath(), target.getAbsolutePath());
                }
            }
            String dos = "C:\\WindroidFast\\" + folder + "\\" + exe.getName();
            WindroidDebugLogs.note("game .exe runs from C: (Box64 can save its translations): " + dos
                + (copied > 0 ? "  - copied " + (copied >> 20) + " MB this time" + (aligned > 0 ? ", " + aligned + " file(s) page-aligned so the code maps from the file" : "") : ""));
            return dos;
        }
        catch (Throwable e) {
            WindroidDebugLogs.note("game .exe copy on C: failed (" + e + ") - the game starts from its own folder");
            return original;
        }
    }

    // ------------------------------------------------------------- RAM guard (per game, ON unless unticked)
    // PES 2021 log: Windroid+GPU grew to 3.6 GB (the game was told it has 3 GB of
    // video memory and filled it), so Android pushed the game itself out of the RAM
    // (RAM 0.0 GB, black screen, only the commentator's voice).
    //   1) the game is told a smaller video memory  -> it keeps fewer textures
    //   2) the GPU heap gets a ceiling               -> it can't eat the game's RAM
    //   3) while playing: free RAM under 0.9 GB     -> background apps are closed again
    public static final String KEY_RAM_GUARD = "windroidRamGuard";
    private static volatile boolean ramGuardOn;
    private static volatile Context guardContext;
    private static volatile long lastGuardNote;

    public static boolean ramGuard(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_RAM_GUARD, true);
    }

    private static void applyRamGuard(Context context, Shortcut shortcut, KeyValueSet dxwrapperConfig, KeyValueSet graphicsDriverConfig) {
        ramGuardOn = ramGuard(shortcut);
        guardContext = context.getApplicationContext();
        if (!ramGuardOn) return;
        long totalMB = totalRam(context) >> 20;
        long vram = Math.max(768, Math.min(1536, (totalMB / 4) / 256 * 256));   // 8 GB phone -> 1.5 GB
        long heap = vram + 768;                                                // room for Vortek's own buffers
        if (dxwrapperConfig != null) {
            dxwrapperConfig.put("maxDeviceMemory", String.valueOf(vram));
            dxwrapperConfig.put("VideoMemorySize", String.valueOf(vram));
        }
        if (graphicsDriverConfig != null) {
            long now = 0;
            try {
                now = Long.parseLong(graphicsDriverConfig.get("maxDeviceMemory").trim());
            }
            catch (Throwable e) {}
            if (now <= 0 || now > heap) graphicsDriverConfig.put("maxDeviceMemory", String.valueOf(heap));
        }
        WindroidDebugLogs.note("RAM guard ON: the game sees " + vram + " MB video memory, GPU ceiling " + heap + " MB");
    }

    // called every 30 s by the game watcher
    private static void guardTick() {
        Context context = guardContext;
        if (!ramGuardOn || context == null) return;
        long free = freeRam(context);
        if (free >= 900L * 1048576L) return;
        closeBackgroundApps(context);
        long now = System.currentTimeMillis();
        if (now - lastGuardNote > 120000) {
            lastGuardNote = now;
            WindroidDebugLogs.note("RAM guard: free RAM " + gb(free) + " GB - background apps closed" + appMemory());
        }
    }

    public static void onLaunch(final Activity activity, final Shortcut shortcut, Win32AppWorkarounds workarounds,
                                KeyValueSet dxwrapperConfig, KeyValueSet graphicsDriverConfig) {
        applyRamGuard(activity, shortcut, dxwrapperConfig, graphicsDriverConfig);
        textureStore(activity, shortcut, graphicsDriverConfig);
        try {
            android.system.Os.setenv("WINDROID_TEXTURE16", textureSaver(shortcut) ? "1" : "0", true);
            android.system.Os.setenv("WINDROID_TEXHALF", textureHalf(shortcut) ? "1" : "0", true);
            if (textureHalf(shortcut)) WindroidDebugLogs.note("lighter big textures ON (1024+ kept at half size, 4x less memory)");
            if (textureSaver(shortcut)) WindroidDebugLogs.note("texture memory saver ON (16-bit textures, half the RAM)");
        }
        catch (Throwable e) {}
        if (!isOn(shortcut)) return;
        running = true;
        final int percent = cpuPercent(shortcut);
        final int ram = ramGB(shortcut);
        final String cpus = cpuList(percent);

        try {
            if (workarounds != null) workarounds.windroidSetAffinity(ProcessHelper.getAffinityMask(cpus));
        }
        catch (Throwable e) {}

        // graphics memory the game sees: half of the RAM given to the game
        String vram = String.valueOf(ram * 512);
        if (dxwrapperConfig != null && (dxwrapperConfig.get("maxDeviceMemory").isEmpty() || dxwrapperConfig.get("maxDeviceMemory").equals("0")))
            dxwrapperConfig.put("maxDeviceMemory", vram);
        if (dxwrapperConfig != null && dxwrapperConfig.get("VideoMemorySize").isEmpty())
            dxwrapperConfig.put("VideoMemorySize", vram);
        if (graphicsDriverConfig != null && (graphicsDriverConfig.get("maxDeviceMemory").isEmpty() || graphicsDriverConfig.get("maxDeviceMemory").equals("0")))
            graphicsDriverConfig.put("maxDeviceMemory", vram);
        // keep decoded textures (BC1..BC7) on disk: the 2nd load of a level is much faster


        final String startText = "\u26A1 \u062C\u0627\u0631\u064A \u062A\u0634\u063A\u064A\u0644 \u0648\u0636\u0639 \u0627\u0644\u0623\u0644\u0639\u0627\u0628 \u0627\u0644\u062E\u0627\u0635";   // جاري تشغيل وضع الألعاب الخاص
        final String gameText = shortcut.name;
        activity.runOnUiThread(() -> AppUtils.showToast(activity, startText));
        startNotification(activity, startText, gameText, shortcut);

        activity.runOnUiThread(() -> activity.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));

        try {
            PowerManager pm = (PowerManager)activity.getSystemService(Context.POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Windroid:Turbo");
            wakeLock.setReferenceCounted(false);
            wakeLock.acquire(6 * 60 * 60 * 1000L);
        }
        catch (Throwable e) {}

        // tell Android "a game is LOADING" right away: phones give a loading boost
        // (and Infinix XArena its game mode) while Wine and the game start;
        // after 3 minutes it becomes normal gameplay
        if (Build.VERSION.SDK_INT >= 33) {
            try {
                final android.app.GameManager gm = activity.getSystemService(android.app.GameManager.class);
                if (gm != null) {
                    gm.setGameState(new android.app.GameState(true, android.app.GameState.MODE_GAMEPLAY_UNINTERRUPTIBLE));
                    new Handler(Looper.getMainLooper()).postDelayed(() -> {
                        try {
                            if (running) gm.setGameState(new android.app.GameState(false, android.app.GameState.MODE_GAMEPLAY_UNINTERRUPTIBLE));
                        }
                        catch (Throwable e) {}
                    }, 180000);
                }
            }
            catch (Throwable e) {}
        }

        new Thread(() -> {
            long before = freeRam(activity);
            closeBackgroundApps(activity);
            try {
                Thread.sleep(1500);
            }
            catch (InterruptedException e) {}
            long after = freeRam(activity);
            final String msg = "⚡ Turbo: " + coresFor(percent) + " of " + coreCount() + " cores (" + cpus + ")\n" +
                "RAM free: " + gb(after) + " GB" + (after > before + 64L * 1024 * 1024 ? "  (+" + ((after - before) / 1048576) + " MB)" : "") +
                (after < ram * 1073741824L ? "\nLess than " + ram + " GB free: close other apps from Recents for more." : "");
            activity.runOnUiThread(() -> AppUtils.showToast(activity, msg));
        }, "WindroidTurbo").start();

        // ask Android for full CPU speed for the game's threads
        final String exe = new File(shortcut.path != null ? shortcut.path.replace('\\', '/') : "").getName().toLowerCase(Locale.ENGLISH);
        if (Build.VERSION.SDK_INT >= 31 && !exe.isEmpty()) {
            final Handler handler = new Handler(Looper.getMainLooper());
            final int[] tries = {0};
            handler.postDelayed(new Runnable() {
                @Override
                public void run() {
                    if (!running) return;
                    if (hintSession == null) {
                        startHint(activity, exe);
                        if (hintSession == null && ++tries[0] < 40) handler.postDelayed(this, 3000);
                        else if (hintSession != null) handler.postDelayed(this, 200);
                        return;
                    }
                    reportHint();
                    handler.postDelayed(this, 200);
                }
            }, 3000);
        }
    }

    // memory held by Windroid itself (Vortek: the game's textures and GPU buffers live here)
    private static String appMemory() {
        try {
            android.os.Debug.MemoryInfo mi = new android.os.Debug.MemoryInfo();
            android.os.Debug.getMemoryInfo(mi);
            String graphics = mi.getMemoryStat("summary.graphics");
            long gfx = graphics != null ? Long.parseLong(graphics.trim()) : 0;
            return String.format(Locale.ENGLISH, "  \u2022  Windroid+GPU %.1f GB (graphics %.1f GB)", mi.getTotalPss() / 1048576.0, gfx / 1048576.0);
        }
        catch (Throwable e) {
            return "";
        }
    }

    // ------------------------------------------------------------- live notification
    private static final int NOTIFICATION_ID = 7001;
    private static Context notificationContext;

    private static void startNotification(final Activity activity, final String title, final String gameText, final Shortcut shortcut) {
        try {
            final Context context = activity.getApplicationContext();
            notificationContext = context;
            final android.app.NotificationManager nm = (android.app.NotificationManager)context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (Build.VERSION.SDK_INT >= 26)
                nm.createNotificationChannel(new android.app.NotificationChannel("windroid_turbo", "Turbo", android.app.NotificationManager.IMPORTANCE_LOW));
            final String exe = new File(shortcut.path != null ? shortcut.path.replace('\\', '/') : "").getName().toLowerCase(Locale.ENGLISH);
            final Handler handler = new Handler(Looper.getMainLooper());
            final long[] last = {0, 0};   // game cpu ticks, time
            final int coresUsed = coresFor(cpuPercent(shortcut));
            final int[] ticks = {0};
            handler.post(new Runnable() {
                @Override
                public void run() {
                    if (!running) return;
                    long[] usage = gameUsage(exe);
                    long now = android.os.SystemClock.elapsedRealtime();
                    String cpu = "";
                    if (last[1] > 0 && now > last[1]) {
                        // ticks are 1/100 s; 100% = all cores busy
                        double busy = (usage[0] - last[0]) * 10.0 / (now - last[1]) / coreCount() * 100.0;
                        cpu = String.format(Locale.ENGLISH, "CPU %d%%  \u2022  ", Math.round(Math.max(0, Math.min(100, busy))));
                    }
                    last[0] = usage[0];
                    last[1] = now;
                    String text = cpu + "RAM " + gb(usage[1]) + " GB  \u2022  " + coresUsed + " cores  \u2022  free " + gb(freeRam(context)) + " GB";
                    android.app.Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new android.app.Notification.Builder(context, "windroid_turbo") : new android.app.Notification.Builder(context);
                    if (++ticks[0] % 10 == 1) WindroidDebugLogs.note("turbo " + text + appMemory());   // numbers go to Debug Logs, not on screen
                    b.setSmallIcon(android.R.drawable.ic_media_ff)
                     .setContentTitle(title)
                     .setContentText(gameText)
                     .setOngoing(true)
                     .setOnlyAlertOnce(true);
                    try {
                        nm.notify(NOTIFICATION_ID, b.build());
                    }
                    catch (Throwable e) {}
                    handler.postDelayed(this, 3000);
                }
            });
        }
        catch (Throwable e) {}
    }

    // CPU ticks (utime+stime) and RAM (RSS) of all Windows processes of the game session
    private static long[] gameUsage(String exe) {
        long ticks = 0, rss = 0;
        int uid = android.os.Process.myUid(), self = android.os.Process.myPid();
        File[] procs = new File("/proc").listFiles();
        if (procs == null) return new long[]{0, 0};
        for (File proc : procs) {
            String name = proc.getName();
            if (!name.matches("\\d+") || Integer.parseInt(name) == self) continue;
            try {
                String status = FileUtils.readString(new File(proc, "status"));
                if (status == null || !status.matches("(?s).*\\nUid:\\s+" + uid + "\\s.*")) continue;
                String stat = FileUtils.readString(new File(proc, "stat"));
                String[] f = stat.substring(stat.lastIndexOf(')') + 2).split(" ");
                ticks += Long.parseLong(f[11]) + Long.parseLong(f[12]);
                String statm = FileUtils.readString(new File(proc, "statm"));
                rss += Long.parseLong(statm.trim().split(" ")[1]) * 4096L;
            }
            catch (Throwable e) {}
        }
        return new long[]{ticks, rss};
    }

    // ------------------------------------------------------------- Box64 version / Windows version (per game)
    public static final String KEY_BOX64_VERSION = "box64Version";
    public static final String KEY_WIN_VERSION = "windroidWinVersion";
    public static final String[] WIN_VERSIONS = {"", "win98", "winxp", "win7", "win10"};
    public static final String[] WIN_NAMES = {"Same as the computer", "Windows 98 (very old games)", "Windows XP (old games)", "Windows 7", "Windows 10"};
    private static volatile String box64Override = null;
    private static volatile String gameExe = null;

    // called when a game (or the computer) starts
    // Every game keeps ITS OWN copy of the container's settings: changing the
    // container (or another game) never changes a game that already ran or was
    // saved. Winlator only kept the settings that differed from the container.
    public static final String[] GAME_KEYS = {"screenSize", "graphicsDriver", "dxwrapper", "dxwrapperConfig", "graphicsDriverConfig",
                                              "audioDriver", "audioDriverConfig", "wincomponents", "box64Preset"};

    public static void freezeSettings(Shortcut shortcut) {
        if (shortcut == null || shortcut.container == null) return;
        try {
            com.winlator.container.Container c = shortcut.container;
            String[] values = {c.getScreenSize(), c.getGraphicsDriver(), c.getDXWrapper(), c.getDXWrapperConfig(), c.getGraphicsDriverConfig(),
                               c.getAudioDriver(), c.getAudioDriverConfig(), c.getWinComponents(), c.getBox64Preset()};
            boolean changed = false;
            for (int i = 0; i < GAME_KEYS.length; i++) {
                if (shortcut.getExtra(GAME_KEYS[i]).isEmpty() && values[i] != null && !values[i].isEmpty()) {
                    shortcut.putExtra(GAME_KEYS[i], values[i]);
                    changed = true;
                }
            }
            if (changed) {
                shortcut.saveData();
                WindroidDebugLogs.note("this game now keeps its own copy of the settings (the container can't change it any more)");
            }
        }
        catch (Throwable e) {}
    }

    public static void setGame(Shortcut shortcut) {
        freezeSettings(shortcut);
        gameExe = shortcut != null && shortcut.path != null ? new File(shortcut.path.replace('\\', '/')).getName().toLowerCase(Locale.ENGLISH) : null;
        startCrashWatch();
        String v = special(shortcut) ? shortcut.getExtra(KEY_BOX64_VERSION) : "";
        box64Override = v.isEmpty() ? null : v;
        box64StoreOn = box64Store(shortcut);
        if (box64Override != null) WindroidDebugLogs.note("Box64 version for this game: " + box64Override);
    }

    // a game set to its own Box64 version, with Debug Logs on: Box64 tells
    // in the log why it stops (banner, loading, crash details)
    public static boolean box64Testing(Context context) {
        return box64Override != null && androidx.preference.PreferenceManager.getDefaultSharedPreferences(context).getBoolean(WindroidDebugLogs.PREF_KEY, false);
    }

    // this game keeps its Box64 translations (blue dot): BOX64_DYNACACHE=1 and autosave
    public static volatile boolean box64StoreOn;

    // Box64 version used now: the game's own, else the one in Settings
    private static volatile String usedBox64 = "";

    public static String box64Version(String settingsVersion) {
        String v = box64Override != null ? box64Override : settingsVersion;
        usedBox64 = v != null ? v : "";
        return v;
    }

    // Windroid's build marker: changing it makes every phone unpack Box64 again
    public static final String BOX64_BUILD = "+windroid2";

    // only Windroid's patched Box64 0.4.5 saves on SIGQUIT without touching the game:
    // the patch itself is checked in the installed box64 file
    private static volatile int quietState = -1;   // -1 unknown, 0 no, 1 yes
    private static volatile File rootDir;

    public static void setRootDir(File dir) {
        rootDir = dir;
        quietState = -1;
    }

    private static boolean quietSave() {
        if (quietState >= 0) return quietState == 1;
        int state = 0;
        if (usedBox64.startsWith("0.4.5") && rootDir != null) {
            try (java.io.RandomAccessFile f = new java.io.RandomAccessFile(new File(rootDir, "usr/local/bin/box64"), "r")) {
                f.seek(0x374594);
                int w = f.read() | f.read() << 8 | f.read() << 16 | f.read() << 24;
                state = w == 0x1400967f ? 1 : 0;
            }
            catch (Throwable e) {}
        }
        quietState = state;
        return state == 1;
    }

    public static String winName(Shortcut shortcut) {
        String v = shortcut.getExtra(KEY_WIN_VERSION);
        for (int i = 0; i < WIN_VERSIONS.length; i++) if (WIN_VERSIONS[i].equals(v)) return WIN_NAMES[i];
        return WIN_NAMES[0];
    }

    // ------------------------------------------------------------- game videos off (per game)
    public static final String KEY_NO_VIDEOS = "windroidNoVideos";

    public static boolean videosOff(Shortcut shortcut) {
        return special(shortcut) && raw(shortcut, KEY_NO_VIDEOS, false);
    }

    // Wine's video decoding (winegstreamer) is turned off for this game's .exe
    // only: the game still starts (mfplat stays - games like PES 2021 need it to
    // start at all), and every video fails at once, so the game skips it
    public static void applyVideoSetting(com.winlator.container.Container container, Shortcut shortcut) {
        if (container == null || shortcut == null || shortcut.path == null) return;
        String exe = new File(shortcut.path.replace('\\', '/')).getName();
        if (exe.isEmpty()) return;
        String key = "Software\\Wine\\AppDefaults\\" + exe + "\\DllOverrides";
        try (WineRegistryEditor registry = new WineRegistryEditor(new File(container.getRootDir(), ".wine/user.reg"))) {
            // the old way (mfplat off) stopped some games from starting: always undo it
            for (String dll : new String[]{"mfplat", "mfreadwrite", "mf"}) registry.removeValue(key, dll);
            if (videosOff(shortcut)) registry.setStringValue(key, "winegstreamer", "");
            else registry.removeValue(key, "winegstreamer");
            // Windows version for this game only (Wine: AppDefaults\<game.exe>\Version)
            String appKey = "Software\\Wine\\AppDefaults\\" + exe;
            String win = special(shortcut) ? shortcut.getExtra(KEY_WIN_VERSION) : "";
            if (win.isEmpty()) registry.removeValue(appKey, "Version");
            else {
                registry.setStringValue(appKey, "Version", win);
                WindroidDebugLogs.note("Windows version for this game: " + win);
            }
        }
        catch (Throwable e) {}
        if (videosOff(shortcut)) WindroidDebugLogs.note("game videos OFF for " + exe);
    }

    public static void stop() {
        running = false;
        watching = false;
        try {
            if (notificationContext != null) {
                // تم إعادة الوضع الافتراضي (closes by itself after a few seconds)
                android.app.NotificationManager nm = (android.app.NotificationManager)notificationContext.getSystemService(Context.NOTIFICATION_SERVICE);
                android.app.Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new android.app.Notification.Builder(notificationContext, "windroid_turbo") : new android.app.Notification.Builder(notificationContext);
                b.setSmallIcon(android.R.drawable.ic_media_pause)
                 .setContentTitle("\u062A\u0645 \u0627\u0644\u0631\u062C\u0648\u0639 \u0644\u0644\u0648\u0636\u0639 \u0627\u0644\u0627\u0641\u062A\u0631\u0627\u0636\u064A")   // تم الرجوع للوضع الافتراضي
                 .setAutoCancel(true);
                if (Build.VERSION.SDK_INT >= 26) b.setTimeoutAfter(5000);
                nm.notify(NOTIFICATION_ID, b.build());
            }
        }
        catch (Throwable e) {}
        try {
            if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        }
        catch (Throwable e) {}
        wakeLock = null;
        if (Build.VERSION.SDK_INT >= 31 && hintSession != null) {
            try {
                ((android.os.PerformanceHintManager.Session)hintSession).close();
            }
            catch (Throwable e) {}
        }
        hintSession = null;
    }

    @android.annotation.TargetApi(31)
    private static void startHint(Context context, String exe) {
        try {
            android.os.PerformanceHintManager manager = context.getSystemService(android.os.PerformanceHintManager.class);
            if (manager == null || manager.getPreferredUpdateRateNanos() < 0) return;
            int[] tids = gameThreads(exe);
            if (tids.length == 0) return;
            hintSession = manager.createHintSession(tids, 16666666L);
        }
        catch (Throwable e) {
            hintSession = null;
        }
    }

    @android.annotation.TargetApi(31)
    private static void reportHint() {
        try {
            // a frame "took" 20 ms for a 16.6 ms target: Android raises the clocks
            ((android.os.PerformanceHintManager.Session)hintSession).reportActualWorkDuration(20000000L);
        }
        catch (Throwable e) {
            hintSession = null;
        }
    }

    // threads of the game's process (same Android user as Windroid)
    private static int[] gameThreads(String exe) {
        ArrayList<Integer> tids = new ArrayList<>();
        int uid = android.os.Process.myUid();
        File[] procs = new File("/proc").listFiles();
        if (procs == null) return new int[0];
        for (File proc : procs) {
            if (!proc.getName().matches("\\d+")) continue;
            try {
                String status = FileUtils.readString(new File(proc, "status"));
                if (status == null || !status.matches("(?s).*\\nUid:\\s+" + uid + "\\s.*")) continue;
                String cmdline = FileUtils.readString(new File(proc, "cmdline"));
                if (cmdline == null || !cmdline.toLowerCase(Locale.ENGLISH).contains(exe)) continue;
                File[] tasks = new File(proc, "task").listFiles();
                if (tasks == null) continue;
                for (File task : tasks) {
                    if (tids.size() >= 32) break;
                    tids.add(Integer.parseInt(task.getName()));
                }
            }
            catch (Throwable e) {}
        }
        int[] result = new int[tids.size()];
        for (int i = 0; i < result.length; i++) result[i] = tids.get(i);
        return result;
    }

    // ------------------------------------------------------------- RAM
    public static long freeRam(Context context) {
        ActivityManager am = (ActivityManager)context.getSystemService(Context.ACTIVITY_SERVICE);
        ActivityManager.MemoryInfo info = new ActivityManager.MemoryInfo();
        am.getMemoryInfo(info);
        return info.availMem;
    }

    public static long totalRam(Context context) {
        ActivityManager am = (ActivityManager)context.getSystemService(Context.ACTIVITY_SERVICE);
        ActivityManager.MemoryInfo info = new ActivityManager.MemoryInfo();
        am.getMemoryInfo(info);
        return info.totalMem;
    }

    private static String gb(long bytes) {
        return String.format(Locale.ENGLISH, "%.1f", bytes / 1073741824.0);
    }

    // closes apps that wait in the background (not the ones you see, not system apps)
    private static void closeBackgroundApps(Context context) {
        try {
            ActivityManager am = (ActivityManager)context.getSystemService(Context.ACTIVITY_SERVICE);
            PackageManager pm = context.getPackageManager();
            String self = context.getPackageName();
            String launcher = null;
            try {
                android.content.Intent home = new android.content.Intent(android.content.Intent.ACTION_MAIN).addCategory(android.content.Intent.CATEGORY_HOME);
                android.content.pm.ResolveInfo ri = pm.resolveActivity(home, 0);
                if (ri != null) launcher = ri.activityInfo.packageName;
            }
            catch (Throwable e) {}
            for (ApplicationInfo app : pm.getInstalledApplications(0)) {
                if ((app.flags & (ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_UPDATED_SYSTEM_APP)) != 0) continue;
                if (app.packageName.equals(self) || app.packageName.equals(launcher)) continue;
                try {
                    am.killBackgroundProcesses(app.packageName);
                }
                catch (Throwable e) {}
            }
        }
        catch (Throwable e) {}
    }

    // ------------------------------------------------------------- the Turbo dialog (game settings)
    public static void showDialog(final Context context, final Shortcut shortcut, final Runnable onSaved) {
        final float density = context.getResources().getDisplayMetrics().density;
        int pad = Math.round(16 * density);
        LinearLayout box = new LinearLayout(context);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(pad, pad / 2, pad, 0);

        final Switch on = new Switch(context);
        on.setText("⚡ Turbo for " + shortcut.name);
        on.setTextColor(Color.WHITE);
        on.setChecked(isOn(shortcut));
        box.addView(on);

        final TextView cpuText = new TextView(context);
        cpuText.setTextColor(0xffdddddd);
        cpuText.setPadding(0, pad, 0, 0);
        box.addView(cpuText);
        final SeekBar cpu = new SeekBar(context);
        cpu.setMax(7);   // 30% .. 100%
        cpu.setProgress((cpuPercent(shortcut) - 30) / 10);
        box.addView(cpu);
        final Runnable updateCpu = () -> {
            int percent = 30 + cpu.getProgress() * 10;
            cpuText.setText("Processor for the game: " + percent + "%  =  " + coresFor(percent) + " of " + coreCount() + " cores (fastest first)");
        };
        updateCpu.run();
        cpu.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int p, boolean u) { updateCpu.run(); }
            public void onStartTrackingTouch(SeekBar s) {}
            public void onStopTrackingTouch(SeekBar s) {}
        });

        long total = totalRam(context);
        TextView ramText = new TextView(context);
        ramText.setTextColor(0xffdddddd);
        ramText.setPadding(0, pad, 0, 0);
        ramText.setText("RAM for the game (phone: " + gb(total) + " GB, free now: " + gb(freeRam(context)) + " GB)");
        box.addView(ramText);
        final RadioGroup ram = new RadioGroup(context);
        ram.setOrientation(RadioGroup.HORIZONTAL);
        int current = ramGB(shortcut);
        for (int gbValue : RAM_CHOICES) {
            RadioButton rb = new RadioButton(context);
            rb.setText(gbValue + " GB");
            rb.setTextColor(Color.WHITE);
            rb.setId(1000 + gbValue);
            rb.setEnabled(gbValue * 1073741824L <= total || gbValue == 2);
            ram.addView(rb);
            if (gbValue == current) rb.setChecked(true);
        }
        if (ram.getCheckedRadioButtonId() == -1) ram.check(1000 + 4);
        box.addView(ram);

        TextView info = new TextView(context);
        info.setTextColor(0xff9aa3ad);
        info.setTextSize(12);
        info.setPadding(0, pad, 0, 0);
        info.setText("Turbo closes apps in the background before the game, runs the game on the fastest cores " +
            "(the rest keeps Android smooth), sets Box64 to Performance, lets 32-bit games use up to 4 GB, " +
            "gives the game more graphics memory, keeps the screen on and asks Android for full speed.\n" +
            "The phone gets warmer and the battery goes down faster.");
        box.addView(info);

        android.widget.ScrollView scroll = new android.widget.ScrollView(context);
        scroll.addView(box);
        new AlertDialog.Builder(context, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("⚡ Turbo")
            .setView(scroll)
            .setPositiveButton("Save", (d, w) -> {
                shortcut.putExtra(KEY, on.isChecked() ? "1" : null);
                shortcut.putExtra(KEY_CPU, String.valueOf(30 + cpu.getProgress() * 10));
                shortcut.putExtra(KEY_RAM, String.valueOf(Math.max(2, ram.getCheckedRadioButtonId() - 1000)));
                shortcut.saveData();
                AppUtils.showToast(context, label(shortcut));
                if (onSaved != null) onSaved.run();
            })
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }
}
'''


def patch_turbo():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidTurbo.java"), "w", encoding="utf-8") as f:
        f.write(TURBO_JAVA)
    edit(os.path.join(java, "core", "Win32AppWorkarounds.java"), [
        ("    private final short taskAffinityMask;\n    private final short taskAffinityMaskWoW64;\n",
         "    private short taskAffinityMask;\n    private short taskAffinityMaskWoW64;\n\n"
         "    // Windroid Turbo: the game runs on the cores Turbo picked\n"
         "    public void windroidSetAffinity(int mask) {\n"
         "        if (mask == 0) return;\n"
         "        taskAffinityMask = (short)mask;\n"
         "        taskAffinityMaskWoW64 = (short)mask;\n"
         "    }\n"),
    ])
    edit(os.path.join(java, "xenvironment", "components", "GuestProgramLauncherComponent.java"), [
        ('        String box64Version = preferences.getString("box64_version", DefaultVersion.BOX64);\n',
         '        String box64Version = com.winlator.core.WindroidTurbo.box64Version(preferences.getString("box64_version", DefaultVersion.BOX64));\n'),
        # Windroid's own build of a Box64 version replaces the one the phone already unpacked
        ('        if (!box64Version.equals(currentBox64Version)) {\n',
         '        if (!(box64Version + com.winlator.core.WindroidTurbo.BOX64_BUILD).equals(currentBox64Version)) {\n'),
        ('            preferences.edit().putString("current_box64_version", box64Version).apply();\n',
         '            preferences.edit().putString("current_box64_version", box64Version + com.winlator.core.WindroidTurbo.BOX64_BUILD).apply();\n'),
        ('        envVars.put("BOX64_UNITYPLAYER", "0");\n',
         '        envVars.put("BOX64_UNITYPLAYER", "0");\n'
         '        // Windroid: keep translated code on the phone (Box64 0.4+, ignored by 0.3.6)\n'
         '        com.winlator.core.WindroidTurbo.setRootDir(environment.getRootFS().getRootDir());\n'
         '        File windroidDynaCache = new File(environment.getRootFS().getRootDir(), "home/xuser/.cache/box64");\n'
         '        windroidDynaCache.mkdirs();\n'
         '        envVars.put("BOX64_DYNACACHE", com.winlator.core.WindroidTurbo.box64StoreOn ? "1" : "0");   // per game (blue dot)\n'
         '        envVars.put("BOX64_DYNACACHE_FOLDER", windroidDynaCache.getPath());\n'
         '        envVars.put("BOX64_DYNACACHE_LIMIT", "2048");\n'
         '        if (box64Logs == 0 && com.winlator.core.WindroidTurbo.box64Testing(context)) {\n'
         '            envVars.put("BOX64_NOBANNER", "0");\n'
         '            envVars.put("BOX64_TRACE_FILE", "stderr");   // unbuffered: nothing lost if Box64 crashes\n'
         '        }\n'),
        ('            if (terminationCallback != null) terminationCallback.call(status);\n',
         '            com.winlator.core.WindroidDebugLogs.note("the game\'s Box64/Wine process ended, exit status " + status + (status > 128 ? " (killed by signal " + (status - 128) + ")" : ""));\n'
         '            com.winlator.core.WindroidDebugLogs.noteStores(environment.getRootFS().getRootDir());\n'
         '            if (terminationCallback != null) terminationCallback.call(status);\n'),
    ])
    # a program that can't even start (Box64 file broken, ...) is no longer silent
    edit(os.path.join(java, "core", "ProcessHelper.java"), [(
        "            if (terminationCallback != null) createWaitForThread(process, terminationCallback);\n        }\n        catch (Exception e) {}\n        return pid;\n",
        "            if (terminationCallback != null) createWaitForThread(process, terminationCallback);\n        }\n        catch (Exception e) {\n"
        "            synchronized (debugCallbacks) {\n"
        "                for (Callback<String> callback : debugCallbacks) callback.call(\"error: could not start \" + command + \" (\" + e + \")\");\n"
        "            }\n"
        "        }\n        return pid;\n",
    )])
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("            else execPath = shortcut.path;\n",
         "            else execPath = com.winlator.core.WindroidTurbo.fastExePath(this, shortcut, container);   // .exe copy on C: (Box64 can save it)\n"),
        ("            graphicsDriver = container.getGraphicsDriver();\n",
         "            com.winlator.core.WindroidTurbo.setGame(shortcut);   // per-game Box64 version\n"
         "            graphicsDriver = container.getGraphicsDriver();\n"),
        ("                win32AppWorkarounds.applyStartupWorkarounds(!shortcut.wmClass.isEmpty() ? shortcut.wmClass : shortcut.path);\n",
         "                win32AppWorkarounds.applyStartupWorkarounds(!shortcut.wmClass.isEmpty() ? shortcut.wmClass : shortcut.path);\n"
         "                com.winlator.core.WindroidTurbo.onLaunch(this, shortcut, win32AppWorkarounds, dxwrapperConfig, graphicsDriverConfig);\n"
         "                com.winlator.core.WindroidTurbo.applyVideoSetting(container, shortcut);\n"),
        ("            if (shortcut != null) envVars.putAll(shortcut.getExtra(\"envVars\"));\n",
         "            if (shortcut != null) envVars.putAll(shortcut.getExtra(\"envVars\"));\n"
         "            com.winlator.core.WindroidTurbo.envVars(shortcut, envVars);\n"),
        ("            guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra(\"box64Preset\", container.getBox64Preset()) : container.getBox64Preset());\n",
         "            guestProgramLauncherComponent.setBox64Preset(com.winlator.core.WindroidTurbo.box64Preset(shortcut, shortcut != null ? shortcut.getExtra(\"box64Preset\", container.getBox64Preset()) : container.getBox64Preset()));\n"),
        ("            case R.id.menu_item_exit:\n                exit();\n",
         "            case R.id.menu_item_exit:\n                com.winlator.core.WindroidTurbo.exitCleanly(this, winHandler, xServer, this::exit);\n"),
        ("    protected void onDestroy() {\n        winHandler.stop();\n",
         "    protected void onDestroy() {\n        com.winlator.core.WindroidTurbo.stop();\n        winHandler.stop();\n"),
    ])
    # Android: Windroid is a game (already appCategory="game"); add game mode
    # (Performance / Battery in the phone's game dashboard), wake lock and
    # closing background apps.
    edit(os.path.join(MAIN, "AndroidManifest.xml"), [
        ('    <uses-permission android:name="android.permission.VIBRATE"/>\n',
         '    <uses-permission android:name="android.permission.VIBRATE"/>\n'
         '    <uses-permission android:name="android.permission.WAKE_LOCK"/>\n'
         '    <uses-permission android:name="android.permission.KILL_BACKGROUND_PROCESSES"/>\n'
         '    <uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>\n'),
        ("    </application>\n",
         "        <meta-data android:name=\"android.game_mode_config\" android:resource=\"@xml/game_mode_config\" />\n"
         "    </application>\n"),
    ])
    edit(os.path.join(java, "contentdialog", "ShortcutSettingsDialog.java"), [(
        "        com.winlator.core.WindroidDXChooser.attach(sDXWrapper, vDXWrapperConfig);\n",
        "        com.winlator.core.WindroidDXChooser.attach(sDXWrapper, vDXWrapperConfig);\n"
        "        com.winlator.core.WindroidTurbo.addPanel(getContext(), findViewById(R.id.LLContent), shortcut);\n",
    )])
    with open(os.path.join(MAIN, "res", "xml", "game_mode_config.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<game-mode-config xmlns:android="http://schemas.android.com/apk/res/android"\n'
                '    android:supportsPerformanceGameMode="true"\n'
                '    android:supportsBatteryGameMode="true"\n'
                '    android:allowGameDownscaling="false"\n'
                '    android:allowGameFpsOverride="false" />\n')
    log("Turbo: per game (CPU %, RAM, Box64 Performance, game mode, performance hint)")


# ---------------------------------------------------------------------
# 25) Vortek (Mali): BC6H / BC7 textures
#     Mali GPUs can't read the BC texture formats of PC games, so Vortek
#     decodes them on the CPU. Winlator 11.0 decodes BC1..BC5 only; games
#     like PES 2021 also use BC7 (DXGI format 98) and BC6H, and then
#     "D3D11: Cannot create texture" stops the game (PES 2021: the match
#     never loads). Windroid adds BC6H + BC7 with bcdec by Sergii Kudlai
#     (MIT / Unlicense, https://github.com/iOrange/bcdec), copied below.
# ---------------------------------------------------------------------
BCDEC_H = r'''/* bcdec.h - v0.985
   provides functions to decompress blocks of BC compressed images
   written by Sergii "iOrange" Kudlai in 2022

   This library does not allocate memory and is trying to use as less stack as possible

   This library was never optimized specifically for speed but for the overall size
   it has zero external dependencies and is not using any runtime functions

   This library was writtem by humans and will never contain any LLM-generated code

   Supported BC formats:
   BC1 (also known as DXT1) + it's "binary alpha" variant BC1A (DXT1A)
   BC2 (also known as DXT3)
   BC3 (also known as DXT5)
   BC4 (also known as ATI1N)
   BC5 (also known as ATI2N)
   BC6H (HDR format)
   BC7

   BC1/BC2/BC3/BC7 are expected to decompress into 4*4 RGBA blocks 8bit per component (32bit pixel)
   BC4/BC5 are expected to decompress into 4*4 R/RG blocks 8bit per component (8bit and 16bit pixel)
   BC6H is expected to decompress into 4*4 RGB blocks of either 32bit float or 16bit "half" per
   component (96bit or 48bit pixel)

   For more info, issues and suggestions please visit https://github.com/iOrange/bcdec

   Configuration:
      #define BCDEC_BC4BC5_PRECISE:
         enables more precise but slower BC4/BC5 decoding + signed/unsigned mode

   CREDITS:
      Aras Pranckevicius (@aras-p)      - BC1/BC3 decoders optimizations (up to 3x the speed)
                                        - BC6H/BC7 bits pulling routines optimizations
                                        - optimized BC6H by moving unquantize out of the loop
                                        - Split BC6H decompression function into 'half' and
                                          'float' variants

      Michael Schmidt (@RunDevelopment) - Found better "magic" coefficients for integer interpolation
                                          of reference colors in BC1 color block, that match with
                                          the floating point interpolation. This also made it faster
                                          than integer division by 3!

   bugfixes:
      @linkmauve
      @wkjarosz

   LICENSE: See end of file for license information.
*/

#ifndef BCDEC_HEADER_INCLUDED
#define BCDEC_HEADER_INCLUDED

#define BCDEC_VERSION_MAJOR 0
#define BCDEC_VERSION_MINOR 985

/* if BCDEC_STATIC causes problems, try defining BCDECDEF to 'inline' or 'static inline' */
#ifndef BCDECDEF
#ifdef BCDEC_STATIC
#define BCDECDEF    static
#else
#ifdef __cplusplus
#define BCDECDEF    extern "C"
#else
#define BCDECDEF    extern
#endif
#endif
#endif

/*  Used information sources:
    https://docs.microsoft.com/en-us/windows/win32/direct3d10/d3d10-graphics-programming-guide-resources-block-compression
    https://docs.microsoft.com/en-us/windows/win32/direct3d11/bc6h-format
    https://docs.microsoft.com/en-us/windows/win32/direct3d11/bc7-format
    https://docs.microsoft.com/en-us/windows/win32/direct3d11/bc7-format-mode-reference

    ! WARNING ! Khronos's BPTC partitions tables contain mistakes, do not use them!
    https://www.khronos.org/registry/DataFormat/specs/1.1/dataformat.1.1.html#BPTC

    ! Use tables from here instead !
    https://www.khronos.org/registry/OpenGL/extensions/ARB/ARB_texture_compression_bptc.txt

    Leaving it here as it's a nice read
    https://fgiesen.wordpress.com/2021/10/04/gpu-bcn-decoding/

    Fast half to float function from here
    https://gist.github.com/rygorous/2144712
*/

#define BCDEC_BC1_BLOCK_SIZE    8
#define BCDEC_BC2_BLOCK_SIZE    16
#define BCDEC_BC3_BLOCK_SIZE    16
#define BCDEC_BC4_BLOCK_SIZE    8
#define BCDEC_BC5_BLOCK_SIZE    16
#define BCDEC_BC6H_BLOCK_SIZE   16
#define BCDEC_BC7_BLOCK_SIZE    16

#define BCDEC_BC1_COMPRESSED_SIZE(w, h)     ((((w)>>2)*((h)>>2))*BCDEC_BC1_BLOCK_SIZE)
#define BCDEC_BC2_COMPRESSED_SIZE(w, h)     ((((w)>>2)*((h)>>2))*BCDEC_BC2_BLOCK_SIZE)
#define BCDEC_BC3_COMPRESSED_SIZE(w, h)     ((((w)>>2)*((h)>>2))*BCDEC_BC3_BLOCK_SIZE)
#define BCDEC_BC4_COMPRESSED_SIZE(w, h)     ((((w)>>2)*((h)>>2))*BCDEC_BC4_BLOCK_SIZE)
#define BCDEC_BC5_COMPRESSED_SIZE(w, h)     ((((w)>>2)*((h)>>2))*BCDEC_BC5_BLOCK_SIZE)
#define BCDEC_BC6H_COMPRESSED_SIZE(w, h)    ((((w)>>2)*((h)>>2))*BCDEC_BC6H_BLOCK_SIZE)
#define BCDEC_BC7_COMPRESSED_SIZE(w, h)     ((((w)>>2)*((h)>>2))*BCDEC_BC7_BLOCK_SIZE)

BCDECDEF void bcdec_bc1(const void* compressedBlock, void* decompressedBlock, int destinationPitch);
BCDECDEF void bcdec_bc2(const void* compressedBlock, void* decompressedBlock, int destinationPitch);
BCDECDEF void bcdec_bc3(const void* compressedBlock, void* decompressedBlock, int destinationPitch);
#ifndef BCDEC_BC4BC5_PRECISE
BCDECDEF void bcdec_bc4(const void* compressedBlock, void* decompressedBlock, int destinationPitch);
BCDECDEF void bcdec_bc5(const void* compressedBlock, void* decompressedBlock, int destinationPitch);
#else
BCDECDEF void bcdec_bc4(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned);
BCDECDEF void bcdec_bc5(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned);
BCDECDEF void bcdec_bc4_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned);
BCDECDEF void bcdec_bc5_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned);
#endif
BCDECDEF void bcdec_bc6h_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned);
BCDECDEF void bcdec_bc6h_half(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned);
BCDECDEF void bcdec_bc7(const void* compressedBlock, void* decompressedBlock, int destinationPitch);

#endif /* BCDEC_HEADER_INCLUDED */

#ifdef BCDEC_IMPLEMENTATION

static unsigned short bcdec__getu16le(const void* s) {
    unsigned short l = (unsigned short)((const unsigned char*)s)[0];
    unsigned short h = (unsigned short)((const unsigned char*)s)[1];
    return l | (h << 8);
}
static unsigned int bcdec__getu32le(const void* s) {
    unsigned int l = bcdec__getu16le(s);
    unsigned int h = bcdec__getu16le((const unsigned char*)s + 2);
    return l | (h << 16);
}
static unsigned long long bcdec__getu64le(const void* s) {
    unsigned long long l = bcdec__getu32le(s);
    unsigned long long h = bcdec__getu32le((const unsigned char*)s + 4);
    return l | (h << 32);
}

static void bcdec__color_block(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int onlyOpaqueMode) {
    unsigned short c0, c1;
    unsigned int refColors[4]; /* 0xAABBGGRR */
    unsigned char* dstColors;
    unsigned int colorIndices;
    int i, j, idx;
    unsigned int r0, g0, b0, r1, g1, b1, r, g, b;

    c0 = bcdec__getu16le(compressedBlock);
    c1 = bcdec__getu16le((const unsigned char*)compressedBlock + 2);

    /* Unpack 565 ref colors */
    r0 = (c0 >> 11) & 0x1F;
    g0 = (c0 >> 5)  & 0x3F;
    b0 =  c0        & 0x1F;

    r1 = (c1 >> 11) & 0x1F;
    g1 = (c1 >> 5)  & 0x3F;
    b1 =  c1        & 0x1F;

    /* Expand 565 ref colors to 888 */
    r = (r0 * 527 + 23) >> 6;
    g = (g0 * 259 + 33) >> 6;
    b = (b0 * 527 + 23) >> 6;
    refColors[0] = 0xFF000000 | (b << 16) | (g << 8) | r;

    r = (r1 * 527 + 23) >> 6;
    g = (g1 * 259 + 33) >> 6;
    b = (b1 * 527 + 23) >> 6;
    refColors[1] = 0xFF000000 | (b << 16) | (g << 8) | r;

    if (c0 > c1 || onlyOpaqueMode) {    /* Standard BC1 mode (also BC3 color block uses ONLY this mode) */
        /* color_2 = 2/3*color_0 + 1/3*color_1
           color_3 = 1/3*color_0 + 2/3*color_1 */
        r = ((2 * r0 + r1) *  351 +   61) >>  7;
        g = ((2 * g0 + g1) * 2763 + 1039) >> 11;
        b = ((2 * b0 + b1) *  351 +   61) >>  7;
        refColors[2] = 0xFF000000 | (b << 16) | (g << 8) | r;

        r = ((r0 + r1 * 2) *  351 +   61) >>  7;
        g = ((g0 + g1 * 2) * 2763 + 1039) >> 11;
        b = ((b0 + b1 * 2) *  351 +   61) >>  7;
        refColors[3] = 0xFF000000 | (b << 16) | (g << 8) | r;
    } else {                            /* Quite rare BC1A mode */
        /* color_2 = 1/2*color_0 + 1/2*color_1;
           color_3 = 0;                         */
        r = ((r0 + r1) * 1053 +  125) >>  8;
        g = ((g0 + g1) * 4145 + 1019) >> 11;
        b = ((b0 + b1) * 1053 +  125) >>  8;
        refColors[2] = 0xFF000000 | (b << 16) | (g << 8) | r;

        refColors[3] = 0x00000000;
    }

    colorIndices = bcdec__getu32le((const unsigned char*)compressedBlock + 4);

    /* Fill out the decompressed color block */
    dstColors = (unsigned char*)decompressedBlock;
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            idx = colorIndices & 0x03;
            ((unsigned int*)dstColors)[j] = refColors[idx];
            colorIndices >>= 2;
        }

        dstColors += destinationPitch;
    }
}

static void bcdec__sharp_alpha_block(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    unsigned short alpha;
    const unsigned char* alphaPtr;
    unsigned char* decompressed;
    int i, j;

    alphaPtr = (const unsigned char*)compressedBlock;
    decompressed = (unsigned char*)decompressedBlock;

    for (i = 0; i < 4; ++i) {
        alpha = bcdec__getu16le(alphaPtr);

        for (j = 0; j < 4; ++j) {
            decompressed[j * 4] = ((alpha >> (4 * j)) & 0x0F) * 17;
        }

        alphaPtr += 2;
        decompressed += destinationPitch;
    }
}

static void bcdec__smooth_alpha_block(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int pixelSize) {
    unsigned char* decompressed;
    unsigned char alpha[8];
    int i, j;
    unsigned long long block, indices;

    block = bcdec__getu64le(compressedBlock);
    decompressed = (unsigned char*)decompressedBlock;

    alpha[0] = block & 0xFF;
    alpha[1] = (block >> 8) & 0xFF;

    if (alpha[0] > alpha[1]) {
        /* 6 interpolated alpha values. */
        alpha[2] = (6 * alpha[0] +     alpha[1]) / 7;   /* 6/7*alpha_0 + 1/7*alpha_1 */
        alpha[3] = (5 * alpha[0] + 2 * alpha[1]) / 7;   /* 5/7*alpha_0 + 2/7*alpha_1 */
        alpha[4] = (4 * alpha[0] + 3 * alpha[1]) / 7;   /* 4/7*alpha_0 + 3/7*alpha_1 */
        alpha[5] = (3 * alpha[0] + 4 * alpha[1]) / 7;   /* 3/7*alpha_0 + 4/7*alpha_1 */
        alpha[6] = (2 * alpha[0] + 5 * alpha[1]) / 7;   /* 2/7*alpha_0 + 5/7*alpha_1 */
        alpha[7] = (    alpha[0] + 6 * alpha[1]) / 7;   /* 1/7*alpha_0 + 6/7*alpha_1 */
    }
    else {
        /* 4 interpolated alpha values. */
        alpha[2] = (4 * alpha[0] +     alpha[1]) / 5;   /* 4/5*alpha_0 + 1/5*alpha_1 */
        alpha[3] = (3 * alpha[0] + 2 * alpha[1]) / 5;   /* 3/5*alpha_0 + 2/5*alpha_1 */
        alpha[4] = (2 * alpha[0] + 3 * alpha[1]) / 5;   /* 2/5*alpha_0 + 3/5*alpha_1 */
        alpha[5] = (    alpha[0] + 4 * alpha[1]) / 5;   /* 1/5*alpha_0 + 4/5*alpha_1 */
        alpha[6] = 0x00;
        alpha[7] = 0xFF;
    }

    indices = block >> 16;
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            decompressed[j * pixelSize] = alpha[indices & 0x07];
            indices >>= 3;
        }

        decompressed += destinationPitch;
    }
}

#ifdef BCDEC_BC4BC5_PRECISE
static void bcdec__bc4_block(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int pixelSize, int isSigned) {
    signed char* sblock;
    unsigned char* ublock;
    int alpha[8];
    int i, j;
    unsigned long long block, indices;

    static int aWeights4[4] = { 13107, 26215, 39321, 52429 };
    static int aWeights6[6] = { 9363, 18724, 28086, 37450, 46812, 56173 };

    block = bcdec__getu64le(compressedBlock);

    if (isSigned) {
        alpha[0] = (char)(block & 0xFF);
        alpha[1] = (char)((block >> 8) & 0xFF);
        if (alpha[0] < -127) alpha[0] = -127;     /* -128 clamps to -127 */
        if (alpha[1] < -127) alpha[1] = -127;     /* -128 clamps to -127 */
    } else {
        alpha[0] = block & 0xFF;
        alpha[1] = (block >> 8) & 0xFF;
    }

    if (alpha[0] > alpha[1]) {
        /* 6 interpolated alpha values. */
        alpha[2] = (aWeights6[5] * alpha[0] + aWeights6[0] * alpha[1] + 32768) >> 16;   /* 6/7*alpha_0 + 1/7*alpha_1 */
        alpha[3] = (aWeights6[4] * alpha[0] + aWeights6[1] * alpha[1] + 32768) >> 16;   /* 5/7*alpha_0 + 2/7*alpha_1 */
        alpha[4] = (aWeights6[3] * alpha[0] + aWeights6[2] * alpha[1] + 32768) >> 16;   /* 4/7*alpha_0 + 3/7*alpha_1 */
        alpha[5] = (aWeights6[2] * alpha[0] + aWeights6[3] * alpha[1] + 32768) >> 16;   /* 3/7*alpha_0 + 4/7*alpha_1 */
        alpha[6] = (aWeights6[1] * alpha[0] + aWeights6[4] * alpha[1] + 32768) >> 16;   /* 2/7*alpha_0 + 5/7*alpha_1 */
        alpha[7] = (aWeights6[0] * alpha[0] + aWeights6[5] * alpha[1] + 32768) >> 16;   /* 1/7*alpha_0 + 6/7*alpha_1 */
    } else {
        /* 4 interpolated alpha values. */
        alpha[2] = (aWeights4[3] * alpha[0] + aWeights4[0] * alpha[1] + 32768) >> 16;   /* 4/5*alpha_0 + 1/5*alpha_1 */
        alpha[3] = (aWeights4[2] * alpha[0] + aWeights4[1] * alpha[1] + 32768) >> 16;   /* 3/5*alpha_0 + 2/5*alpha_1 */
        alpha[4] = (aWeights4[1] * alpha[0] + aWeights4[2] * alpha[1] + 32768) >> 16;   /* 2/5*alpha_0 + 3/5*alpha_1 */
        alpha[5] = (aWeights4[0] * alpha[0] + aWeights4[3] * alpha[1] + 32768) >> 16;   /* 1/5*alpha_0 + 4/5*alpha_1 */
        alpha[6] = isSigned ? -127 :   0;
        alpha[7] = isSigned ?  127 : 255;
    }

    indices = block >> 16;
    if (isSigned) {
        sblock = (signed char*)decompressedBlock;
        for (i = 0; i < 4; ++i) {
            for (j = 0; j < 4; ++j) {
                sblock[j * pixelSize] = (signed char)alpha[indices & 0x07];
                indices >>= 3;
            }
            sblock += destinationPitch;
        }
    } else {
        ublock = (unsigned char*)decompressedBlock;
        for (i = 0; i < 4; ++i) {
            for (j = 0; j < 4; ++j) {
                ublock[j * pixelSize] = (unsigned char)alpha[indices & 0x07];
                indices >>= 3;
            }
            ublock += destinationPitch;
        }
    }
}

static void bcdec__bc4_block_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int pixelSize, int isSigned) {
    float* decompressed;
    float alpha[8];
    int i, j;
    unsigned long long block, indices;

    block = bcdec__getu64le(compressedBlock);
    decompressed = (float*)decompressedBlock;

    if (isSigned) {
        alpha[0] = (float)((char)(block & 0xFF)) / 127.0f;
        alpha[1] = (float)((char)((block >> 8) & 0xFF)) / 127.0f;
        if (alpha[0] < -1.0f) alpha[0] = -1.0f;     /* -128 clamps to -127 */
        if (alpha[1] < -1.0f) alpha[1] = -1.0f;     /* -128 clamps to -127 */
    } else {
        alpha[0] = (float)(block & 0xFF) / 255.0f;
        alpha[1] = (float)((block >> 8) & 0xFF) / 255.0f;
    }

    if (alpha[0] > alpha[1]) {
        /* 6 interpolated alpha values. */
        alpha[2] = (6.0f * alpha[0] +        alpha[1]) / 7.0f;   /* 6/7*alpha_0 + 1/7*alpha_1 */
        alpha[3] = (5.0f * alpha[0] + 2.0f * alpha[1]) / 7.0f;   /* 5/7*alpha_0 + 2/7*alpha_1 */
        alpha[4] = (4.0f * alpha[0] + 3.0f * alpha[1]) / 7.0f;   /* 4/7*alpha_0 + 3/7*alpha_1 */
        alpha[5] = (3.0f * alpha[0] + 4.0f * alpha[1]) / 7.0f;   /* 3/7*alpha_0 + 4/7*alpha_1 */
        alpha[6] = (2.0f * alpha[0] + 5.0f * alpha[1]) / 7.0f;   /* 2/7*alpha_0 + 5/7*alpha_1 */
        alpha[7] = (       alpha[0] + 6.0f * alpha[1]) / 7.0f;   /* 1/7*alpha_0 + 6/7*alpha_1 */
    } else {
        /* 4 interpolated alpha values. */
        alpha[2] = (4.0f * alpha[0] +        alpha[1]) / 5.0f;   /* 4/5*alpha_0 + 1/5*alpha_1 */
        alpha[3] = (3.0f * alpha[0] + 2.0f * alpha[1]) / 5.0f;   /* 3/5*alpha_0 + 2/5*alpha_1 */
        alpha[4] = (2.0f * alpha[0] + 3.0f * alpha[1]) / 5.0f;   /* 2/5*alpha_0 + 3/5*alpha_1 */
        alpha[5] = (       alpha[0] + 4.0f * alpha[1]) / 5.0f;   /* 1/5*alpha_0 + 4/5*alpha_1 */
        alpha[6] = isSigned ? -1.0f : 0.0f;
        alpha[7] = 1.0f;
    }

    indices = block >> 16;
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            decompressed[j * pixelSize] = alpha[indices & 0x07];
            indices >>= 3;
        }
        decompressed += destinationPitch;
    }
}
#endif /* BCDEC_BC4BC5_PRECISE */

typedef struct bcdec__bitstream {
    unsigned long long low;
    unsigned long long high;
} bcdec__bitstream_t;

static int bcdec__bitstream_read_bits(bcdec__bitstream_t* bstream, int numBits) {
    unsigned int mask = (1 << numBits) - 1;
    /* Read the low N bits */
    unsigned int bits = (bstream->low & mask);

    bstream->low >>= numBits;
    /* Put the low N bits of "high" into the high 64-N bits of "low". */
    bstream->low |= (bstream->high & mask) << (sizeof(bstream->high) * 8 - numBits);
    bstream->high >>= numBits;
    
    return bits;
}

static int bcdec__bitstream_read_bit(bcdec__bitstream_t* bstream) {
    return bcdec__bitstream_read_bits(bstream, 1);
}

/*  reversed bits pulling, used in BC6H decoding
    why ?? just why ??? */
static int bcdec__bitstream_read_bits_r(bcdec__bitstream_t* bstream, int numBits) {
    int bits = bcdec__bitstream_read_bits(bstream, numBits);
    /* Reverse the bits. */
    int result = 0;
    while (numBits--) {
        result <<= 1;
        result |= (bits & 1);
        bits >>= 1;
    }
    return result;
}



BCDECDEF void bcdec_bc1(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    bcdec__color_block(compressedBlock, decompressedBlock, destinationPitch, 0);
}

BCDECDEF void bcdec_bc2(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    bcdec__color_block(((char*)compressedBlock) + 8, decompressedBlock, destinationPitch, 1);
    bcdec__sharp_alpha_block(compressedBlock, ((char*)decompressedBlock) + 3, destinationPitch);
}

BCDECDEF void bcdec_bc3(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    bcdec__color_block(((char*)compressedBlock) + 8, decompressedBlock, destinationPitch, 1);
    bcdec__smooth_alpha_block(compressedBlock, ((char*)decompressedBlock) + 3, destinationPitch, 4);
}

#ifndef BCDEC_BC4BC5_PRECISE
BCDECDEF void bcdec_bc4(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    bcdec__smooth_alpha_block(compressedBlock, decompressedBlock, destinationPitch, 1);
#else
BCDECDEF void bcdec_bc4(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned) {
    bcdec__bc4_block(compressedBlock, decompressedBlock, destinationPitch, 1, isSigned);
#endif
}

#ifndef BCDEC_BC4BC5_PRECISE
BCDECDEF void bcdec_bc5(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    bcdec__smooth_alpha_block(compressedBlock, decompressedBlock, destinationPitch, 2);
    bcdec__smooth_alpha_block(((char*)compressedBlock) + 8, ((char*)decompressedBlock) + 1, destinationPitch, 2);
#else
BCDECDEF void bcdec_bc5(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned) {
    bcdec__bc4_block(compressedBlock, decompressedBlock, destinationPitch, 2, isSigned);
    bcdec__bc4_block(((char*)compressedBlock) + 8, ((char*)decompressedBlock) + 1, destinationPitch, 2, isSigned);
#endif
}

#ifdef BCDEC_BC4BC5_PRECISE
BCDECDEF void bcdec_bc4_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned) {
    bcdec__bc4_block_float(compressedBlock, decompressedBlock, destinationPitch, 1, isSigned);
}

BCDECDEF void bcdec_bc5_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned) {
    bcdec__bc4_block_float(compressedBlock, decompressedBlock, destinationPitch, 2, isSigned);
    bcdec__bc4_block_float(((char*)compressedBlock) + 8, ((float*)decompressedBlock) + 1, destinationPitch, 2, isSigned);
}
#endif /* BCDEC_BC4BC5_PRECISE */

/* http://graphics.stanford.edu/~seander/bithacks.html#VariableSignExtend */
static int bcdec__extend_sign(int val, int bits) {
    return (val << (32 - bits)) >> (32 - bits);
}

static int bcdec__transform_inverse(int val, int a0, int bits, int isSigned) {
    /* If the precision of A0 is "p" bits, then the transform algorithm is:
       B0 = (B0 + A0) & ((1 << p) - 1) */
    val = (val + a0) & ((1 << bits) - 1);
    if (isSigned) {
        val = bcdec__extend_sign(val, bits);
    }
    return val;
}

/* pretty much copy-paste from documentation */
static int bcdec__unquantize(int val, int bits, int isSigned) {
    int unq, s = 0;

    if (!isSigned) {
        if (bits >= 15) {
            unq = val;
        } else if (!val) {
            unq = 0;
        } else if (val == ((1 << bits) - 1)) {
            unq = 0xFFFF;
        } else {
            unq = ((val << 16) + 0x8000) >> bits;
        }
    } else {
        if (bits >= 16) {
            unq = val;
        } else {
            if (val < 0) {
                s = 1;
                val = -val;
            }

            if (val == 0) {
                unq = 0;
            } else if (val >= ((1 << (bits - 1)) - 1)) {
                unq = 0x7FFF;
            } else {
                unq = ((val << 15) + 0x4000) >> (bits - 1);
            }

            if (s) {
                unq = -unq;
            }
        }
    }
    return unq;
}

static int bcdec__interpolate(int a, int b, int* weights, int index) {
    return (a * (64 - weights[index]) + b * weights[index] + 32) >> 6;
}

static unsigned short bcdec__finish_unquantize(int val, int isSigned) {
    int s;

    if (!isSigned) {
        return (unsigned short)((val * 31) >> 6);                   /* scale the magnitude by 31 / 64 */
    } else {
        val = (val < 0) ? -(((-val) * 31) >> 5) : (val * 31) >> 5;  /* scale the magnitude by 31 / 32 */
        s = 0;
        if (val < 0) {
            s = 0x8000;
            val = -val;
        }
        return (unsigned short)(s | val);
    }
}

/* modified half_to_float_fast4 from https://gist.github.com/rygorous/2144712 */
static float bcdec__half_to_float_quick(unsigned short half) {
    typedef union {
        unsigned int u;
        float f;
    } FP32;

    static const FP32 magic = { 113 << 23 };
    static const unsigned int shifted_exp = 0x7c00 << 13;   /* exponent mask after shift */
    FP32 o;
    unsigned int exp;

    o.u = (half & 0x7fff) << 13;                            /* exponent/mantissa bits */
    exp = shifted_exp & o.u;                                /* just the exponent */
    o.u += (127 - 15) << 23;                                /* exponent adjust */

    /* handle exponent special cases */
    if (exp == shifted_exp) {                               /* Inf/NaN? */
        o.u += (128 - 16) << 23;                            /* extra exp adjust */
    } else if (exp == 0) {                                  /* Zero/Denormal? */
        o.u += 1 << 23;                                     /* extra exp adjust */
        o.f -= magic.f;                                     /* renormalize */
    }

    o.u |= (half & 0x8000) << 16;                           /* sign bit */
    return o.f;
}

BCDECDEF void bcdec_bc6h_half(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned) {
    static char actual_bits_count[4][14] = {
        { 10, 7, 11, 11, 11, 9, 8, 8, 8, 6, 10, 11, 12, 16 },   /*  W */
        {  5, 6,  5,  4,  4, 5, 6, 5, 5, 6, 10,  9,  8,  4 },   /* dR */
        {  5, 6,  4,  5,  4, 5, 5, 6, 5, 6, 10,  9,  8,  4 },   /* dG */
        {  5, 6,  4,  4,  5, 5, 5, 5, 6, 6, 10,  9,  8,  4 }    /* dB */
    };

    /* There are 32 possible partition sets for a two-region tile.
       Each 4x4 block represents a single shape.
       Here also every fix-up index has MSB bit set. */
    static unsigned char partition_sets[32][4][4] = {
        { {128, 0,   1, 1}, {0, 0, 1, 1}, {  0, 0, 1, 1}, {0, 0, 1, 129} },   /*  0 */
        { {128, 0,   0, 1}, {0, 0, 0, 1}, {  0, 0, 0, 1}, {0, 0, 0, 129} },   /*  1 */
        { {128, 1,   1, 1}, {0, 1, 1, 1}, {  0, 1, 1, 1}, {0, 1, 1, 129} },   /*  2 */
        { {128, 0,   0, 1}, {0, 0, 1, 1}, {  0, 0, 1, 1}, {0, 1, 1, 129} },   /*  3 */
        { {128, 0,   0, 0}, {0, 0, 0, 1}, {  0, 0, 0, 1}, {0, 0, 1, 129} },   /*  4 */
        { {128, 0,   1, 1}, {0, 1, 1, 1}, {  0, 1, 1, 1}, {1, 1, 1, 129} },   /*  5 */
        { {128, 0,   0, 1}, {0, 0, 1, 1}, {  0, 1, 1, 1}, {1, 1, 1, 129} },   /*  6 */
        { {128, 0,   0, 0}, {0, 0, 0, 1}, {  0, 0, 1, 1}, {0, 1, 1, 129} },   /*  7 */
        { {128, 0,   0, 0}, {0, 0, 0, 0}, {  0, 0, 0, 1}, {0, 0, 1, 129} },   /*  8 */
        { {128, 0,   1, 1}, {0, 1, 1, 1}, {  1, 1, 1, 1}, {1, 1, 1, 129} },   /*  9 */
        { {128, 0,   0, 0}, {0, 0, 0, 1}, {  0, 1, 1, 1}, {1, 1, 1, 129} },   /* 10 */
        { {128, 0,   0, 0}, {0, 0, 0, 0}, {  0, 0, 0, 1}, {0, 1, 1, 129} },   /* 11 */
        { {128, 0,   0, 1}, {0, 1, 1, 1}, {  1, 1, 1, 1}, {1, 1, 1, 129} },   /* 12 */
        { {128, 0,   0, 0}, {0, 0, 0, 0}, {  1, 1, 1, 1}, {1, 1, 1, 129} },   /* 13 */
        { {128, 0,   0, 0}, {1, 1, 1, 1}, {  1, 1, 1, 1}, {1, 1, 1, 129} },   /* 14 */
        { {128, 0,   0, 0}, {0, 0, 0, 0}, {  0, 0, 0, 0}, {1, 1, 1, 129} },   /* 15 */
        { {128, 0,   0, 0}, {1, 0, 0, 0}, {  1, 1, 1, 0}, {1, 1, 1, 129} },   /* 16 */
        { {128, 1, 129, 1}, {0, 0, 0, 1}, {  0, 0, 0, 0}, {0, 0, 0,   0} },   /* 17 */
        { {128, 0,   0, 0}, {0, 0, 0, 0}, {129, 0, 0, 0}, {1, 1, 1,   0} },   /* 18 */
        { {128, 1, 129, 1}, {0, 0, 1, 1}, {  0, 0, 0, 1}, {0, 0, 0,   0} },   /* 19 */
        { {128, 0, 129, 1}, {0, 0, 0, 1}, {  0, 0, 0, 0}, {0, 0, 0,   0} },   /* 20 */
        { {128, 0,   0, 0}, {1, 0, 0, 0}, {129, 1, 0, 0}, {1, 1, 1,   0} },   /* 21 */
        { {128, 0,   0, 0}, {0, 0, 0, 0}, {129, 0, 0, 0}, {1, 1, 0,   0} },   /* 22 */
        { {128, 1,   1, 1}, {0, 0, 1, 1}, {  0, 0, 1, 1}, {0, 0, 0, 129} },   /* 23 */
        { {128, 0, 129, 1}, {0, 0, 0, 1}, {  0, 0, 0, 1}, {0, 0, 0,   0} },   /* 24 */
        { {128, 0,   0, 0}, {1, 0, 0, 0}, {129, 0, 0, 0}, {1, 1, 0,   0} },   /* 25 */
        { {128, 1, 129, 0}, {0, 1, 1, 0}, {  0, 1, 1, 0}, {0, 1, 1,   0} },   /* 26 */
        { {128, 0, 129, 1}, {0, 1, 1, 0}, {  0, 1, 1, 0}, {1, 1, 0,   0} },   /* 27 */
        { {128, 0,   0, 1}, {0, 1, 1, 1}, {129, 1, 1, 0}, {1, 0, 0,   0} },   /* 28 */
        { {128, 0,   0, 0}, {1, 1, 1, 1}, {129, 1, 1, 1}, {0, 0, 0,   0} },   /* 29 */
        { {128, 1, 129, 1}, {0, 0, 0, 1}, {  1, 0, 0, 0}, {1, 1, 1,   0} },   /* 30 */
        { {128, 0, 129, 1}, {1, 0, 0, 1}, {  1, 0, 0, 1}, {1, 1, 0,   0} }    /* 31 */
    };

    static int aWeight3[8] = { 0, 9, 18, 27, 37, 46, 55, 64 };
    static int aWeight4[16] = { 0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64 };

    bcdec__bitstream_t bstream;
    int mode, partition, numPartitions, i, j, partitionSet, indexBits, index, ep_i, actualBits0Mode;
    int r[4], g[4], b[4];       /* wxyz */
    unsigned short* decompressed;
    int* weights;

    decompressed = (unsigned short*)decompressedBlock;

    bstream.low = bcdec__getu64le(compressedBlock);
    bstream.high = bcdec__getu64le((const unsigned char*)compressedBlock + 8);

    r[0] = r[1] = r[2] = r[3] = 0;
    g[0] = g[1] = g[2] = g[3] = 0;
    b[0] = b[1] = b[2] = b[3] = 0;

    mode = bcdec__bitstream_read_bits(&bstream, 2);
    if (mode > 1) {
        mode |= (bcdec__bitstream_read_bits(&bstream, 3) << 2);
    }

    /* modes >= 11 (10 in my code) are using 0 one, others will read it from the bitstream */
    partition = 0;

    switch (mode) {
        /* mode 1 */
        case 0b00: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 75 bits (10.555, 10.555, 10.555) */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rx[4:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* gx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* bx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 5);        /* ry[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rz[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 0;
        } break;

        /* mode 2 */
        case 0b01: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 75 bits (7666, 7666, 7666) */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* gy[5]   */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* gz[5]   */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 7);        /* rw[6:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 7);        /* gw[6:0] */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* by[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 7);        /* bw[6:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* bz[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rx[5:0] */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* gx[5:0] */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* bx[5:0] */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 6);        /* ry[5:0] */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rz[5:0] */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 1;
        } break;

        /* mode 3 */
        case 0b00010: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (11.555, 11.444, 11.444) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rx[4:0] */
            r[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* rw[10]  */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gx[3:0] */
            g[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* gw[10]  */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* bx[3:0] */
            b[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* bw[10]  */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 5);        /* ry[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rz[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 2;
        } break;

        /* mode 4 */
        case 0b00110: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (11.444, 11.555, 11.444) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* rx[3:0] */
            r[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* rw[10]  */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* gx[4:0] */
            g[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* gw[10]  */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* bx[3:0] */
            b[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* bw[10]  */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* ry[3:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* rz[3:0] */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 3;
        } break;

        /* mode 5 */
        case 0b01010: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (11.444, 11.444, 11.555) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* rx[3:0] */
            r[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* rw[10]  */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gx[3:0] */
            g[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* gw[10]  */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* bx[4:0] */
            b[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* bw[10]  */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* ry[3:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* rz[3:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */ 
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 4;
        } break;

        /* mode 6 */
        case 0b01110: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (9555, 9555, 9555) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 9);        /* rw[8:0] */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 9);        /* gw[8:0] */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 9);        /* bw[8:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rx[4:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* gx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gx[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* bx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 5);        /* ry[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rz[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 5;
        } break;

        /* mode 7 */
        case 0b10010: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (8666, 8555, 8555) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* rw[7:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* gw[7:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* bw[7:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rx[5:0] */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* gx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* bx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 6);        /* ry[5:0] */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rz[5:0] */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 6;
        } break;

        /* mode 8 */
        case 0b10110: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (8555, 8666, 8555) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* rw[7:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* gw[7:0] */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* gy[5]   */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* bw[7:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* gz[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rx[4:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* gx[5:0] */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* zx[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* bx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 5);        /* ry[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rz[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 7;
        } break;

        /* mode 9 */
        case 0b11010: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (8555, 8555, 8666) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* rw[7:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* gw[7:0] */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* by[5]   */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 8);        /* bw[7:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* bz[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* bw[4:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 5);        /* gx[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* bx[5:0] */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 5);        /* ry[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 5);        /* rz[4:0] */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 8;
        } break;

        /* mode 10 */
        case 0b11110: {
            /* Partitition indices: 46 bits
               Partition: 5 bits
               Color Endpoints: 72 bits (6666, 6666, 6666) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rw[5:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gz[4]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream);            /* bz[0]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 1;       /* bz[1]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* by[4]   */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 6);        /* gw[5:0] */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* gy[5]   */
            b[2] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* by[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 2;       /* bz[2]   */
            g[2] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* gy[4]   */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 6);        /* bw[5:0] */
            g[3] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* gz[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 3;       /* bz[3]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 5;       /* bz[5]   */
            b[3] |= bcdec__bitstream_read_bit(&bstream) << 4;       /* bz[4]   */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rx[5:0] */
            g[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gy[3:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* gx[5:0] */
            g[3] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gz[3:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 6);        /* bx[5:0] */
            b[2] |= bcdec__bitstream_read_bits(&bstream, 4);        /* by[3:0] */
            r[2] |= bcdec__bitstream_read_bits(&bstream, 6);        /* ry[5:0] */
            r[3] |= bcdec__bitstream_read_bits(&bstream, 6);        /* rz[5:0] */
            partition = bcdec__bitstream_read_bits(&bstream, 5);    /* d[4:0]  */
            mode = 9;
        } break;

        /* mode 11 */
        case 0b00011: {
            /* Partitition indices: 63 bits
               Partition: 0 bits
               Color Endpoints: 60 bits (10.10, 10.10, 10.10) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rx[9:0] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gx[9:0] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bx[9:0] */
            mode = 10;
        } break;

        /* mode 12 */
        case 0b00111: {
            /* Partitition indices: 63 bits
               Partition: 0 bits
               Color Endpoints: 60 bits (11.9, 11.9, 11.9) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 9);        /* rx[8:0] */
            r[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* rw[10]  */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 9);        /* gx[8:0] */
            g[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* gw[10]  */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 9);        /* bx[8:0] */
            b[0] |= bcdec__bitstream_read_bit(&bstream) << 10;      /* bw[10]  */
            mode = 11;
        } break;

        /* mode 13 */
        case 0b01011: {
            /* Partitition indices: 63 bits
               Partition: 0 bits
               Color Endpoints: 60 bits (12.8, 12.8, 12.8) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 8);        /* rx[7:0] */
            r[0] |= bcdec__bitstream_read_bits_r(&bstream, 2) << 10;/* rx[10:11] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 8);        /* gx[7:0] */
            g[0] |= bcdec__bitstream_read_bits_r(&bstream, 2) << 10;/* gx[10:11] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 8);        /* bx[7:0] */
            b[0] |= bcdec__bitstream_read_bits_r(&bstream, 2) << 10;/* bx[10:11] */
            mode = 12;
        } break;

        /* mode 14 */
        case 0b01111: {
            /* Partitition indices: 63 bits
               Partition: 0 bits
               Color Endpoints: 60 bits (16.4, 16.4, 16.4) */
            r[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* rw[9:0] */
            g[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* gw[9:0] */
            b[0] |= bcdec__bitstream_read_bits(&bstream, 10);       /* bw[9:0] */
            r[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* rx[3:0] */
            r[0] |= bcdec__bitstream_read_bits_r(&bstream, 6) << 10;/* rw[10:15] */
            g[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* gx[3:0] */
            g[0] |= bcdec__bitstream_read_bits_r(&bstream, 6) << 10;/* gw[10:15] */
            b[1] |= bcdec__bitstream_read_bits(&bstream, 4);        /* bx[3:0] */
            b[0] |= bcdec__bitstream_read_bits_r(&bstream, 6) << 10;/* bw[10:15] */
            mode = 13;
        } break;

        default: {
            /* Modes 10011, 10111, 11011, and 11111 (not shown) are reserved.
               Do not use these in your encoder. If the hardware is passed blocks
               with one of these modes specified, the resulting decompressed block
               must contain all zeroes in all channels except for the alpha channel. */
            for (i = 0; i < 4; ++i) {
                for (j = 0; j < 4; ++j) {
                    decompressed[j * 3 + 0] = 0;
                    decompressed[j * 3 + 1] = 0;
                    decompressed[j * 3 + 2] = 0;
                }
                decompressed += destinationPitch;
            }

            return;
        }
    }

    numPartitions = (mode >= 10) ? 0 : 1;

    actualBits0Mode = actual_bits_count[0][mode];
    if (isSigned) {
        r[0] = bcdec__extend_sign(r[0], actualBits0Mode);
        g[0] = bcdec__extend_sign(g[0], actualBits0Mode);
        b[0] = bcdec__extend_sign(b[0], actualBits0Mode);
    }

    /* Mode 11 (like Mode 10) does not use delta compression,
       and instead stores both color endpoints explicitly.  */
    if ((mode != 9 && mode != 10) || isSigned) {
        for (i = 1; i < (numPartitions + 1) * 2; ++i) {
            r[i] = bcdec__extend_sign(r[i], actual_bits_count[1][mode]);
            g[i] = bcdec__extend_sign(g[i], actual_bits_count[2][mode]);
            b[i] = bcdec__extend_sign(b[i], actual_bits_count[3][mode]);
        }
    }

    if (mode != 9 && mode != 10) {
        for (i = 1; i < (numPartitions + 1) * 2; ++i) {
            r[i] = bcdec__transform_inverse(r[i], r[0], actualBits0Mode, isSigned);
            g[i] = bcdec__transform_inverse(g[i], g[0], actualBits0Mode, isSigned);
            b[i] = bcdec__transform_inverse(b[i], b[0], actualBits0Mode, isSigned);
        }
    }

    for (i = 0; i < (numPartitions + 1) * 2; ++i) {
        r[i] = bcdec__unquantize(r[i], actualBits0Mode, isSigned);
        g[i] = bcdec__unquantize(g[i], actualBits0Mode, isSigned);
        b[i] = bcdec__unquantize(b[i], actualBits0Mode, isSigned);
    }

    weights = (mode >= 10) ? aWeight4 : aWeight3;
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            partitionSet = (mode >= 10) ? ((i|j) ? 0 : 128) : partition_sets[partition][i][j];

            indexBits = (mode >= 10) ? 4 : 3;
            /* fix-up index is specified with one less bit */
            /* The fix-up index for subset 0 is always index 0 */
            if (partitionSet & 0x80) {
                indexBits--;
            }
            partitionSet &= 0x01;

            index = bcdec__bitstream_read_bits(&bstream, indexBits);

            ep_i = partitionSet * 2;
            decompressed[j * 3 + 0] = bcdec__finish_unquantize(
                                            bcdec__interpolate(r[ep_i], r[ep_i+1], weights, index), isSigned);
            decompressed[j * 3 + 1] = bcdec__finish_unquantize(
                                            bcdec__interpolate(g[ep_i], g[ep_i+1], weights, index), isSigned);
            decompressed[j * 3 + 2] = bcdec__finish_unquantize(
                                            bcdec__interpolate(b[ep_i], b[ep_i+1], weights, index), isSigned);
        }

        decompressed += destinationPitch;
    }
}

BCDECDEF void bcdec_bc6h_float(const void* compressedBlock, void* decompressedBlock, int destinationPitch, int isSigned) {
    unsigned short block[16*3];
    float* decompressed;
    const unsigned short* b;
    int i, j;

    bcdec_bc6h_half(compressedBlock, block, 4*3, isSigned);
    b = block;
    decompressed = (float*)decompressedBlock;
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            decompressed[j * 3 + 0] = bcdec__half_to_float_quick(*b++);
            decompressed[j * 3 + 1] = bcdec__half_to_float_quick(*b++);
            decompressed[j * 3 + 2] = bcdec__half_to_float_quick(*b++);
        }
        decompressed += destinationPitch;
    }
}

static void bcdec__swap_values(int* a, int* b) {
    a[0] ^= b[0], b[0] ^= a[0], a[0] ^= b[0];
}

BCDECDEF void bcdec_bc7(const void* compressedBlock, void* decompressedBlock, int destinationPitch) {
    static char actual_bits_count[2][8] = {
        { 4, 6, 5, 7, 5, 7, 7, 5 },     /* RGBA  */
        { 0, 0, 0, 0, 6, 8, 7, 5 },     /* Alpha */
    };

    /* There are 64 possible partition sets for a two-region tile.
       Each 4x4 block represents a single shape.
       Here also every fix-up index has MSB bit set. */
    static unsigned char partition_sets[2][64][4][4] = {
        {   /* Partition table for 2-subset BPTC */
            { {128, 0,   1, 1}, {0, 0,   1, 1}, {  0, 0, 1, 1}, {0, 0, 1, 129} }, /*  0 */
            { {128, 0,   0, 1}, {0, 0,   0, 1}, {  0, 0, 0, 1}, {0, 0, 0, 129} }, /*  1 */
            { {128, 1,   1, 1}, {0, 1,   1, 1}, {  0, 1, 1, 1}, {0, 1, 1, 129} }, /*  2 */
            { {128, 0,   0, 1}, {0, 0,   1, 1}, {  0, 0, 1, 1}, {0, 1, 1, 129} }, /*  3 */
            { {128, 0,   0, 0}, {0, 0,   0, 1}, {  0, 0, 0, 1}, {0, 0, 1, 129} }, /*  4 */
            { {128, 0,   1, 1}, {0, 1,   1, 1}, {  0, 1, 1, 1}, {1, 1, 1, 129} }, /*  5 */
            { {128, 0,   0, 1}, {0, 0,   1, 1}, {  0, 1, 1, 1}, {1, 1, 1, 129} }, /*  6 */
            { {128, 0,   0, 0}, {0, 0,   0, 1}, {  0, 0, 1, 1}, {0, 1, 1, 129} }, /*  7 */
            { {128, 0,   0, 0}, {0, 0,   0, 0}, {  0, 0, 0, 1}, {0, 0, 1, 129} }, /*  8 */
            { {128, 0,   1, 1}, {0, 1,   1, 1}, {  1, 1, 1, 1}, {1, 1, 1, 129} }, /*  9 */
            { {128, 0,   0, 0}, {0, 0,   0, 1}, {  0, 1, 1, 1}, {1, 1, 1, 129} }, /* 10 */
            { {128, 0,   0, 0}, {0, 0,   0, 0}, {  0, 0, 0, 1}, {0, 1, 1, 129} }, /* 11 */
            { {128, 0,   0, 1}, {0, 1,   1, 1}, {  1, 1, 1, 1}, {1, 1, 1, 129} }, /* 12 */
            { {128, 0,   0, 0}, {0, 0,   0, 0}, {  1, 1, 1, 1}, {1, 1, 1, 129} }, /* 13 */
            { {128, 0,   0, 0}, {1, 1,   1, 1}, {  1, 1, 1, 1}, {1, 1, 1, 129} }, /* 14 */
            { {128, 0,   0, 0}, {0, 0,   0, 0}, {  0, 0, 0, 0}, {1, 1, 1, 129} }, /* 15 */
            { {128, 0,   0, 0}, {1, 0,   0, 0}, {  1, 1, 1, 0}, {1, 1, 1, 129} }, /* 16 */
            { {128, 1, 129, 1}, {0, 0,   0, 1}, {  0, 0, 0, 0}, {0, 0, 0,   0} }, /* 17 */
            { {128, 0,   0, 0}, {0, 0,   0, 0}, {129, 0, 0, 0}, {1, 1, 1,   0} }, /* 18 */
            { {128, 1, 129, 1}, {0, 0,   1, 1}, {  0, 0, 0, 1}, {0, 0, 0,   0} }, /* 19 */
            { {128, 0, 129, 1}, {0, 0,   0, 1}, {  0, 0, 0, 0}, {0, 0, 0,   0} }, /* 20 */
            { {128, 0,   0, 0}, {1, 0,   0, 0}, {129, 1, 0, 0}, {1, 1, 1,   0} }, /* 21 */
            { {128, 0,   0, 0}, {0, 0,   0, 0}, {129, 0, 0, 0}, {1, 1, 0,   0} }, /* 22 */
            { {128, 1,   1, 1}, {0, 0,   1, 1}, {  0, 0, 1, 1}, {0, 0, 0, 129} }, /* 23 */
            { {128, 0, 129, 1}, {0, 0,   0, 1}, {  0, 0, 0, 1}, {0, 0, 0,   0} }, /* 24 */
            { {128, 0,   0, 0}, {1, 0,   0, 0}, {129, 0, 0, 0}, {1, 1, 0,   0} }, /* 25 */
            { {128, 1, 129, 0}, {0, 1,   1, 0}, {  0, 1, 1, 0}, {0, 1, 1,   0} }, /* 26 */
            { {128, 0, 129, 1}, {0, 1,   1, 0}, {  0, 1, 1, 0}, {1, 1, 0,   0} }, /* 27 */
            { {128, 0,   0, 1}, {0, 1,   1, 1}, {129, 1, 1, 0}, {1, 0, 0,   0} }, /* 28 */
            { {128, 0,   0, 0}, {1, 1,   1, 1}, {129, 1, 1, 1}, {0, 0, 0,   0} }, /* 29 */
            { {128, 1, 129, 1}, {0, 0,   0, 1}, {  1, 0, 0, 0}, {1, 1, 1,   0} }, /* 30 */
            { {128, 0, 129, 1}, {1, 0,   0, 1}, {  1, 0, 0, 1}, {1, 1, 0,   0} }, /* 31 */
            { {128, 1,   0, 1}, {0, 1,   0, 1}, {  0, 1, 0, 1}, {0, 1, 0, 129} }, /* 32 */
            { {128, 0,   0, 0}, {1, 1,   1, 1}, {  0, 0, 0, 0}, {1, 1, 1, 129} }, /* 33 */
            { {128, 1,   0, 1}, {1, 0, 129, 0}, {  0, 1, 0, 1}, {1, 0, 1,   0} }, /* 34 */
            { {128, 0,   1, 1}, {0, 0,   1, 1}, {129, 1, 0, 0}, {1, 1, 0,   0} }, /* 35 */
            { {128, 0, 129, 1}, {1, 1,   0, 0}, {  0, 0, 1, 1}, {1, 1, 0,   0} }, /* 36 */
            { {128, 1,   0, 1}, {0, 1,   0, 1}, {129, 0, 1, 0}, {1, 0, 1,   0} }, /* 37 */
            { {128, 1,   1, 0}, {1, 0,   0, 1}, {  0, 1, 1, 0}, {1, 0, 0, 129} }, /* 38 */
            { {128, 1,   0, 1}, {1, 0,   1, 0}, {  1, 0, 1, 0}, {0, 1, 0, 129} }, /* 39 */
            { {128, 1, 129, 1}, {0, 0,   1, 1}, {  1, 1, 0, 0}, {1, 1, 1,   0} }, /* 40 */
            { {128, 0,   0, 1}, {0, 0,   1, 1}, {129, 1, 0, 0}, {1, 0, 0,   0} }, /* 41 */
            { {128, 0, 129, 1}, {0, 0,   1, 0}, {  0, 1, 0, 0}, {1, 1, 0,   0} }, /* 42 */
            { {128, 0, 129, 1}, {1, 0,   1, 1}, {  1, 1, 0, 1}, {1, 1, 0,   0} }, /* 43 */
            { {128, 1, 129, 0}, {1, 0,   0, 1}, {  1, 0, 0, 1}, {0, 1, 1,   0} }, /* 44 */
            { {128, 0,   1, 1}, {1, 1,   0, 0}, {  1, 1, 0, 0}, {0, 0, 1, 129} }, /* 45 */
            { {128, 1,   1, 0}, {0, 1,   1, 0}, {  1, 0, 0, 1}, {1, 0, 0, 129} }, /* 46 */
            { {128, 0,   0, 0}, {0, 1, 129, 0}, {  0, 1, 1, 0}, {0, 0, 0,   0} }, /* 47 */
            { {128, 1,   0, 0}, {1, 1, 129, 0}, {  0, 1, 0, 0}, {0, 0, 0,   0} }, /* 48 */
            { {128, 0, 129, 0}, {0, 1,   1, 1}, {  0, 0, 1, 0}, {0, 0, 0,   0} }, /* 49 */
            { {128, 0,   0, 0}, {0, 0, 129, 0}, {  0, 1, 1, 1}, {0, 0, 1,   0} }, /* 50 */
            { {128, 0,   0, 0}, {0, 1,   0, 0}, {129, 1, 1, 0}, {0, 1, 0,   0} }, /* 51 */
            { {128, 1,   1, 0}, {1, 1,   0, 0}, {  1, 0, 0, 1}, {0, 0, 1, 129} }, /* 52 */
            { {128, 0,   1, 1}, {0, 1,   1, 0}, {  1, 1, 0, 0}, {1, 0, 0, 129} }, /* 53 */
            { {128, 1, 129, 0}, {0, 0,   1, 1}, {  1, 0, 0, 1}, {1, 1, 0,   0} }, /* 54 */
            { {128, 0, 129, 1}, {1, 0,   0, 1}, {  1, 1, 0, 0}, {0, 1, 1,   0} }, /* 55 */
            { {128, 1,   1, 0}, {1, 1,   0, 0}, {  1, 1, 0, 0}, {1, 0, 0, 129} }, /* 56 */
            { {128, 1,   1, 0}, {0, 0,   1, 1}, {  0, 0, 1, 1}, {1, 0, 0, 129} }, /* 57 */
            { {128, 1,   1, 1}, {1, 1,   1, 0}, {  1, 0, 0, 0}, {0, 0, 0, 129} }, /* 58 */
            { {128, 0,   0, 1}, {1, 0,   0, 0}, {  1, 1, 1, 0}, {0, 1, 1, 129} }, /* 59 */
            { {128, 0,   0, 0}, {1, 1,   1, 1}, {  0, 0, 1, 1}, {0, 0, 1, 129} }, /* 60 */
            { {128, 0, 129, 1}, {0, 0,   1, 1}, {  1, 1, 1, 1}, {0, 0, 0,   0} }, /* 61 */
            { {128, 0, 129, 0}, {0, 0,   1, 0}, {  1, 1, 1, 0}, {1, 1, 1,   0} }, /* 62 */
            { {128, 1,   0, 0}, {0, 1,   0, 0}, {  0, 1, 1, 1}, {0, 1, 1, 129} }  /* 63 */
        },
        {   /* Partition table for 3-subset BPTC */
            { {128, 0, 1, 129}, {0,   0,   1, 1}, {  0,   2,   2, 1}, {  2,   2, 2, 130} }, /*  0 */
            { {128, 0, 0, 129}, {0,   0,   1, 1}, {130,   2,   1, 1}, {  2,   2, 2,   1} }, /*  1 */
            { {128, 0, 0,   0}, {2,   0,   0, 1}, {130,   2,   1, 1}, {  2,   2, 1, 129} }, /*  2 */
            { {128, 2, 2, 130}, {0,   0,   2, 2}, {  0,   0,   1, 1}, {  0,   1, 1, 129} }, /*  3 */
            { {128, 0, 0,   0}, {0,   0,   0, 0}, {129,   1,   2, 2}, {  1,   1, 2, 130} }, /*  4 */
            { {128, 0, 1, 129}, {0,   0,   1, 1}, {  0,   0,   2, 2}, {  0,   0, 2, 130} }, /*  5 */
            { {128, 0, 2, 130}, {0,   0,   2, 2}, {  1,   1,   1, 1}, {  1,   1, 1, 129} }, /*  6 */
            { {128, 0, 1,   1}, {0,   0,   1, 1}, {130,   2,   1, 1}, {  2,   2, 1, 129} }, /*  7 */
            { {128, 0, 0,   0}, {0,   0,   0, 0}, {129,   1,   1, 1}, {  2,   2, 2, 130} }, /*  8 */
            { {128, 0, 0,   0}, {1,   1,   1, 1}, {129,   1,   1, 1}, {  2,   2, 2, 130} }, /*  9 */
            { {128, 0, 0,   0}, {1,   1, 129, 1}, {  2,   2,   2, 2}, {  2,   2, 2, 130} }, /* 10 */
            { {128, 0, 1,   2}, {0,   0, 129, 2}, {  0,   0,   1, 2}, {  0,   0, 1, 130} }, /* 11 */
            { {128, 1, 1,   2}, {0,   1, 129, 2}, {  0,   1,   1, 2}, {  0,   1, 1, 130} }, /* 12 */
            { {128, 1, 2,   2}, {0, 129,   2, 2}, {  0,   1,   2, 2}, {  0,   1, 2, 130} }, /* 13 */
            { {128, 0, 1, 129}, {0,   1,   1, 2}, {  1,   1,   2, 2}, {  1,   2, 2, 130} }, /* 14 */
            { {128, 0, 1, 129}, {2,   0,   0, 1}, {130,   2,   0, 0}, {  2,   2, 2,   0} }, /* 15 */
            { {128, 0, 0, 129}, {0,   0,   1, 1}, {  0,   1,   1, 2}, {  1,   1, 2, 130} }, /* 16 */
            { {128, 1, 1, 129}, {0,   0,   1, 1}, {130,   0,   0, 1}, {  2,   2, 0,   0} }, /* 17 */
            { {128, 0, 0,   0}, {1,   1,   2, 2}, {129,   1,   2, 2}, {  1,   1, 2, 130} }, /* 18 */
            { {128, 0, 2, 130}, {0,   0,   2, 2}, {  0,   0,   2, 2}, {  1,   1, 1, 129} }, /* 19 */
            { {128, 1, 1, 129}, {0,   1,   1, 1}, {  0,   2,   2, 2}, {  0,   2, 2, 130} }, /* 20 */
            { {128, 0, 0, 129}, {0,   0,   0, 1}, {130,   2,   2, 1}, {  2,   2, 2,   1} }, /* 21 */
            { {128, 0, 0,   0}, {0,   0, 129, 1}, {  0,   1,   2, 2}, {  0,   1, 2, 130} }, /* 22 */
            { {128, 0, 0,   0}, {1,   1,   0, 0}, {130,   2, 129, 0}, {  2,   2, 1,   0} }, /* 23 */
            { {128, 1, 2, 130}, {0, 129,   2, 2}, {  0,   0,   1, 1}, {  0,   0, 0,   0} }, /* 24 */
            { {128, 0, 1,   2}, {0,   0,   1, 2}, {129,   1,   2, 2}, {  2,   2, 2, 130} }, /* 25 */
            { {128, 1, 1,   0}, {1,   2, 130, 1}, {129,   2,   2, 1}, {  0,   1, 1,   0} }, /* 26 */
            { {128, 0, 0,   0}, {0,   1, 129, 0}, {  1,   2, 130, 1}, {  1,   2, 2,   1} }, /* 27 */
            { {128, 0, 2,   2}, {1,   1,   0, 2}, {129,   1,   0, 2}, {  0,   0, 2, 130} }, /* 28 */
            { {128, 1, 1,   0}, {0, 129,   1, 0}, {  2,   0,   0, 2}, {  2,   2, 2, 130} }, /* 29 */
            { {128, 0, 1,   1}, {0,   1,   2, 2}, {  0,   1, 130, 2}, {  0,   0, 1, 129} }, /* 30 */
            { {128, 0, 0,   0}, {2,   0,   0, 0}, {130,   2,   1, 1}, {  2,   2, 2, 129} }, /* 31 */
            { {128, 0, 0,   0}, {0,   0,   0, 2}, {129,   1,   2, 2}, {  1,   2, 2, 130} }, /* 32 */
            { {128, 2, 2, 130}, {0,   0,   2, 2}, {  0,   0,   1, 2}, {  0,   0, 1, 129} }, /* 33 */
            { {128, 0, 1, 129}, {0,   0,   1, 2}, {  0,   0,   2, 2}, {  0,   2, 2, 130} }, /* 34 */
            { {128, 1, 2,   0}, {0, 129,   2, 0}, {  0,   1, 130, 0}, {  0,   1, 2,   0} }, /* 35 */
            { {128, 0, 0,   0}, {1,   1, 129, 1}, {  2,   2, 130, 2}, {  0,   0, 0,   0} }, /* 36 */
            { {128, 1, 2,   0}, {1,   2,   0, 1}, {130,   0, 129, 2}, {  0,   1, 2,   0} }, /* 37 */
            { {128, 1, 2,   0}, {2,   0,   1, 2}, {129, 130,   0, 1}, {  0,   1, 2,   0} }, /* 38 */
            { {128, 0, 1,   1}, {2,   2,   0, 0}, {  1,   1, 130, 2}, {  0,   0, 1, 129} }, /* 39 */
            { {128, 0, 1,   1}, {1,   1, 130, 2}, {  2,   2,   0, 0}, {  0,   0, 1, 129} }, /* 40 */
            { {128, 1, 0, 129}, {0,   1,   0, 1}, {  2,   2,   2, 2}, {  2,   2, 2, 130} }, /* 41 */
            { {128, 0, 0,   0}, {0,   0,   0, 0}, {130,   1,   2, 1}, {  2,   1, 2, 129} }, /* 42 */
            { {128, 0, 2,   2}, {1, 129,   2, 2}, {  0,   0,   2, 2}, {  1,   1, 2, 130} }, /* 43 */
            { {128, 0, 2, 130}, {0,   0,   1, 1}, {  0,   0,   2, 2}, {  0,   0, 1, 129} }, /* 44 */
            { {128, 2, 2,   0}, {1,   2, 130, 1}, {  0,   2,   2, 0}, {  1,   2, 2, 129} }, /* 45 */
            { {128, 1, 0,   1}, {2,   2, 130, 2}, {  2,   2,   2, 2}, {  0,   1, 0, 129} }, /* 46 */
            { {128, 0, 0,   0}, {2,   1,   2, 1}, {130,   1,   2, 1}, {  2,   1, 2, 129} }, /* 47 */
            { {128, 1, 0, 129}, {0,   1,   0, 1}, {  0,   1,   0, 1}, {  2,   2, 2, 130} }, /* 48 */
            { {128, 2, 2, 130}, {0,   1,   1, 1}, {  0,   2,   2, 2}, {  0,   1, 1, 129} }, /* 49 */
            { {128, 0, 0,   2}, {1, 129,   1, 2}, {  0,   0,   0, 2}, {  1,   1, 1, 130} }, /* 50 */
            { {128, 0, 0,   0}, {2, 129,   1, 2}, {  2,   1,   1, 2}, {  2,   1, 1, 130} }, /* 51 */
            { {128, 2, 2,   2}, {0, 129,   1, 1}, {  0,   1,   1, 1}, {  0,   2, 2, 130} }, /* 52 */
            { {128, 0, 0,   2}, {1,   1,   1, 2}, {129,   1,   1, 2}, {  0,   0, 0, 130} }, /* 53 */
            { {128, 1, 1,   0}, {0, 129,   1, 0}, {  0,   1,   1, 0}, {  2,   2, 2, 130} }, /* 54 */
            { {128, 0, 0,   0}, {0,   0,   0, 0}, {  2,   1, 129, 2}, {  2,   1, 1, 130} }, /* 55 */
            { {128, 1, 1,   0}, {0, 129,   1, 0}, {  2,   2,   2, 2}, {  2,   2, 2, 130} }, /* 56 */
            { {128, 0, 2,   2}, {0,   0,   1, 1}, {  0,   0, 129, 1}, {  0,   0, 2, 130} }, /* 57 */
            { {128, 0, 2,   2}, {1,   1,   2, 2}, {129,   1,   2, 2}, {  0,   0, 2, 130} }, /* 58 */
            { {128, 0, 0,   0}, {0,   0,   0, 0}, {  0,   0,   0, 0}, {  2, 129, 1, 130} }, /* 59 */
            { {128, 0, 0, 130}, {0,   0,   0, 1}, {  0,   0,   0, 2}, {  0,   0, 0, 129} }, /* 60 */
            { {128, 2, 2,   2}, {1,   2,   2, 2}, {  0,   2,   2, 2}, {129,   2, 2, 130} }, /* 61 */
            { {128, 1, 0, 129}, {2,   2,   2, 2}, {  2,   2,   2, 2}, {  2,   2, 2, 130} }, /* 62 */
            { {128, 1, 1, 129}, {2,   0,   1, 1}, {130,   2,   0, 1}, {  2,   2, 2,   0} }  /* 63 */
        }
    };

    static int aWeight2[] = { 0, 21, 43, 64 };
    static int aWeight3[] = { 0, 9, 18, 27, 37, 46, 55, 64 };
    static int aWeight4[] = { 0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64 };

    static unsigned char sModeHasPBits = 0b11001011;

    bcdec__bitstream_t bstream;
    int mode, partition, numPartitions, numEndpoints, i, j, k, rotation, partitionSet;
    int indexSelectionBit, indexBits, indexBits2, index, index2;
    int endpoints[6][4];
    char indices[4][4];
    int r, g, b, a;
    int* weights, * weights2;
    unsigned char* decompressed;

    decompressed = (unsigned char*)decompressedBlock;

    bstream.low = bcdec__getu64le(compressedBlock);
    bstream.high = bcdec__getu64le((const unsigned char*)compressedBlock + 8);

    for (mode = 0; mode < 8 && (0 == bcdec__bitstream_read_bit(&bstream)); ++mode);

    /* unexpected mode, clear the block (transparent black) */
    if (mode >= 8) {
        for (i = 0; i < 4; ++i) {
            for (j = 0; j < 4; ++j) {
                decompressed[j * 4 + 0] = 0;
                decompressed[j * 4 + 1] = 0;
                decompressed[j * 4 + 2] = 0;
                decompressed[j * 4 + 3] = 0;
            }
            decompressed += destinationPitch;
        }

        return;
    }

    partition = 0;
    numPartitions = 1;
    rotation = 0;
    indexSelectionBit = 0;

    if (mode == 0 || mode == 1 || mode == 2 || mode == 3 || mode == 7) {
        numPartitions = (mode == 0 || mode == 2) ? 3 : 2;
        partition = bcdec__bitstream_read_bits(&bstream, (mode == 0) ? 4 : 6);
    }

    numEndpoints = numPartitions * 2;

    if (mode == 4 || mode == 5) {
        rotation = bcdec__bitstream_read_bits(&bstream, 2);

        if (mode == 4) {
            indexSelectionBit = bcdec__bitstream_read_bit(&bstream);
        }
    }

    /* Extract endpoints */
    /* RGB */
    for (i = 0; i < 3; ++i) {
        for (j = 0; j < numEndpoints; ++j) {
            endpoints[j][i] = bcdec__bitstream_read_bits(&bstream, actual_bits_count[0][mode]);
        }
    }
    /* Alpha (if any) */
    if (actual_bits_count[1][mode] > 0) {
        for (j = 0; j < numEndpoints; ++j) {
            endpoints[j][3] = bcdec__bitstream_read_bits(&bstream, actual_bits_count[1][mode]);
        }
    }

    /* Fully decode endpoints */
    /* First handle modes that have P-bits */
    if (mode == 0 || mode == 1 || mode == 3 || mode == 6 || mode == 7) {
        for (i = 0; i < numEndpoints; ++i) {
            /* component-wise left-shift */
            for (j = 0; j < 4; ++j) {
                endpoints[i][j] <<= 1;
            }
        }

        /* if P-bit is shared */
        if (mode == 1) {
            i = bcdec__bitstream_read_bit(&bstream);
            j = bcdec__bitstream_read_bit(&bstream);

            /* rgb component-wise insert pbits */
            for (k = 0; k < 3; ++k) {
                endpoints[0][k] |= i;
                endpoints[1][k] |= i;
                endpoints[2][k] |= j;
                endpoints[3][k] |= j;
            }
        } else if (sModeHasPBits & (1 << mode)) {
            /* unique P-bit per endpoint */
            for (i = 0; i < numEndpoints; ++i) {
                j = bcdec__bitstream_read_bit(&bstream);
                for (k = 0; k < 4; ++k) {
                    endpoints[i][k] |= j;
                }
            }
        }
    }

    for (i = 0; i < numEndpoints; ++i) {
        /* get color components precision including pbit */
        j = actual_bits_count[0][mode] + ((sModeHasPBits >> mode) & 1);

        for (k = 0; k < 3; ++k) {
            /* left shift endpoint components so that their MSB lies in bit 7 */
            endpoints[i][k] = endpoints[i][k] << (8 - j);
            /* Replicate each component's MSB into the LSBs revealed by the left-shift operation above */
            endpoints[i][k] = endpoints[i][k] | (endpoints[i][k] >> j);
        }

        /* get alpha component precision including pbit */
        j = actual_bits_count[1][mode] + ((sModeHasPBits >> mode) & 1);

        /* left shift endpoint components so that their MSB lies in bit 7 */
        endpoints[i][3] = endpoints[i][3] << (8 - j);
        /* Replicate each component's MSB into the LSBs revealed by the left-shift operation above */
        endpoints[i][3] = endpoints[i][3] | (endpoints[i][3] >> j);
    }

    /* If this mode does not explicitly define the alpha component */
    /* set alpha equal to 1.0 */
    if (!actual_bits_count[1][mode]) {
        for (j = 0; j < numEndpoints; ++j) {
            endpoints[j][3] = 0xFF;
        }
    }

    /* Determine weights tables */
    indexBits = (mode == 0 || mode == 1) ? 3 : ((mode == 6) ? 4 : 2);
    indexBits2 = (mode == 4) ? 3 : ((mode == 5) ? 2 : 0);
    weights = (indexBits == 2) ? aWeight2 : ((indexBits == 3) ? aWeight3 : aWeight4);
    weights2 = (indexBits2 == 2) ? aWeight2 : aWeight3;

    /* Quite inconvenient that indices aren't interleaved so we have to make 2 passes here */
    /* Pass #1: collecting color indices */
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            partitionSet = (numPartitions == 1) ? ((i | j) ? 0 : 128) : partition_sets[numPartitions - 2][partition][i][j];

            indexBits = (mode == 0 || mode == 1) ? 3 : ((mode == 6) ? 4 : 2);
            /* fix-up index is specified with one less bit */
            /* The fix-up index for subset 0 is always index 0 */
            if (partitionSet & 0x80) {
                indexBits--;
            }

            indices[i][j] = bcdec__bitstream_read_bits(&bstream, indexBits);
        }
    }

    /* Pass #2: reading alpha indices (if any) and interpolating & rotating */
    for (i = 0; i < 4; ++i) {
        for (j = 0; j < 4; ++j) {
            partitionSet = (numPartitions == 1) ? ((i|j) ? 0 : 128) : partition_sets[numPartitions - 2][partition][i][j];
            partitionSet &= 0x03;

            index = indices[i][j];

            if (!indexBits2) {
                r = bcdec__interpolate(endpoints[partitionSet * 2][0], endpoints[partitionSet * 2 + 1][0], weights, index);
                g = bcdec__interpolate(endpoints[partitionSet * 2][1], endpoints[partitionSet * 2 + 1][1], weights, index);
                b = bcdec__interpolate(endpoints[partitionSet * 2][2], endpoints[partitionSet * 2 + 1][2], weights, index);
                a = bcdec__interpolate(endpoints[partitionSet * 2][3], endpoints[partitionSet * 2 + 1][3], weights, index);
            } else {
                index2 = bcdec__bitstream_read_bits(&bstream, (i|j) ? indexBits2 : (indexBits2 - 1));
                /* The index value for interpolating color comes from the secondary index bits for the texel
                   if the mode has an index selection bit and its value is one, and from the primary index bits otherwise.
                   The alpha index comes from the secondary index bits if the block has a secondary index and
                   the block either doesn’t have an index selection bit or that bit is zero, and from the primary index bits otherwise. */
                if (!indexSelectionBit) {
                    r = bcdec__interpolate(endpoints[partitionSet * 2][0], endpoints[partitionSet * 2 + 1][0],  weights,  index);
                    g = bcdec__interpolate(endpoints[partitionSet * 2][1], endpoints[partitionSet * 2 + 1][1],  weights,  index);
                    b = bcdec__interpolate(endpoints[partitionSet * 2][2], endpoints[partitionSet * 2 + 1][2],  weights,  index);
                    a = bcdec__interpolate(endpoints[partitionSet * 2][3], endpoints[partitionSet * 2 + 1][3], weights2, index2);
                } else {
                    r = bcdec__interpolate(endpoints[partitionSet * 2][0], endpoints[partitionSet * 2 + 1][0], weights2, index2);
                    g = bcdec__interpolate(endpoints[partitionSet * 2][1], endpoints[partitionSet * 2 + 1][1], weights2, index2);
                    b = bcdec__interpolate(endpoints[partitionSet * 2][2], endpoints[partitionSet * 2 + 1][2], weights2, index2);
                    a = bcdec__interpolate(endpoints[partitionSet * 2][3], endpoints[partitionSet * 2 + 1][3],  weights,  index);
                }
            }

            switch (rotation) {
                case 1: {   /* 01 – Block format is Scalar(R) Vector(AGB) - swap A and R */
                    bcdec__swap_values(&a, &r);
                } break;
                case 2: {   /* 10 – Block format is Scalar(G) Vector(RAB) - swap A and G */
                    bcdec__swap_values(&a, &g);
                } break;
                case 3: {   /* 11 - Block format is Scalar(B) Vector(RGA) - swap A and B */
                    bcdec__swap_values(&a, &b);
                } break;
            }

            decompressed[j * 4 + 0] = r;
            decompressed[j * 4 + 1] = g;
            decompressed[j * 4 + 2] = b;
            decompressed[j * 4 + 3] = a;
        }

        decompressed += destinationPitch;
    }
}

#endif /* BCDEC_IMPLEMENTATION */

/* LICENSE:

This software is available under 2 licenses -- choose whichever you prefer.

------------------------------------------------------------------------------
ALTERNATIVE A - MIT License

Copyright (c) 2022 Sergii Kudlai

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
of the Software, and to permit persons to whom the Software is furnished to do
so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

------------------------------------------------------------------------------
ALTERNATIVE B - The Unlicense

This is free and unencumbered software released into the public domain.

Anyone is free to copy, modify, publish, use, compile, sell, or
distribute this software, either in source code form or as a compiled
binary, for any purpose, commercial or non-commercial, and by any
means.

In jurisdictions that recognize copyright laws, the author or authors
of this software dedicate any and all copyright interest in the
software to the public domain. We make this dedication for the benefit
of the public at large and to the detriment of our heirs and
successors. We intend this dedication to be an overt act of
relinquishment in perpetuity of all present and future rights to this
software under copyright law.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
IN NO EVENT SHALL THE AUTHORS BE LIABLE FOR ANY CLAIM, DAMAGES OR
OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
OTHER DEALINGS IN THE SOFTWARE.

For more information, please refer to <https://unlicense.org>

*/
'''


WINDROID_TEX16_C = r'''#define CACHE_MIN_IMAGE_WIDTH 512

#include <stdlib.h>
#include <string.h>

// ---- Windroid: texture memory saver -------------------------------------
// WINDROID_TEXTURE16=1: decoded textures are kept in 16 bits per pixel
// (R5G6B5 without alpha, B4G4R4A4 with alpha) instead of 32: half the RAM.
static int windroidTexture16 = -1;

static bool windroidLowMemory(void) {
    if (windroidTexture16 < 0) {
        const char* value = getenv("WINDROID_TEXTURE16");
        windroidTexture16 = (value && value[0] == '1') ? 1 : 0;
    }
    return windroidTexture16 == 1;
}

static int windroidBpp(void) {
    return windroidLowMemory() ? 2 : 4;
}

static bool windroidHasAlpha(VkFormat format) {
    switch (format) {
        case VK_FORMAT_BC1_RGB_UNORM_BLOCK:
        case VK_FORMAT_BC1_RGB_SRGB_BLOCK:
        case VK_FORMAT_BC4_UNORM_BLOCK:
        case VK_FORMAT_BC4_SNORM_BLOCK:
        case VK_FORMAT_BC5_UNORM_BLOCK:
        case VK_FORMAT_BC5_SNORM_BLOCK:
        case VK_FORMAT_BC6H_UFLOAT_BLOCK:
        case VK_FORMAT_BC6H_SFLOAT_BLOCK:
            return false;
        default:
            return true;
    }
}

VkFormat TextureDecoder_decompressedFormat(VkFormat format) {
    if (!windroidLowMemory()) return DECOMPRESSED_FORMAT;
    return windroidHasAlpha(format) ? VK_FORMAT_B4G4R4A4_UNORM_PACK16 : VK_FORMAT_R5G6B5_UNORM_PACK16;
}

// BGRA8 (byte 0 = B, 1 = G, 2 = R, 3 = A) -> 16 bits
static void windroidPack16(const uint8_t* src, void* dstData, int count, bool alpha) {
    uint16_t* dst = (uint16_t*)dstData;
    if (alpha) {
        for (int i = 0; i < count; i++, src += 4)
            dst[i] = (uint16_t)(((src[0] >> 4) << 12) | ((src[1] >> 4) << 8) | ((src[2] >> 4) << 4) | (src[3] >> 4));
    }
    else {
        for (int i = 0; i < count; i++, src += 4)
            dst[i] = (uint16_t)(((src[2] >> 3) << 11) | ((src[1] >> 2) << 5) | (src[0] >> 3));
    }
}
// -------------------------------------------------------------------------
'''



# ---------------------------------------------------------------------------
# Lighter big textures (per game, ON unless unticked)
# PES 2021 log: graphics grew to 3.4 GB. On this GPU a compressed (BC) texture
# is stored decoded, twice (the image + its upload buffer): about 8x its size
# on a PC. Big textures (1024 and up) are now kept at half width and height:
# a 2048x2048 stadium texture uses 4x less memory. The game draws them the
# same way (textures are sampled 0..1), only a little softer. On a phone screen
# at 800x600 or 720p the difference is hard to see.
#   env WINDROID_TEXHALF=1  (set by Windroid per game)
# ---------------------------------------------------------------------------
def patch_vortek_half():
    vortek = os.path.join(MAIN, "cpp", "vortekrenderer")
    edit(os.path.join(vortek, "include", "texture_decoder.h"), [
        ("    short width;\n    short height;\n    VkBuffer buffer;\n",
         "    short width;\n    short height;\n"
         "    short srcWidth;    // Windroid: size of the game's texture (width/height = stored size)\n"
         "    short srcHeight;\n"
         "    VkBuffer buffer;\n"),
        ("extern bool TextureDecoder_containsImage(",
         "extern void TextureDecoder_scaleCopy(TextureDecoder* textureDecoder, VkImage srcImage, VkImage dstImage, VkOffset3D* srcOffset, VkOffset3D* dstOffset, VkExtent3D* extent);\n"
         "extern bool TextureDecoder_containsImage("),
    ])
    edit(os.path.join(vortek, "src", "texture_decoder.c"), [
        ("static int windroidBpp(void) {",
         "static int windroidTexHalf = -1;\n\n"
         "static bool windroidHalf(void) {\n"
         "    if (windroidTexHalf < 0) {\n"
         "        const char* value = getenv(\"WINDROID_TEXHALF\");\n"
         "        windroidTexHalf = (value && value[0] == '1') ? 1 : 0;\n"
         "    }\n"
         "    return windroidTexHalf == 1;\n"
         "}\n\n"
         "// 2x2 average: src w*h BGRA -> dst (w/2)*(h/2) BGRA\n"
         "static void windroidShrink(const uint8_t* src, uint8_t* dst, int w, int h) {\n"
         "    int hw = w / 2, hh = h / 2;\n"
         "    for (int y = 0; y < hh; y++) {\n"
         "        const uint8_t* r0 = src + (size_t)(y * 2) * w * 4;\n"
         "        const uint8_t* r1 = r0 + (size_t)w * 4;\n"
         "        uint8_t* d = dst + (size_t)y * hw * 4;\n"
         "        for (int x = 0; x < hw; x++, r0 += 8, r1 += 8, d += 4) {\n"
         "            for (int c = 0; c < 4; c++) d[c] = (uint8_t)((r0[c] + r0[c + 4] + r1[c] + r1[c + 4] + 2) >> 2);\n"
         "        }\n"
         "    }\n"
         "}\n\n"
         "static int windroidBpp(void) {"),
    ])
    td = os.path.join(vortek, "src", "texture_decoder.c")
    with open(td, encoding="utf-8") as f:
        text = f.read()
    old_name = 'sprintf(filename, CACHE_DIR "/%lx-%dx%d-%d%s.imd", hash, image->width, image->height, image->format, windroidLowMemory() ? "-16" : "");'
    assert text.count(old_name) == 2, "texture cache names changed"
    text = text.replace(old_name, 'sprintf(filename, CACHE_DIR "/%lx-%dx%d-%d%s%s.imd", hash, image->width, image->height, image->format, windroidLowMemory() ? "-16" : "", image->width != image->srcWidth ? "-h" : "");')
    old_decode = text[text.index("        if (dstImage->width >= CACHE_MIN_IMAGE_WIDTH && dstImage->height >= CACHE_MIN_IMAGE_WIDTH) {\n"):
                      text.index("        munmap(data, srcBuffer->memory->allocationSize);\n")]
    new_decode = (
        "        if (dstImage->srcWidth >= CACHE_MIN_IMAGE_WIDTH && dstImage->srcHeight >= CACHE_MIN_IMAGE_WIDTH) {\n"
        "            int memorySize = (dstImage->srcWidth / 4) * (dstImage->srcHeight / 4) * blockSize;\n"
        "            hash = murmurHash64(imageData, memorySize, dstImage->format);\n"
        "            isCachedImage = readCachedImage(dstImage, hash);\n"
        "        }\n\n"
        "        if (!isCachedImage) {\n"
        "            int sw = dstImage->srcWidth, sh = dstImage->srcHeight;\n"
        "            bool half = dstImage->width != sw;\n"
        "            if (windroidLowMemory() || half) {\n"
        "                uint8_t* full = malloc((size_t)sw * sh * 4);\n"
        "                if (full) {\n"
        "                    memset(full, 0, (size_t)sw * sh * 4);\n"
        "                    BCDecoder_decode(imageData, full, sw, sh, bcN, isNoAlphaU, textureDecoder->threadPool);\n"
        "                    if (half) windroidShrink(full, full, sw, sh);   // in place: each row is read before it is written\n"
        "                    int count = dstImage->width * dstImage->height;\n"
        "                    if (windroidLowMemory()) windroidPack16(full, dstImage->decompressedData, count, windroidHasAlpha(dstImage->format));\n"
        "                    else memcpy(dstImage->decompressedData, full, (size_t)count * 4);\n"
        "                    free(full);\n"
        "                }\n"
        "            }\n"
        "            else BCDecoder_decode(imageData, dstImage->decompressedData, sw, sh, bcN, isNoAlphaU, textureDecoder->threadPool);\n"
        "            if (hash > 0) writeImageToCache(textureDecoder, dstImage, hash);\n"
        "        }\n\n")
    assert "windroidPack16(full, dstImage->decompressedData, dstImage->width * dstImage->height" in old_decode
    text = text.replace(old_decode, new_decode)
    with open(td, "w", encoding="utf-8") as f:
        f.write(text)
    edit(td, [
        ("    newImage->width = imageInfo->extent.width;\n    newImage->height = imageInfo->extent.height;\n",
         "    newImage->width = imageInfo->extent.width;\n    newImage->height = imageInfo->extent.height;\n"
         "    newImage->srcWidth = newImage->width;\n    newImage->srcHeight = newImage->height;\n"
         "    if (windroidHalf() && newImage->width >= 1024 && newImage->height >= 1024 && !(newImage->width & 7) && !(newImage->height & 7)\n"
         "        && imageInfo->extent.depth == 1) {\n"
         "        newImage->width /= 2;\n"
         "        newImage->height /= 2;\n"
         "        imageInfo->extent.width = newImage->width;\n"
         "        imageInfo->extent.height = newImage->height;\n"
         "    }\n"),
        ("bool TextureDecoder_containsImage(TextureDecoder* textureDecoder, VkImage image) {",
         "// a copy between images: half-size textures get half the offsets and size\n"
         "void TextureDecoder_scaleCopy(TextureDecoder* textureDecoder, VkImage srcImage, VkImage dstImage, VkOffset3D* srcOffset, VkOffset3D* dstOffset, VkExtent3D* extent) {\n"
         "    int si = indexOfImage(textureDecoder, srcImage), di = indexOfImage(textureDecoder, dstImage);\n"
         "    TextureDecoder_Image* s = si != -1 ? textureDecoder->images.elements[si] : NULL;\n"
         "    TextureDecoder_Image* d = di != -1 ? textureDecoder->images.elements[di] : NULL;\n"
         "    bool sh = s && s->width != s->srcWidth, dh = d && d->width != d->srcWidth;\n"
         "    if (!sh && !dh) return;\n"
         "    if (sh) { srcOffset->x /= 2; srcOffset->y /= 2; }\n"
         "    if (dh) { dstOffset->x /= 2; dstOffset->y /= 2; }\n"
         "    extent->width = extent->width > 1 ? extent->width / 2 : 1;\n"
         "    extent->height = extent->height > 1 ? extent->height / 2 : 1;\n"
         "}\n\n"
         "bool TextureDecoder_containsImage(TextureDecoder* textureDecoder, VkImage image) {"),
    ])
    edit(os.path.join(vortek, "src", "request_handler.c"), [
        ("    vulkanWrapper.vkCmdCopyImage(commandBuffer, srcImage, srcImageLayout, dstImage, dstImageLayout, regionCount, regions);\n",
         "    if (context->textureDecoder) {\n"
         "        for (uint32_t i = 0; i < regionCount; i++)\n"
         "            TextureDecoder_scaleCopy(context->textureDecoder, srcImage, dstImage, &regions[i].srcOffset, &regions[i].dstOffset, &regions[i].extent);\n"
         "    }\n"
         "    vulkanWrapper.vkCmdCopyImage(commandBuffer, srcImage, srcImageLayout, dstImage, dstImageLayout, regionCount, regions);\n"),
        ("    vulkanWrapper.vkCmdCopyImage2(commandBuffer, &copyImageInfo);\n",
         "    if (context->textureDecoder) {\n"
         "        for (uint32_t i = 0; i < copyImageInfo.regionCount; i++) {\n"
         "            VkImageCopy2* r = (VkImageCopy2*)&copyImageInfo.pRegions[i];\n"
         "            TextureDecoder_scaleCopy(context->textureDecoder, copyImageInfo.srcImage, copyImageInfo.dstImage, &r->srcOffset, &r->dstOffset, &r->extent);\n"
         "        }\n"
         "    }\n"
         "    vulkanWrapper.vkCmdCopyImage2(commandBuffer, &copyImageInfo);\n"),
    ])
    # each game's texture store: its own folder (set by Windroid), not the app's cache
    # folder (Android empties that one by itself when it grows: PES lost 3 GB that way)
    with open(td, encoding="utf-8") as f:
        text = f.read()
    pairs = [
        ('static int windroidTexHalf = -1;\n',
         'static const char* windroidCacheDir(void) {\n'
         '    const char* dir = getenv("WINDROID_TEXSTORE_DIR");\n'
         '    return (dir && dir[0]) ? dir : NULL;\n'
         '}\n\n'
         'static int windroidTexHalf = -1;\n'),
        ('    char filename[128] = {0};\n    sprintf(filename, CACHE_DIR "/%lx-',
         '    char filename[1024] = {0};\n    if (!windroidCacheDir()) return false;\n    sprintf(filename, "%s/%lx-'),
        ('    char filename[128] = {0};\n    sprintf(filename, CACHE_DIR "/%lx-',
         '    char filename[1024] = {0};\n    sprintf(filename, "%s/%lx-'),
        ('.imd", hash, image->width', '.imd", windroidCacheDir(), hash, image->width'),
        ('    createDirectory(CACHE_DIR);\n    size_t size', '    createDirectory((char*)windroidCacheDir());\n    size_t size'),
        ('    if (textureDecoder->imageCacheSize == 0) return;\n    createDirectory(CACHE_DIR);\n',
         '    if (textureDecoder->imageCacheSize == 0 || !windroidCacheDir()) return;\n'
         '    createDirectory((char*)windroidCacheDir());\n'
         '    char sizeFile[1024] = {0};\n'
         '    sprintf(sizeFile, "%s/.cache-size", windroidCacheDir());\n'),
        ('fileGetContents(CACHE_DIR "/.cache-size", NULL, NULL)', 'fileGetContents(sizeFile, NULL, NULL)'),
        ('findFirstFile(CACHE_DIR, &fileInfo)', 'findFirstFile((char*)windroidCacheDir(), &fileInfo)'),
        ('filePutContents(CACHE_DIR "/.cache-size", value', 'filePutContents(sizeFile, value'),
    ]
    for old, new in pairs:
        if old.startswith('    char filename[128]') and 'return false' in new:
            assert old in text; text = text.replace(old, new, 1)   # readCachedImage (first)
        elif old.startswith('    char filename[128]'):
            assert old in text; text = text.replace(old, new, 1)   # writeImageToCache (second)
        else:
            assert old in text, old
            text = text.replace(old, new)
    assert all("CACHE_DIR" not in l for l in text.splitlines() if not l.startswith("#define")), "Vortek cache dir still used"
    with open(td, "w", encoding="utf-8") as f:
        f.write(text)
    log("Vortek: big textures (1024+) at half size when 'Lighter big textures' is on (4x less memory)")

def patch_vortek_bc7():
    vortek = os.path.join(MAIN, "cpp", "vortekrenderer")
    with open(os.path.join(vortek, "include", "windroid_bcdec.h"), "w", encoding="utf-8") as f:
        f.write(BCDEC_H)
    edit(os.path.join(vortek, "include", "bc_decoder.h"), [
        ("#define BC_BLOCK 4u\n",
         "#define BC_BLOCK 4u\n\n"
         "// Windroid: BC6H + BC7 (bcdec, MIT)\n"
         "#define BCDEC_STATIC\n"
         "#define BCDEC_IMPLEMENTATION\n"
         "#include \"windroid_bcdec.h\"\n"),
        ("    }\n}\n\nstatic inline void BCDecoder_decode(",
         "        case 6:\n"
         "        case 7: {\n"
         "            const uint8_t* block = task->src;\n"
         "            for (int y = task->startY; y < task->endY; y += BC_BLOCK, task->dst += dy) {\n"
         "                uint8_t* dstRow = task->dst;\n"
         "                for (int x = 0; x < task->width; x += BC_BLOCK, block += 16, dstRow += dx) {\n"
         "                    uint8_t rgba[64];\n"
         "                    if (task->bcN == 7) bcdec_bc7(block, rgba, 16);\n"
         "                    else {\n"
         "                        float rgb[48];\n"
         "                        bcdec_bc6h_float(block, rgb, 12, task->isSigned);\n"
         "                        for (int p = 0; p < 16; p++) {\n"
         "                            for (int c = 0; c < 3; c++) {\n"
         "                                float v = rgb[p * 3 + c];\n"
         "                                rgba[p * 4 + c] = (uint8_t)(v <= 0.0f ? 0 : (v >= 1.0f ? 255 : v * 255.0f + 0.5f));\n"
         "                            }\n"
         "                            rgba[p * 4 + 3] = 255;\n"
         "                        }\n"
         "                    }\n"
         "                    for (int j = 0; j < BC_BLOCK && (y + j) < task->height; j++) {\n"
         "                        uint8_t* d = dstRow + j * stride;\n"
         "                        const uint8_t* s = rgba + j * 16;\n"
         "                        for (int i = 0; i < BC_BLOCK && (x + i) < task->width; i++, d += 4, s += 4) {\n"
         "                            d[0] = s[2];   // BGRA\n"
         "                            d[1] = s[1];\n"
         "                            d[2] = s[0];\n"
         "                            d[3] = s[3];\n"
         "                        }\n"
         "                    }\n"
         "                }\n"
         "            }\n"
         "            break;\n"
         "        }\n"
         "    }\n}\n\nstatic inline void BCDecoder_decode("),
        ("    const bool isSigned = (bcN == 4 || bcN == 5) && !isNoAlphaU;\n",
         "    const bool isSigned = (bcN == 4 || bcN == 5 || bcN == 6) && !isNoAlphaU;\n"),
        # big textures are cut in 8 parts, one per core (was 4)
        ("    int numTasks = height >= 512 ? 4 : (height >= 128 ? 2 : 1);\n",
         "    int numTasks = height >= 1024 ? 8 : (height >= 512 ? 4 : (height >= 128 ? 2 : 1));\n"),
    ])
    edit(os.path.join(vortek, "src", "texture_decoder.c"), [
        ("#define CACHE_MIN_IMAGE_WIDTH 1024\n", "#define CACHE_MIN_IMAGE_WIDTH 512\n"),
    ])
    edit(os.path.join(vortek, "src", "vk_context.c"), [
        ("    context->threadPool = ThreadPool_init(4);\n",
         "    context->threadPool = ThreadPool_init(8);\n"),
    ])
    edit(os.path.join(vortek, "src", "texture_decoder.c"), [
        ("        case VK_FORMAT_BC5_SNORM_BLOCK:\n            return true;\n        default:\n            return false;\n    }\n}\n\nstatic int indexOfBoundBuffer",
         "        case VK_FORMAT_BC5_SNORM_BLOCK:\n"
         "        case VK_FORMAT_BC6H_UFLOAT_BLOCK:\n"
         "        case VK_FORMAT_BC6H_SFLOAT_BLOCK:\n"
         "        case VK_FORMAT_BC7_UNORM_BLOCK:\n"
         "        case VK_FORMAT_BC7_SRGB_BLOCK:\n"
         "            return true;\n        default:\n            return false;\n    }\n}\n\nstatic int indexOfBoundBuffer"),
        ("            *blockSize = 16;\n            *bcN = 5;\n            break;\n",
         "            *blockSize = 16;\n            *bcN = 5;\n            break;\n"
         "        case VK_FORMAT_BC6H_UFLOAT_BLOCK:\n"
         "            *isNoAlphaU = true;\n"
         "        case VK_FORMAT_BC6H_SFLOAT_BLOCK:\n"
         "            *blockSize = 16;\n"
         "            *bcN = 6;\n"
         "            break;\n"
         "        case VK_FORMAT_BC7_UNORM_BLOCK:\n"
         "        case VK_FORMAT_BC7_SRGB_BLOCK:\n"
         "            *blockSize = 16;\n"
         "            *bcN = 7;\n"
         "            break;\n"),
    ])
    # Texture memory saver: decoded textures in 16 bits (R5G6B5 / B4G4R4A4)
    # instead of 32 bits = half the RAM for every decoded texture (and half
    # the store on the phone). On when WINDROID_TEXTURE16=1 (per game).
    td = os.path.join(vortek, "src", "texture_decoder.c")
    with open(td, encoding="utf-8") as f:
        text = f.read()
    def sub(old, new, count=1):
        nonlocal text
        if text.count(old) != count:
            sys.exit(f"[windroid] ERROR: texture_decoder.c changed ({old[:50]})")
        text = text.replace(old, new)
    sub("#define CACHE_MIN_IMAGE_WIDTH 512\n", WINDROID_TEX16_C)
    sub("    size_t size = image->width * image->height * 4;\n",
        "    size_t size = image->width * image->height * windroidBpp();\n", 2)
    sub('    sprintf(filename, CACHE_DIR "/%lx-%dx%d-%d.imd", hash, image->width, image->height, image->format);\n',
        '    sprintf(filename, CACHE_DIR "/%lx-%dx%d-%d%s.imd", hash, image->width, image->height, image->format, windroidLowMemory() ? "-16" : "");\n', 2)
    sub("            BCDecoder_decode(imageData, dstImage->decompressedData, dstImage->width, dstImage->height, bcN, isNoAlphaU, textureDecoder->threadPool);\n",
        "            if (windroidLowMemory()) {\n"
        "                uint8_t* full = malloc((size_t)dstImage->width * dstImage->height * 4);\n"
        "                if (full) {\n"
        "                    memset(full, 0, (size_t)dstImage->width * dstImage->height * 4);\n"
        "                    BCDecoder_decode(imageData, full, dstImage->width, dstImage->height, bcN, isNoAlphaU, textureDecoder->threadPool);\n"
        "                    windroidPack16(full, dstImage->decompressedData, dstImage->width * dstImage->height, windroidHasAlpha(dstImage->format));\n"
        "                    free(full);\n"
        "                }\n"
        "            }\n"
        "            else BCDecoder_decode(imageData, dstImage->decompressedData, dstImage->width, dstImage->height, bcN, isNoAlphaU, textureDecoder->threadPool);\n")
    sub("    imageInfo->format = DECOMPRESSED_FORMAT;\n",
        "    imageInfo->format = TextureDecoder_decompressedFormat(newImage->format);\n")
    sub("        viewFormats[0] = DECOMPRESSED_FORMAT;\n",
        "        viewFormats[0] = TextureDecoder_decompressedFormat(newImage->format);\n")
    sub("    imageBufferInfo.size = imageInfo->extent.width * imageInfo->extent.height * 4;\n",
        "    imageBufferInfo.size = imageInfo->extent.width * imageInfo->extent.height * windroidBpp();\n")
    sub("    int imageSize = newImage->width * newImage->height * 4;\n",
        "    int imageSize = newImage->width * newImage->height * windroidBpp();\n")
    with open(td, "w", encoding="utf-8") as f:
        f.write(text)
    edit(os.path.join(vortek, "include", "texture_decoder.h"), [(
        "extern bool isCompressedFormat(VkFormat format);\n",
        "extern bool isCompressedFormat(VkFormat format);\n"
        "extern VkFormat TextureDecoder_decompressedFormat(VkFormat format);\n",
    )])
    edit(os.path.join(vortek, "src", "request_handler.c"), [(
        "        createInfo.format = DECOMPRESSED_FORMAT;\n        createInfo.subresourceRange.levelCount = 1;\n",
        "        createInfo.format = TextureDecoder_decompressedFormat(createInfo.format);\n        createInfo.subresourceRange.levelCount = 1;\n",
    )])
    edit(os.path.join(vortek, "src", "vulkan_helper.c"), [(
        "        vulkanWrapper.vkGetPhysicalDeviceFormatProperties(physicalDevice, DECOMPRESSED_FORMAT, formatProperties);\n",
        "        vulkanWrapper.vkGetPhysicalDeviceFormatProperties(physicalDevice, TextureDecoder_decompressedFormat(format), formatProperties);\n",
    )])
    log("Vortek: BC6H + BC7 textures decoded for Mali (PES 2021 and newer games) + texture memory saver (16-bit)")


# ---------------------------------------------------------------------
# 26) "Starting up..." box: black, white text, navy circle
# ---------------------------------------------------------------------
PROTON_JAVA = r'''package com.winlator.core;

import android.app.Activity;
import android.app.AlertDialog;
import android.net.Uri;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;

// Windroid Gaming - Proton Wine (Valve's Proton 11 Wine, built for Winlator-type
// apps by the GameNative project: github.com/GameNative/proton-wine).
// "Install Wine" in Settings now offers to download the newest x86_64 build
// (the one that runs with Box64, like Windroid's own Wine) and installs it the
// normal Winlator way. Then a container can be made with it.
public final class WindroidProton {
    // all releases (GameNative marks them "testing", so ".../releases/latest" finds none)
    private static final String RELEASES = "https://api.github.com/repos/GameNative/proton-wine/releases?per_page=10";
    private static final String SITE = "https://github.com/GameNative/proton-wine";

    private WindroidProton() {}

    // A Wine built for a normal Linux PC (Kron4ek's Proton, ...) keeps its server
    // files in /tmp, and Android has no /tmp: the install stopped with
    // "wineserver: mkdir /tmp/.wine-10317: No such file or directory".
    // Wine always goes into its own folder (the prefix) before it uses that path,
    // so "/tmp/.wine-%u" becomes "./.wine-%u" (inside the prefix, like Wine's own
    // Android build does). Same file size; only wineserver and ntdll.so change.
    public static void fixForAndroid(File wineDir) {
        String[] names = {"bin/wineserver", "lib/wine/x86_64-unix/wineserver", "lib/wine/x86_64-unix/ntdll.so",
                          "lib/wine/i386-unix/ntdll.so", "lib64/wine/x86_64-unix/ntdll.so", "lib64/wine/x86_64-unix/wineserver"};
        for (String name : names) {
            File f = new File(wineDir, name);
            try {
                if (!f.isFile() || java.nio.file.Files.isSymbolicLink(f.toPath())) continue;
                byte[] data = java.nio.file.Files.readAllBytes(f.toPath());
                byte[] find = "/tmp/.wine-%u".getBytes("US-ASCII");
                int changed = 0;
                for (int i = 0; i + find.length <= data.length; i++) {
                    boolean hit = true;
                    for (int j = 0; j < find.length && hit; j++) hit = data[i + j] == find[j];
                    if (!hit) continue;
                    int end = i;
                    while (end < data.length && data[end] != 0) end++;
                    // "/tmp/.wine-%u..." -> "./.wine-%u..." + 3 zero bytes
                    byte[] rest = java.util.Arrays.copyOfRange(data, i + 5, end);
                    data[i] = '.';
                    data[i + 1] = '/';
                    System.arraycopy(rest, 0, data, i + 2, rest.length);
                    for (int k = i + 2 + rest.length; k < end; k++) data[k] = 0;
                    changed++;
                    i = end;
                }
                if (changed > 0) {
                    java.nio.file.Files.write(f.toPath(), data);
                    f.setExecutable(true, false);
                    WindroidDebugLogs.note("Wine made ready for Android (no /tmp): " + name);
                }
            }
            catch (Throwable e) {}
        }
    }

    public static void choose(final Activity activity, final Runnable fromFile, final Callback<Uri> downloaded) {
        String[] items = {"\u2B07 Proton Wine 11 (download the newest, x86_64)", "\uD83D\uDCC1 From a file on the phone"};
        new AlertDialog.Builder(activity)
            .setTitle("Install Wine")
            .setItems(items, (d, which) -> {
                if (which == 0) download(activity, downloaded);
                else fromFile.run();
            })
            .show();
    }

    private static HttpURLConnection open(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection)new URL(url).openConnection();
        c.setRequestProperty("User-Agent", "Windroid-Gaming");
        c.setRequestProperty("Accept", "application/vnd.github+json");
        c.setConnectTimeout(20000);
        c.setReadTimeout(60000);
        c.setInstanceFollowRedirects(true);
        return c;
    }

    private static String readAll(String url) throws Exception {
        HttpURLConnection c = open(url);
        int code = c.getResponseCode();
        if (code != 200) throw new Exception(url + " answered " + code);
        try (InputStream in = c.getInputStream()) {
            return new String(StreamUtils.copyToByteArray(in), "UTF-8");
        }
    }

    // the Winlator "Wine type" package: proton-wine-<version>-x86_64.wcp.xz
    private static boolean wanted(String name, int pass) {
        String n = name.toLowerCase(Locale.ENGLISH);
        return n.contains("x86_64") && n.endsWith(".xz") && (pass == 1 || n.startsWith("proton-wine"));
    }

    // {url, name, size, release}: first GitHub's list of releases, else the web pages
    private static String[] findPackage(Activity activity, final TextView text) throws Exception {
        String apiError;
        try {
            JSONArray releases = new JSONArray(readAll(RELEASES));
            for (int pass = 0; pass < 2; pass++) {
                for (int r = 0; r < releases.length(); r++) {
                    JSONObject release = releases.getJSONObject(r);
                    JSONArray assets = release.getJSONArray("assets");
                    for (int i = 0; i < assets.length(); i++) {
                        JSONObject a = assets.getJSONObject(i);
                        if (wanted(a.getString("name"), pass))
                            return new String[]{a.getString("browser_download_url"), a.getString("name"), String.valueOf(a.optLong("size")), release.optString("tag_name")};
                    }
                }
            }
            apiError = "no x86_64 .xz package in the newest releases";
        }
        catch (Throwable e) {
            apiError = e.getMessage();
        }
        activity.runOnUiThread(() -> text.setText("Looking on the releases page..."));
        // the same thing from the web pages (when GitHub's list answers "too many requests")
        String feed = readAll(SITE + "/releases.atom");
        java.util.regex.Matcher tags = java.util.regex.Pattern.compile("/releases/tag/([^\"<&]+)").matcher(feed);
        while (tags.find()) {
            String tag = tags.group(1);
            String page = readAll(SITE + "/releases/expanded_assets/" + tag);
            java.util.regex.Matcher links = java.util.regex.Pattern.compile("href=\"(/GameNative/proton-wine/releases/download/[^\"]+)\"").matcher(page);
            String best = null;
            while (links.find()) {
                String link = links.group(1), file = link.substring(link.lastIndexOf('/') + 1);
                if (wanted(file, 0)) { best = link; break; }
                if (best == null && wanted(file, 1)) best = link;
            }
            if (best != null) return new String[]{"https://github.com" + best, best.substring(best.lastIndexOf('/') + 1), "0", tag};
        }
        throw new Exception("no Proton Wine package found (" + apiError + ")");
    }

    private static void download(final Activity activity, final Callback<Uri> downloaded) {
        final TextView text = new TextView(activity);
        int pad = Math.round(20 * activity.getResources().getDisplayMetrics().density);
        text.setPadding(pad, pad, pad, pad);
        text.setText("Looking for the newest Proton Wine...");
        final AlertDialog dialog = new AlertDialog.Builder(activity).setTitle("Proton Wine").setView(text).setCancelable(false).show();
        new Thread(() -> {
            String error = null;
            File file = new File(activity.getCacheDir(), "proton-wine.wcp.xz");
            try {
                String[] found = findPackage(activity, text);
                String url = found[0], name = found[1];
                long size = Long.parseLong(found[2]);
                final String shown = name + " (" + found[3] + ")";
                HttpURLConnection d = open(url);
                long total = size > 0 ? size : d.getContentLengthLong();
                try (InputStream in = d.getInputStream(); FileOutputStream out = new FileOutputStream(file)) {
                    byte[] buf = new byte[1 << 16];
                    long done = 0, lastShown = 0;
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                        done += n;
                        if (done - lastShown > (2 << 20)) {
                            lastShown = done;
                            final String line = shown + "\n" + (done >> 20) + " MB" + (total > 0 ? " of " + (total >> 20) + " MB" : "");
                            activity.runOnUiThread(() -> text.setText(line));
                        }
                    }
                }
                WindroidDebugLogs.note("Proton Wine downloaded: " + shown);
            }
            catch (Throwable e) {
                error = e.getMessage() != null ? e.getMessage() : e.toString();
                file.delete();
            }
            final String err = error;
            activity.runOnUiThread(() -> {
                dialog.dismiss();
                if (err != null) {
                    new AlertDialog.Builder(activity).setTitle("Proton Wine")
                        .setMessage("Download failed:\n" + err + "\n\nYou can download it yourself from github.com/GameNative/proton-wine (Releases, the x86_64 .wcp.xz file) and choose \"From a file\".")
                        .setPositiveButton(android.R.string.ok, null).show();
                }
                else downloaded.call(Uri.fromFile(file));
            });
        }).start();
    }
}
'''


def patch_proton():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidProton.java"), "w", encoding="utf-8") as f:
        f.write(PROTON_JAVA)
    edit(os.path.join(java, "SettingsFragment.java"), [
        ("        view.findViewById(R.id.BTInstallWine).setOnClickListener((v) -> selectWineFileForInstall());\n",
         "        view.findViewById(R.id.BTInstallWine).setOnClickListener((v) -> com.winlator.core.WindroidProton.choose(getActivity(), () -> selectWineFileForInstall(true), (uri) -> {\n"
         "            selectWineFileForInstall(false);\n"
         "            if (selectWineFileCallback != null) selectWineFileCallback.call(uri);\n"
         "        }));\n"),
        ("    private void selectWineFileForInstall() {\n        final Context context = getContext();\n",
         "    private void selectWineFileForInstall() {\n        selectWineFileForInstall(true);\n    }\n\n"
         "    // Windroid: pick=false only prepares the install (Proton Wine was downloaded)\n"
         "    private void selectWineFileForInstall(boolean pick) {\n        final Context context = getContext();\n"),
        ("        intent.setType(\"*/*\");\n        getActivity().startActivityFromFragment(this, intent, MainActivity.OPEN_FILE_REQUEST_CODE);\n    }\n",
         "        intent.setType(\"*/*\");\n        if (pick) getActivity().startActivityFromFragment(this, intent, MainActivity.OPEN_FILE_REQUEST_CODE);\n    }\n"),
    ])
    # Winlator showed the Wine Version section (install / remove) only in its
    # developer build: Windroid always shows it
    edit(os.path.join(java, "SettingsFragment.java"), [
        ("        if (MainActivity.DEBUG_MODE) {\n            view.findViewById(R.id.LLWineInstallation).setVisibility(View.VISIBLE);\n        }\n",
         "        view.findViewById(R.id.LLWineInstallation).setVisibility(View.VISIBLE);   // Windroid: always (Proton Wine)\n"),
    ])
    # Installing a Wine: everything Wine prints goes to Download/Windroid/wine_install_log.txt
    # (an install that fails was silent), and the Wine settings window that
    # finishes the install is announced (press OK in it)
    edit(os.path.join(java, "core", "WineInstaller.java"), [
        ('        File wineBin = new File(binDir, "wine");\n',
         '        WindroidProton.fixForAndroid(wineDir);   // Windroid: Wine built for a PC (no /tmp on Android)\n'
         '        File wineBin = new File(binDir, "wine");\n'),
        ("        guestProgramLauncherComponent.setTerminationCallback((status) -> Executors.newSingleThreadExecutor().execute(() -> {\n"
         "            if (status > 0) {\n",
         "        final java.io.File windroidLog = new java.io.File(android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS), \"Windroid/wine_install_log.txt\");\n"
         "        windroidLog.getParentFile().mkdirs();\n"
         "        FileUtils.writeString(windroidLog, \"Installing \" + wineInfo + \" (\" + wineInfo.path + \")\\n\");\n"
         "        final Callback<String> windroidLogLine = (line) -> {\n"
         "            try (java.io.FileWriter w = new java.io.FileWriter(windroidLog, true)) { w.write(line + \"\\n\"); } catch (Exception e) {}\n"
         "        };\n"
         "        ProcessHelper.addDebugCallback(windroidLogLine);\n"
         "        activity.runOnUiThread(() -> android.widget.Toast.makeText(activity, \"Preparing Wine... when the Wine settings window opens, press OK in it\", android.widget.Toast.LENGTH_LONG).show());\n"
         "        guestProgramLauncherComponent.setTerminationCallback((status) -> Executors.newSingleThreadExecutor().execute(() -> {\n"
         "            ProcessHelper.removeDebugCallback(windroidLogLine);\n"
         "            windroidLogLine.call(\"--- finished, status \" + status);\n"
         "            if (status > 0) {\n"),
    ])
    log("Settings > Install Wine: download Proton Wine 11 (GameNative) or a file")


def patch_game_tabs():
    # game settings: the tabs in the middle (Win Components, Environment
    # Variables, ...) on a beige bar, same place, same names
    layout = os.path.join(MAIN, "res", "layout", "shortcut_settings_dialog.xml")
    with open(layout, encoding="utf-8") as f:
        text = f.read()
    old = ('            android:background="@drawable/tab_layout_background"\n'
           '            app:tabTextColor="?attr/tabTextColor"\n')
    if text.count(old) != 1:
        sys.exit("[windroid] ERROR: game settings tabs changed")
    text = text.replace(old,
        '            android:background="#8c7556"\n'
        '            app:tabTextColor="#efe4d2"\n'
        '            app:tabSelectedTextColor="#ffffff"\n'
        '            app:tabIndicatorColor="#ffffff"\n')
    with open(layout, "w", encoding="utf-8") as f:
        f.write(text)
    log("game settings: beige tabs")

    # OK in a game's settings saves EVERY value in the game (Winlator saved only the
    # ones that differed from the container, so changing the container changed the game)
    import re
    dialog = os.path.join(MAIN, "java", "com", "winlator", "contentdialog", "ShortcutSettingsDialog.java")
    with open(dialog, encoding="utf-8") as f:
        text = f.read()
    pattern = re.compile(r'shortcut\.putExtra\("(screenSize|graphicsDriver|dxwrapper|dxwrapperConfig|graphicsDriverConfig|audioDriver|audioDriverConfig|wincomponents|box64Preset)", '
                         r'!(\w+)\.equals\(shortcut\.container\.get\w+\(\)\) ?\? \2 : null\);')
    text, n = pattern.subn(r'shortcut.putExtra("\1", \2);   // Windroid: always kept in the game', text)
    if n != 9:
        sys.exit(f"[windroid] ERROR: game settings save changed ({n}/9)")
    with open(dialog, "w", encoding="utf-8") as f:
        f.write(text)
    log("game settings: each game keeps all its own settings (the container can't change them)")


def patch_preloader():
    res = os.path.join(MAIN, "res")
    with open(os.path.join(res, "drawable", "windroid_preloader_bg.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">\n'
                '    <solid android:color="#000000" />\n'
                f'    <stroke android:width="2dp" android:color="{NAVY}" />\n'
                '    <corners android:radius="14dp" />\n'
                '</shape>\n')
    layout = os.path.join(res, "layout", "preloader_dialog.xml")
    edit(layout, [
        ('android:background="?attr/preloaderBackground"', 'android:background="@drawable/windroid_preloader_bg"'),
        ('            android:indeterminateDrawable="?attr/progressBarIndeterminateImage" />',
         '            style="@android:style/Widget.Material.ProgressBar.Large"\n'
         f'            android:indeterminateTint="{NAVY}"\n'
         '            android:indeterminateTintMode="src_in" />'),
        ('            android:textColor="?attr/colorPrimaryText" />',
         '            android:textStyle="bold"\n            android:textColor="#ffffff" />'),
    ])
    log("Starting up box: black, white text, navy circle")


# ---------------------------------------------------------------------
# 27) Box64 0.4.5 - brunodev85's own build for Winlator
#     (github.com/brunodev85/winlator/installable_components/box64).
#     DynaCache: Box64 keeps the x86 code it already translated on the
#     phone (~/.cache/box64), so a game starts faster from the 2nd time.
#     A plain upstream build (0.4.4) stopped at once on the phone; Bruno's
#     build is made for Winlator's Android environment. Only the package
#     path inside is changed (com.winlator -> com.windroid, same length).
#     0.3.6 stays the default; 0.4.5 is chosen per game (Game settings >
#     Box64 version) or in Settings > Box64 Version.
# ---------------------------------------------------------------------
BOX64_VERSION = "0.4.5"
BOX64_URL = "https://raw.githubusercontent.com/brunodev85/winlator/main/installable_components/box64/box64-0.4.5.tzst"
BOX64_SHA256 = "ba9e8acb06b9d8a33b8c8fadda6b2790b313ee38659232b59c0752ae00209911"


# Box64 0.4.5 writes its translations (DynaCache) when it gets SIGQUIT, but
# then it also hands SIGQUIT to Wine, and Wine kills one thread of the game
# for it. This 7-instruction patch makes SIGQUIT "save only": Box64 writes
# everything it translated so far and the game keeps running untouched.
# So Windroid can save every minute while you play (progress is never lost).
# Tested under qemu: the cache file is written mid-run, the program's own
# handler is not called, it keeps running, and the next run loads the cache.
# Addresses are for the exact file checked by BOX64_SHA256.
#   my_sigactionhandler_oldcode_64, right after unlockMutex():
#     if (sig == SIGQUIT) { SerializeAllMapping(); relockMutex(); return 1; }
#   (return 1 = the same "signal ignored" exit Box64 uses for SIG_IGN)
#   The 6-instruction stub lives in DynaCacheList (only used by "box64 -dl").
def box64_quiet_save(binary):
    d = bytearray(binary)
    phoff = struct.unpack_from("<Q", d, 0x20)[0]
    loads = []
    for i in range(struct.unpack_from("<H", d, 0x38)[0]):
        ptype, _, off, va, _, filesz = struct.unpack_from("<IIQQQQ", d, phoff + i * 56)
        if ptype == 1:
            loads.append((va, off, filesz))

    def at(va):
        for v, o, s in loads:
            if v <= va < v + s:
                return va - v + o
        sys.exit(f"[windroid] ERROR: box64 address {va:#x} not found")

    def word(va):
        return struct.unpack_from("<I", d, at(va))[0]

    def b(pc, t, op=0x14000000):
        return op | (((t - pc) >> 2) & 0x3ffffff)

    hook, back, ignored, serialize, stub = 0x34b74594, 0x34b74598, 0x34b748b8, 0x34b965c0, 0x34b99f90
    if (word(hook), word(back), word(ignored), word(stub)) != (0xb941ee81, 0xb9001be0, 0xb9401be0, 0xa9bb7bfd):
        log("WARNING: box64 is not the expected build - translations save only when the game closes")
        return binary
    code = [
        0xb941ee81,                                                   # ldr  w1, [x20, #492]   (moved here)
        0x71000e7f,                                                   # cmp  w19, #3           (SIGQUIT?)
        0x54000001 | ((((back - (stub + 8)) >> 2) & 0x7ffff) << 5),   # b.ne back              (other signals: as before)
        0xb9001be0,                                                   # str  w0, [sp, #24]     (Locks)
        b(stub + 16, serialize, 0x94000000),                          # bl   SerializeAllMapping
        b(stub + 20, ignored),                                        # b    relockMutex + return 1
    ]
    for i, w in enumerate(code):
        struct.pack_into("<I", d, at(stub + 4 * i), w)
    struct.pack_into("<I", d, at(hook), b(hook, stub))
    log("box64: SIGQUIT = save translations only (the game keeps running)")
    return bytes(d)


def patch_box64():
    import hashlib, urllib.request
    if os.environ.get("WINDROID_SKIP_BOX64"):
        log("Box64 0.4.5 skipped (WINDROID_SKIP_BOX64)")
        return
    data = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(BOX64_URL, timeout=120) as r:
                data = r.read()
            break
        except Exception as e:
            log(f"Box64 download failed ({e}), retry {attempt + 1}")
    if data is None or hashlib.sha256(data).hexdigest() != BOX64_SHA256:
        log(f"WARNING: Box64 {BOX64_VERSION} not added (download failed or changed) - keeping Box64 0.3.6 only")
        return
    target = os.path.join(MAIN, "assets", "box64", f"box64-{BOX64_VERSION}.tzst")
    with open(target, "wb") as f:
        f.write(data)
    patch_tzst(target, {"./usr/local/bin/box64": box64_quiet_save})   # + /data/data/com.winlator -> com.windroid
    core = os.path.join(MAIN, "java", "com", "winlator", "core")
    edit(os.path.join(core, "GeneralComponents.java"), [(
        "items = new String[]{DefaultVersion.BOX64};",
        f'items = new String[]{{DefaultVersion.BOX64, "{BOX64_VERSION}"}};',
    )])
    edit(os.path.join(MAIN, "java", "com", "winlator", "contentdialog", "AboutDialog.java"), [(
        '                "Windroid Gaming by Ahmed Elmhor - Made in Egypt",\n',
        '                "Windroid Gaming by Ahmed Elmhor - Made in Egypt",\n'
        f'                "Box64 {BOX64_VERSION} (ptitSeb, Winlator build by brunodev85)",\n',
    )])
    log(f"Box64 {BOX64_VERSION} (Winlator build) added - choose it per game or in Settings > Box64 Version")

# ---------------------------------------------------------------------
if __name__ == "__main__":
    patch_gradle()
    patch_names()
    patch_sources()
    if not os.environ.get("WINDROID_SKIP_ASSETS"):
        patch_assets()
    patch_icon()
    patch_gamepad_profile()
    patch_wallpapers()
    patch_themes()
    patch_debug_logs()
    patch_file_manager()
    patch_taskbar()
    patch_desktop()
    patch_triple_tap()
    patch_logo()
    patch_ui_identity()
    patch_gaming_menu()
    patch_dxvk_logs()
    patch_controls_button()
    patch_dxvk_options()
    patch_sarek()
    patch_storage_access()
    patch_dx_chooser()
    patch_settings_tabs()
    patch_game_settings()
    patch_turbo()
    patch_vortek_bc7()
    patch_vortek_half()
    patch_preloader()
    patch_game_tabs()
    patch_proton()
    patch_box64()
    log("done - Windroid Gaming is ready to build")
