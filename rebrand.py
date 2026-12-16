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
#    8) real Windows desktop icons (Computer, Recycle Bin), Send To > Desktop
#    9) 3 quick taps = right click
# =====================================================================

import io
import json
import os
import re
import struct
import subprocess
import sys
import tarfile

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
                '<paths>\n    <files-path name="files" path="." />\n</paths>\n')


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
                '        <item>Light</item>\n        <item>Dark</item>\n    </string-array>\n'
                '    <string-array name="windroid_file_manager_entries">\n'
                '        <item>1 - Winlator File Manager</item>\n'
                '        <item>2 - Windows Explorer (My Computer)</item>\n'
                '    </string-array>\n</resources>\n')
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
    java = os.path.join(MAIN, "java", "com", "winlator")
    edit(os.path.join(MAIN, "res", "layout", "container_detail_fragment.xml"), [(
        "                        </RadioGroup>\n",
        "                        </RadioGroup>\n\n"
        "                        <TextView\n"
        "                            android:layout_width=\"wrap_content\"\n"
        "                            android:layout_height=\"wrap_content\"\n"
        "                            android:layout_marginTop=\"8dp\"\n"
        "                            android:text=\"File Manager (Computer icon)\" />\n\n"
        "                        <Spinner\n"
        "                            style=\"@style/ComboBox\"\n"
        "                            android:layout_width=\"match_parent\"\n"
        "                            android:id=\"@+id/SWindroidFileManager\"\n"
        "                            android:entries=\"@array/windroid_file_manager_entries\" />\n",
    )])
    edit(os.path.join(java, "ContainerDetailFragment.java"), [
        ("        final ImagePickerView ipvDesktopBackgroundImage = view.findViewById(R.id.IPVDesktopBackgroundImage);\n",
         "        ((android.widget.Spinner)view.findViewById(R.id.SWindroidFileManager)).setSelection(isEditMode() && \"1\".equals(container.getExtra(\"windroidFileManager\", \"0\")) ? 1 : 0);\n"
         "        final ImagePickerView ipvDesktopBackgroundImage = view.findViewById(R.id.IPVDesktopBackgroundImage);\n"),
        ("                String desktopTheme = getDesktopTheme(view);\n",
         "                String desktopTheme = getDesktopTheme(view);\n"
         "                final String windroidFileManager = ((android.widget.Spinner)view.findViewById(R.id.SWindroidFileManager)).getSelectedItemPosition() == 1 ? \"1\" : \"0\";\n"),
        ("                    container.setDesktopTheme(desktopTheme);\n                    container.saveData();\n",
         "                    container.setDesktopTheme(desktopTheme);\n"
         "                    container.putExtra(\"windroidFileManager\", windroidFileManager);\n"
         "                    container.saveData();\n"),
        ("                            this.container = container;\n",
         "                            this.container = container;\n"
         "                            container.putExtra(\"windroidFileManager\", windroidFileManager);\n"
         "                            container.saveData();\n"),
    ])
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        '        if (cmdArgs.isEmpty()) cmdArgs = "/dir C:\\\\windows \\"wfm.exe\\"";\n',
        '        if (cmdArgs.isEmpty()) cmdArgs = container != null && "1".equals(container.getExtra("windroidFileManager", "0"))\n'
        '            ? "/dir C:\\\\windows \\"explorer.exe\\" ::{20D04FE0-3AEA-1069-A2D8-08002B30309D}"\n'
        '            : "/dir C:\\\\windows \\"wfm.exe\\"";\n',
    )])
    log("file manager dropdown: Winlator (1) / Windows Explorer (2)")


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
        "winemenubuilder.exe", "wineserver", "cmd.exe", "rundll.exe", "steam.exe", "steamwebhelper.exe", "winedbg.exe");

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
//  Windroid Gaming - real Windows desktop icons
//  Wine's own desktop (explorer /desktop=shell) shows every .lnk file
//  that is in the Windows "Desktop" folder, with its Windows icon, and a
//  double tap opens it. So the icons are plain Windows shortcuts:
//    Computer     -> the file manager chosen in the container settings
//    Recycle Bin  -> Wine's Recycle Bin
//  File manager right-click (3 quick taps) -> Send To -> Desktop
//  makes a shortcut of any game on the desktop.
// =====================================================================
public abstract class WindroidDesktop {
    private static final String SHELL32 = "%SystemRoot%\\system32\\shell32.dll";
    private static final int ICON_COMPUTER = -16;      // shell32 IDI_SHELL_MY_COMPUTER
    private static final int ICON_RECYCLE_BIN = -32;   // shell32 IDI_SHELL_EMPTY_RECYCLE_BIN
    private static final String CLSID_COMPUTER = "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}";
    private static final String CLSID_RECYCLE_BIN = "::{645FF040-5081-101B-9F08-00AA002F954E}";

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

            boolean explorer = "1".equals(container.getExtra("windroidFileManager", "0"));
            writeIfChanged(new File(desktopDir, "Computer.lnk"), explorer
                ? link("C:\\windows\\explorer.exe", "C:\\windows", CLSID_COMPUTER, ICON_COMPUTER)
                : link("C:\\windows\\wfm.exe", "C:\\windows", "", ICON_COMPUTER));
            writeIfChanged(new File(desktopDir, "Recycle Bin.lnk"),
                link("C:\\windows\\explorer.exe", "C:\\windows", CLSID_RECYCLE_BIN, ICON_RECYCLE_BIN));

            File windowsDir = new File(container.getRootDir(), ".wine/drive_c/windows");
            writeIfChanged(new File(windowsDir, "windroid_sendto.vbs"), SEND_TO_SCRIPT.getBytes(StandardCharsets.US_ASCII));

            File userRegFile = new File(container.getRootDir(), ".wine/user.reg");
            try (WineRegistryEditor registryEditor = new WineRegistryEditor(userRegFile)) {
                registryEditor.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Send To", "Desktop (create shortcut)",
                    "C:\\windows\\system32\\wscript.exe C:\\windows\\windroid_sendto.vbs \"%FILE%\"");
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


def patch_desktop():
    java = os.path.join(MAIN, "java", "com", "winlator")
    with open(os.path.join(java, "core", "WindroidDesktop.java"), "w", encoding="utf-8") as f:
        f.write(DESKTOP_JAVA)
    edit(os.path.join(java, "XServerDisplayActivity.java"), [(
        "        WineStartMenuCreator.create(this, container);\n",
        "        WineStartMenuCreator.create(this, container);\n"
        "        com.winlator.core.WindroidDesktop.setup(this, container);\n",
    )])
    log("desktop: Computer + Recycle Bin (Windows icons) + Send To > Desktop")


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
            grid.addView(tile(activity, shortcut.icon, null, (WindroidGameDB.find(activity, shortcut) != null ? "\u2B50 " : "") + shortcut.name, density, (v) -> {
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

        dialog[0] = new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Gaming - " + container.getName())
            .setView(scrollView)
            .setPositiveButton(android.R.string.ok, null)
            .show();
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
            if (!dosPath.matches("\\A\\p{ASCII}*\\z")) {
                new AlertDialog.Builder(activity, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                    .setTitle("Folder name in Arabic")
                    .setMessage(name + " was added, but its folder has non-English letters:\n\n" + dosPath +
                        "\n\nOld games can't read such folders and close at start. Rename the folder(s) with English letters (for example D:\\Games\\" + name + ") and add the game again.")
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
        '                            android:entries="@array/windroid_file_manager_entries" />\n',
        '                            android:entries="@array/windroid_file_manager_entries" />\n\n'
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
        ("                final String windroidFileManager = ",
         "                final String windroidDxvkOptions = ((android.widget.EditText)view.findViewById(R.id.ETWindroidDxvkOptions)).getText().toString().trim();\n"
         "                final String windroidFileManager = "),
        ("                    container.putExtra(\"windroidFileManager\", windroidFileManager);\n                    container.saveData();\n",
         "                    container.putExtra(\"windroidFileManager\", windroidFileManager);\n"
         "                    container.putExtra(\"windroidDxvkOptions\", windroidDxvkOptions);\n"
         "                    container.saveData();\n"),
        ("                            container.putExtra(\"windroidFileManager\", windroidFileManager);\n",
         "                            container.putExtra(\"windroidFileManager\", windroidFileManager);\n"
         "                            container.putExtra(\"windroidDxvkOptions\", windroidDxvkOptions);\n"),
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
    edit(os.path.join(MAIN, "java", "com", "winlator", "ContainerDetailFragment.java"), [(
        "        }, R.id.LLTabWineConfiguration, R.id.LLTabWinComponents,",
        "        }, R.id.LLTabGeneral, R.id.LLTabWineConfiguration, R.id.LLTabWinComponents,",
    )])
    log("computer settings: tabs on top (General first), black bar, navy selected tab")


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
        "dinputMapperType", "preferredInputApi", "execArgs"};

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
            for (String k : new String[]{"forceFullscreen", "envVars", "controlsProfile", "dinputMapperType", "preferredInputApi", "execArgs"}) {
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
    log("done - Windroid Gaming is ready to build")
