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
                      f'<string name="app_name">{APP_NAME}</string>')], required=False)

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
    private static final String[] ERROR_MARKERS = {"info:", "warn:", "err:", "error", "exception", "fatal", "failed", "crash", "segfault", "sigsegv", "unhandled", "not found", "cannot"};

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
                if (body) errors++;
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
        sb.append("\n========== FULL LOG ==========\n");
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

    private static void showSession(final Activity activity, final File file) {
        final String log = readFile(file);
        final String content = summarize(file, log) + log;
        TextView textView = new TextView(activity);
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
                ClipboardManager clipboard = (ClipboardManager)activity.getSystemService(Context.CLIPBOARD_SERVICE);
                clipboard.setPrimaryClip(ClipData.newPlainText("Windroid Gaming logs", content));
                AppUtils.showToast(activity, "Copied");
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
        "                if (!winStarted[0] && !window.getClassName().isEmpty() && window.getHeight() > 1 && com.winlator.core.WindroidDesktop.isStartWindow(window.getClassName())) {\n",
    ), (
        "        preloaderDialog.show(R.string.starting_up);\n",
        "        preloaderDialog.show(R.string.starting_up);\n"
        "        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {\n"
        "            if (com.winlator.core.WindroidDesktop.isWaiting()) preloaderDialog.close();\n"
        "        }, 25000);\n",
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

    // the computer: hide "Starting up..." when windesk.exe is on screen (25 s at most)
    public static boolean isStartWindow(String className) {
        if (!waitForDesktop) return true;
        if ("windesk.exe".equalsIgnoreCase(className) || System.currentTimeMillis() - startTime > 25000) {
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
    refresh(TRUE);
    ShowWindow(hDesk, SW_SHOWNOACTIVATE);
    SetWindowPos(hDesk, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    runLoop();
    return 0;
}
'''

WINDESK_EXE = """
eNrkvXtcVHUaPz4zMIgXOlhMoYlSYaClK5kFqcXoTB1sKCpNKy0LIy1tTWfUSlScmfI0jbFlbbW11baX2tqtNjeRNLnFRUtRUzHU
8FKd46ihFgKm830/z+ecYVCr/f5e3/9+vopz+9w/z/15Ps/k3V1iijGZTLH4Pxw2mUpN4l+O6bf/LcH/5w0oO8+0svuXl5SaXV9e
Mn76jLmps+f8/qE5989KLbj/0Ud/70594MHUOZ5HU2c8muq49Y7UWb+f9uDQhIQeaXob+U6TadpTPUxrBl76iNFui2mopafFMsh0
CA9xFpPp2YGm5gtwnyiGZjbp9xYxbvpnpQf+l8Ev25+24M1UFE0VrxON1hPPeO5yazJ9mG4adnH0C4upJC7qsSXd9OGvrEn5IDON
4Kx/dZ+km1TrL9cb6n5wgZtGf1Af0CFT5+T0f1Px39Bp97vvpwez/sfCC9blH/aufOgcUTB/P7WHcgdwPXZWuZyhs0U5MUc0Fo/L
dvPZ5RaIcvH0PRHleuC65xzlHpg7l+5TAwPxx/JLcFM+dIZoj9caa27qh6tqPnseY28fr8/dZGpIF/ONtZxdzj1zbmQvm/Vyceco
N+fBmb8vMIk9bNHLxZ9Vbozp/yf/qgoLh0oDfHwvDcgxTZCVb2XvoVQ5YN18mdmUWV/LkIbHLXiMPGyLfpDxUFiclXe3R5IL8kfJ
5obiLMJr98P4+CQ+KglvSRZTwOQvd9+0mtZaffE7/Clvpuq23DSzKXC+kmg89zGep97OzT9+qdnkzTK7x2eWy97q1ClVNM7V1Ld6
C5oJraJnaVV+cmFxR0+z20kXi8fnLaVZnSc9NT8cDgdK2vCQWe/fIr1YoT2IN9IAIl9oP0HDCNUVE/E5qn3vAjeqjkJBR2CJynWd
/nKqnIF3nWumr9cwjPMjtOMKWivPs5jkoK2KLwnV59HEFevL9Biw5qGMIxAvB61P0wvFkZaqvvIt0A89D5tSVVgywT7BPn7inXeg
zQw5ODMNG5GyDAvgCgw0/yPdlBl+UA7EDhzGI58dH+otZ9dIvt9jMVarIOP28Fey0tYiSx8Nl/3lnn1yYMQ9qJwZDsR528ySbwoK
BuIwD99K3NVaLRgELaT++Q7c+8OSb6aZFz7/EjMuJrTk7uXMLC+z8DKEG9Ra3piEN9F02PbA39Np17ZS4WDC+6fCYVmxqEnfYHs+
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
+TIOFfbfl87n6Nykey4xDvDdhzXSfe4jxt5IllDYg2gtUhH8GMN6o0NphhEegYWXPSCCfRcg7vheg/5TRIfVidWA2pK/+kfygiB6
FluShf+HkbeVYR2IOzVVIPCk2DMOApfwbo24V8QPP0vBAReIeP2dQT7dhxFwvBB5/q2vO6nc6NZPCKYO6PQxX6ePb/JU//kA84r9
D7DXD0We1bNkURERc4FTbLTTgqLSkbk6g/TuBHdfLfHR5r9yxUgp5OooFY9c2NaT2/elEWCpg7dTe+KcNDcFy6/bLC2/lDHq5nhQ
tSreAdvltXykl51P/uVshB7yMj4JSA8OXF9logOy7kU3I6POSTXmc6AtFkAYdDQye3MgtG4NOghoq/uEhvPF/eIQqMTVkkICeLfj
8F9t6AN/q7tfBDpf/oRh+IMaYZR5ARXVT3AuWLvBwtZxt2XRpTRmlNlRw4MFsYNn+I5EyEbJe1DwQr2geZFTL3j+Z0bB4ZRqAIlY
qqeelYiFjC5h20j0x8ZU9RAQT/vczE5psuP9YWq6ODn2CZtjR2xWUgwwg+VtyF+eThFHo/RQoJT6++gQCBXg5vuYhEc+lULAWfe2
3Xovm2+7IyrkAdQWcbNUhMr3FdmREIOVku7nEBxTjUm3wqhjy5gU0Ew67kkXUd8UaBMDj4l6eRkfiqmncYtDMXFj0/mAoWkJypxY
aTKJMzGBIQ/Srivj2bP6MSKwSf8nvd9gxquXGC4zYn1DPhvDp8BX3Rc5clVDJ83rlSpc2O9bjimQ1QWI1cGV6SFVnIgMWu/9XIgs
Mg9mKc01n5YrB1SBQtmHkXONBKq8MZTebr1hrOq7kwOYrsVbNgSFbbFTCcebxNqSeHCB4OZJY3QLDfuZ6Q9MFbUYLyslTKmSo459
VoUHDsYmlJSEB/bVrz30a8cUcT2oX7/Wr+v5aqQsCg/8p/7+Vf26766u35+5T7x/Qr8+fF/X75feLd6fr18t+vXYXdHthQdu0a+V
+vU/+vUv+vV5/bpUv87Rrw+cMZ6v9fmt169l+vWf+vVV/fqMfn1Cvz6sX+/Wr+P063X69f/bOqJ//XrmOj6jX5/Qrw/r17v16zj9
ep1+Haxf++rXHvq1Y7Lev379Wr+u169l+vWf+vVV/fqMfn1Cvz6sX+/Wr+P063X6dbB+7atfe+hXwk/uX79+rV/X69eye7ruz/MT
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
x+B2f+mK8WfsM5qu94qb3tTJtqCdJPXMq0GJq6a2Xb+Q93R4aiOPc518j+jcApq1evFs8ve887J4jwmp2nX3Pja3WXm20df9gj23
k0eusZxcwDLumtn4rLnz7un2g0fZrHq9q6KT7QK1vUvS7Te+lut6jGz+8WDqp2VTZGuiZepzEwbpdl5OS+nwfoJI8eaeg5lMe21b
w8Mp79IXyBLUPSWsN3YNrI2/rvO06yA59J/cSdHLoxzmrcgZMOZLvMuOKxe8QmY+/GZXuNRh3Jd87qqBsL+a0f9e0otow/aW25yT
Mg8nmI/8snxQVvCnYxE/3S/vPzDtw74V6g6M920ZcEcG3IkBv0xq63K/JMx15TaXtwubix0PnypuZb5oiySp+Zqbza7dUjTw776Q
t2q4LHmH/8bjGT2Sd7m8vDfqWy/JaUORPKpxh00ntVcWVg56Kj7Hz1iX4qLbFfBy3n923egtO/hgfmkjs3mr4i3q7q8TGPA6BryG
Aa9lwCOkEzbMVY3xiDo3Wto96cwkedLglhYd3QQpTVvcvTl0yEODsY8WL9uUzd15EPA10OkamwF35gf2O/XoivRiyJvuV3MuXjFf
UjK8Z14O97wT7F8Nm7zIYZSXz4CbNNg5Ycf6HO6eJHjfpGO/XMbzPAbsuWLf2hbrc7nrgqkbax/3DdC2ve2een7ny4wF/AV+nS6y
ImbmcPf2hfF4kDNVsG/09DnPcriKllDf8c4Kf8bzT/3SDJfvyuEuG049b9i37IzY+IR434fYy6zTe9+6tL7LX3o6cXjiyvzizCNJ
BqwVRuE2H3O4m2JZUzY+O1JuT++w9fW74dVxcGjYLNkpc+/7TVZL8qz353scuPvILaFR4cjyjcfT354Z2ik51ll85WNhZmvnQ68f
vZwcOXmTiSSh/IN1+Q9Li8VNLogOmBe5rDw3uih+3rrBGaZNxi2ce9Jp5wXhBxfL0ozZ5jOsz3zOFiobc4Nv7bj76UzwyvUnnxyX
HfqxJNnraItBho6a5bOknz32nzauN21Q9xnt0lOXl9oXuO60nZLb6sEEuw1PbQUDCwwFq0MKxi2OGrTNl9EfFz972p+B8b2I8pTL
dxuyR75smLD6Lnf7S5SvpIwwXllc8SHVSRjl4bg9UGSpO814f6nNGd8ZmTnczdsgv/veL1iM708x3jdgPGc1zfnIaZbHvdidFTX5
28ebvHsqi8O773JP2MDzUcaGnRlw0mNx1ccpbKdDK7zMh34c59E7v3Ph5JNmLooc46XmYeuzrnznB0VsznVSN74Z6XN0xRvWsSvZ
+5pD/W5h/YQbHYf3H/zqQjb3ymLIL8DlA4/3rm3RwADz3U9BvmRvv72dyeoKP3ZL8+j3AHfPaNqLMd4x8oMzvXwr3ePjXu2XTc0K
bCiNTl8+5K1LzIWRgWscP1cYLXTR+rxb6Xbm2R8PhhQX/ae/hWXlFqNo193DP137s9R0xasuQxOyfxTK9pZ08Pok+8tEmn528tMb
PZ3WGXn+de+qbbeF564vLWv61P0oLzPea8GNiWmSbp2zh2c4x81cNLzTCmmnNuqiuOSI5ZJT53uYNT42b4X7SLsW938kDT+2WhGZ
0nFh//uGNmta+T13jel2+qLPqGPcETsrxUe+fhKrxg6yO+LybbZJ3BLH3t49nfcI2t8eEBE91HzOsMItjTs4H3ed2dXM5fP4fdbO
zXVjT0ou+t4szQQp2J3g5fGrxG6i4/VeG7WcdjXQT3HtfXMjrmCdp3P05INl8VN/RA7ttucPlwODR86L3ZLl9bpNnFNKhKdw5ZnQ
ttvaHv4z43rHwII+lS7bfrxe1r9eoR1vcLpPwLFV0nXZnvXVXweUXhOuc7S+lihI1sTlpO1a5RQwu9jmTY+s4XFjWy9Z+3bf3pxz
rWM/fJNK9+W5bDxyI0j7bqyQ08utpWRHzOWwv6RDz/7IdD360ff28K0jpm/cZhhY71wLW0FxwzKX7fvH6Ybdfv2s0bU3RTOndnO/
csvBnH240GAma1Sgp3Cz4ND4o81G/7w76arhy/NxaQky1cIB/rOuxfE63rxqWjjQVLbj0vsB/veGtbM+XVTv/TMrx6i8oa1dWzw7
mf3o5ITFvXaKEu86pp00mfUtYO3x7S4DGkuTPMymzO+z94HPnsgbvlYBHsrHAROHbhk/y5i7cmmv+X8JDy03ObawR9e1bZyOvfea
23/49pQ5RzSppzRXrcrGO0+6JT7bc7liw/1dfwwQzEueO+i624lBnN1HDfx3HjvbJXtL7IPhF/i7f4R13ZmlvLalQn30vWDz5ou+
rrnm31oz8LPTvmfzVyYecV71JYB1np/QMf5Kb36/hXnck40B/zcNnZLAgBMzbmcv253LjV/GmmJivHbZyTv12mmsQV5bgPThAD91
We8bvefniLdkxlS4pPZ42vK2+5qp/jHuy8fkRqwZ2e6sec/s9MYuGtn5nJWtzLZdu1xi9inizJBpkjO8c9dl+ZPun+UWenn2C5cp
+nzvu37Ti+vLe83ffDtijNuGx4P6yoJ3noHnfWo/H6kbE9LyMpRvDeWnZ/a7GtY7Vnkll5val5Jvruw0xqWlII+r2ALPH1nljFrY
dx3/5jw3xTHtT7lpU1n25wPJvZ0Pu8WGtbrV6miSSjOjT7f9/c46H+mQX9Lj0ZQFi04/5trubei4I2qvi2VifJrdOo9Xly6vkCRu
dnyyOs/7bYxv+Zz7T/PFiZpj9bTJ3hUNBmzMnd8gU5rY+31s1x673Lb9p9WTldpn0r27ppR15h37Fu6dM3BMLPBTEdyU8Y9XmX4u
PJ3W9kKYq/pC70lZLsWqzz0/XJvhmsdNnQDr3YEhuxxfJyS/VGRz9zdl8Y4/2Dh1N+fTz0l963msXbq1w4Nvt2M7ijNGbT7cW3ok
qWfzL637x+be/d7ATpvLTVhxptcn3ZiJ7W+d4M0IOO9x7o99s1k5iz7sadDk3gWX68Jl3W5GrdFUhq6NmHLmSIcM4bJCRfOOhwLP
bTh/y/b9mkjRyThXuYnbvaluDHyZ7J9SdX7pXVnKti2z9s9u+tboQsSzNYO50l17nfp2HlXw0rDb6yN3XvPcllW9bclNPdY6ubDL
Q78xOdyDQYgfxrtbsurmlxFybkH7xgukK3dbXznquonfyrR3UFmeo+uZSd25ua4LujYpMNhi6NvG4/wuX06U7ZrrrRjfR41qtSLR
CehxEUWPowLmt7m+LZd7YBiUl7Xdh/28Ln9wYGb+0Rbh80W7p90PHmlw+6LjoNKKkpdAv2OBvg8dXWafUSLd/vzl8IRRh2Yt083/
j4HsU4dWC3O5itUsVpmRT3ZPRn8kM/A/pc/q5st253GXXwd4VdHmKamjd3CuZ3O3dIXxbBB/t+Mx6fj6KcAfWCI+Woe++mvoi1Lg
hzY1o2Dzaecd253J5Z46DfUJ+vGWu2jZqre9NW4nneIe7Uo/ZVQgy+GR9ech1d4LqxuJbI/C9wcA31tyDdNS7w9Zu/Sn7JhtwSqH
IkffJk7Gx/r2tRcq3t9jH5oW9abApzg0dLmhc0J46asbqu6LMo7UDzHolcs9lAfrqaZT46hpBS4lbtDeD1DfRpmSRi26lrRN9XSO
TQ6bXrnh42C2WfITzpitw9UB1jsf7w0dNKWrmqrPA6o+8Z290mp/n+a136s2zNoT8KjqLeDDIIA5nayXmxyqr75t7ZFk3ir8+Iyg
qfcDM3tPDtnltuXx9PoNFRHhMd2m1hs9Y4pQ/eKAddvTrdyaFC27NWfnbAgYpjbt8MI2qAljPBoz4EYMmMuAmzJgMwbMYcDmDDhY
c+yEov1IcbJudcPWN2ZJY1edm/KwaIJw24+GK7557LvTlsEfNGN8b82ALRmw177n/CUHS1yvdNwhqFgX+2hq8sxxeactnXbKdeZb
GywdFbW7UzvS/8+o/h85YEBZfmUud9954D+fj/8ju6zJow2GlpJYjwqnib3WDYpZsiHl2FgX2c6TE+cbzV/tVvEx6PZX5+suG6xH
3JuzYcniwc16z9o7N9DtSlvRs233DHf96BOSeCjQS3Jk2Mbdoc3KV85obtP7oPFTaUrQny+lTzavbHtlQuPJucA/syn+WFHY3/vt
iTKPbUELko+/Np7tWDLZb6lnS/OdJvC8x3qPdlaWVVeSYX42ohp4o/PJIo090LdiaPP4Yw3j53e6P9M9m6teAe9P+XLFvmTyaVdh
HjfmGcyPPROUBo3ZFpcvlghiX77fM6etf/SLOZ8lE+K2SbcM8tq3bMmIwbwNIU3np9/lJu0QikaBeUX8j5Vpu0pzudHegG82A6JY
jP3ClAPKBice3OUqPKn3rzLqk+jW7/N5/7vcgxegPsO1/dOajpo9NS6Xe/IO9m8ct2jkyx42P/K4J/7C+V48dFdn7tRXxdncvRVA
r9/yu80Zl7j1wNdsbhLudxqsdnhRkbVld8H94ac/FDZhDz3YvHXbU4+WvO4oPPTR/kC9o/kb2Yz68da15c5onstdnwrlbSySGc9o
6v3sZC73fCnkp7ruyvkxp/uJQ2lOCS6zu3o8KVm8waZHD02XVm6pdkX95X9Nn3nO7bBfG24ud/V8XB8rXoQy6jMy5YF37tdSp0Ph
K+x2nczz2/biwepvg7aK93eNnnlqetyGyMBx64T97wqUQy+WJLT7NtNngF1LWXg7x6Oue4sO+cSuW9L7bZsjMYWi3YP7Z4zibQyY
6HVwd3riaaeNJoknLzyNyGz2L/htyODv2zOe5zDOb3MZsCmDvjdnrA9GjPyFn3+Mnv0jh7t+JfRnVmL8au7pQT+e2kv3iHeeuX+l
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
TlfE6fI4XQOnS+L0CThdCqePxekKOF0Jp4/B6SNxujpOF8fpKjh9FE4fgdPJOF0Cp/cfoCzqk3hrnlY3e3H+Ecsie42YtSvOrbat
Wf40orw71t3j/bjcaAMlk9hN3gmN4+bVNtzeedrZysM81/+b7nyGncO5De2KjfdjLepvzl3l0ZumHBBbwgw33E/dX/fhfvfGE088
cZ8v32UU2vC4LdWkou2Ri9nfy3uIeCYB70XAexPwPjjeebJ1TnDOPKvi5raWaW23OiUIeFECXoyAlyTgRQh4CgFPxvH7+6favzHP
Mj3m1n6XnxhIwtef96mTVzbp3zU6tCFeUt1J+xy+fVpjcj59tfOR3w/vh9OZdOTecByfRDHx3GYN+xvhwu9bihPwUv/G84Q8hSA+
vn7ez4hsHxXvYRNpmJDVVz92Fd7/5ufBWiMVoqn1mbvtNlQ+XuNJkL4oAS9GwEsS8BIE9Ysvv2PHh755LzutS1681ohS31HDJ+D9
cPyKfEPtUskbNhXhak9M+Vsd8OWnJ78/+eRpEb3Yo8EldsSqt3h+e9ZKvZLwr7ZlIxMEvvvG8vC88rRJXZevVlAPr52n4BdSVI/n
V5StvJViEGJUSD97YEXp6yN4XjzNWHLa8jBa9OlHqXmHrQ3xvHGkteCLDdt0fzbJ9u+k8U/x/Fe3wlJmRoJpZTSpLuxp+iI8X7Cy
j/9VU4Gas/jgjZDeu8p4/vTtIuntS12M9icHqST/7fccz0t3zj/i8CXaNJV9KfX5lbwcPG+w9QtidYZqvTktfYJL+Os2PJ+sFq9M
NZxplH3mbvkCfnEenm9J61x5eA3XrP7VjCOf5ozl4Plry+47Nng0mUY8Wi9f9+HOFzyP/14KfvyL3LpyK2v6GPnUdOhfU7+WiRD0
P3z/tl7e+jS2eoXlcfWwFSYXDvyF798HqOHGgXu3Wqe7dXW7a4Rl4v3TlXdMcDtmRiuT9arL3Pz3Djy/aVZh1DMu1a42q2mzA/X6
ZzwfbXf6gpEGyaRKvF79XUBZ2JD6NZJ+K73fyzqp6ixjw6Pj+/F8VcHozTY52ibxw46lXXR5OhvPz2eGhidnf6AlpitcpbxXP4Pn
z/JVTozNrDY79OLQofgP9F14PtBEUDi3caV5boBTp0mG9hRPgvofhuPx38MRJWhf/PyqXL5NWmuSiVVKbbB+2eG/XogQ8GQCHj//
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
yhw3+chbjni+XTaPq3p9j81eJ0+99ZNPTSMq33ACXpag/8rg+9fGDzKevdcV8qDhe9Tevce3v6FUx7N2+mpqZGzegpb3pWwi/5Tw
+x8rrhmt6BazqN/icu6eZsIxT4L+jefx37vH/z+5fezr4ab+WzY77sQts4gPDxUhKB+FoH7wp4ePdjz2LpLh2lSniM5fZEe+hvfP
/MVr0ykJZdT4kxcd9hcqTSGan/D1P/2b08M9yn4WpSSJxi8hlnVE9cMkqP/RBPsb+Pqhvlw0TqeObR45d8oVlajdGmIE+1fKOL7P
kptn5r/L+IT5G5V2RcUh+3eh3znHLs6ebblZXPvpPmuzIes/d6SWpvFST4tdMzK+ZXzacXrI/mLqgvh3tVEqmTPlpz9V7HqD5y8s
9tnofL3Y9Lha3PXdl4JnDNl/Xe3ru3pirFmOrdpf+i8uR+F5iS3yBY8lA2l7+nx3Zfiu8PYkKJ8CAY+f/zrfbe8I028wziZfbd0i
UTykfBN8TvW9q9W02z0zN2P8qO5ePD8ufIzOqYYt9Owz/N64CPMteD7Fqqh4zJxM22qNDZb+uvlD1n/6oyKBQu9Cm1yxB5skvF1G
Drk+KOdw/9XneeYHIkVaS1Yl6eL58tOuz9101I2TEw6P29bhNiQ+WWtm08Wgs/TMy4UJU76Frhtyf4NcwJ2Cs28tji6qCXVob/Yn
Gh/49UuQu33dqgV1tFiu1NSHrdJcovsnRAnWV1WC9VMdf35z650k6cgZ2q6kZrLIh29mngTxZQl4OQJemYAfTcAPJ+BVCPgxBDxR
/eHXX1lPq+mj7e+axUY4G1mfuTjk/Fb7stEjP1aScSX/S870GXpD7m8yHZN/bbVDBv24yeKNEU4zCjwJ7m8hE/inScBrEfD4/BNx
vAxBfHkCXoGAH0nAjyfgJxLwkwj4yQT8OAKeScBPwa+Pc/OXZl29oZAjJ3x/J97/kLI3mSZpGy1KpjIDYt4FqBCNzxkEvC4Br0fA
zyTgJxDw2gS8BgE/iqD+8PPjhpM0veJwJ4vY8CfPSHH1zUTzsxIBL0LAkwl4CgGP978+PPHhuENxxjFVC/vG0OeleBLwTIL0RxDw
ijj+Rfa0Yu+Lw2lpazTWXS22n0BUf7IEPH59EFxTy0qfVmtUWXZp+hz3wmf4+9tiG3Zn+tplm+0a/ULUSJ36dcj+XUv2lasSiUZF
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
        "dinputMapperType", "preferredInputApi", "execArgs", "windroidTurbo", "windroidTurboCpu", "windroidTurboRam"};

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
                                         "windroidTurbo", "windroidTurboCpu", "windroidTurboRam"}) {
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

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = Math.round(8 * density);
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

    public static boolean isOn(Shortcut shortcut) {
        return shortcut != null && "1".equals(shortcut.getExtra(KEY));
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

    public static void envVars(Shortcut shortcut, EnvVars envVars) {
        if (!isOn(shortcut)) return;
        if (ramGB(shortcut) >= 3 && !envVars.has("WINE_LARGE_ADDRESS_AWARE")) envVars.put("WINE_LARGE_ADDRESS_AWARE", "1");
    }

    public static void onLaunch(final Activity activity, final Shortcut shortcut, Win32AppWorkarounds workarounds,
                                KeyValueSet dxwrapperConfig, KeyValueSet graphicsDriverConfig) {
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

        activity.runOnUiThread(() -> activity.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));

        try {
            PowerManager pm = (PowerManager)activity.getSystemService(Context.POWER_SERVICE);
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Windroid:Turbo");
            wakeLock.setReferenceCounted(false);
            wakeLock.acquire(6 * 60 * 60 * 1000L);
        }
        catch (Throwable e) {}

        if (Build.VERSION.SDK_INT >= 33) {
            try {
                android.app.GameManager gm = activity.getSystemService(android.app.GameManager.class);
                if (gm != null) gm.setGameState(new android.app.GameState(false, android.app.GameState.MODE_GAMEPLAY_UNINTERRUPTIBLE));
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
                        if (hintSession == null && ++tries[0] < 12) handler.postDelayed(this, 10000);
                        else if (hintSession != null) handler.postDelayed(this, 200);
                        return;
                    }
                    reportHint();
                    handler.postDelayed(this, 200);
                }
            }, 15000);
        }
    }

    public static void stop() {
        running = false;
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
            rb.setEnabled(gbValue * 1073741824L < total - 1610612736L || gbValue == 2);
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
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("                win32AppWorkarounds.applyStartupWorkarounds(!shortcut.wmClass.isEmpty() ? shortcut.wmClass : shortcut.path);\n",
         "                win32AppWorkarounds.applyStartupWorkarounds(!shortcut.wmClass.isEmpty() ? shortcut.wmClass : shortcut.path);\n"
         "                com.winlator.core.WindroidTurbo.onLaunch(this, shortcut, win32AppWorkarounds, dxwrapperConfig, graphicsDriverConfig);\n"),
        ("            if (shortcut != null) envVars.putAll(shortcut.getExtra(\"envVars\"));\n",
         "            if (shortcut != null) envVars.putAll(shortcut.getExtra(\"envVars\"));\n"
         "            com.winlator.core.WindroidTurbo.envVars(shortcut, envVars);\n"),
        ("            guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra(\"box64Preset\", container.getBox64Preset()) : container.getBox64Preset());\n",
         "            guestProgramLauncherComponent.setBox64Preset(com.winlator.core.WindroidTurbo.box64Preset(shortcut, shortcut != null ? shortcut.getExtra(\"box64Preset\", container.getBox64Preset()) : container.getBox64Preset()));\n"),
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
         '    <uses-permission android:name="android.permission.KILL_BACKGROUND_PROCESSES"/>\n'),
        ("    </application>\n",
         "        <meta-data android:name=\"android.game_mode_config\" android:resource=\"@xml/game_mode_config\" />\n"
         "    </application>\n"),
    ])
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
    log("Vortek: BC6H + BC7 textures decoded for Mali (PES 2021 and newer games)")


# ---------------------------------------------------------------------
# 26) "Starting up..." box: black, navy text and navy circle
# ---------------------------------------------------------------------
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
         f'            android:textStyle="bold"\n            android:textColor="{NAVY}" />'),
    ])
    log("Starting up box: black with navy text and circle")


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
    patch_preloader()
    log("done - Windroid Gaming is ready to build")
