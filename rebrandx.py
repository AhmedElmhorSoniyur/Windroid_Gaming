#!/usr/bin/env python3
# =============================================================================
#  Windroid X - rebrandx.py
#  Windroid's identity on top of Winlator Ludashi (GPL-3.0, StevenMXZ):
#  Ludashi's engine (Proton arm64ec + FEXCore, Box64/WOWBox64, components
#  store) with Windroid's name, logo and (next phases) menus and per-game
#  settings.
#
#  Usage (GitHub Actions does this):  python3 rebrandx.py <ludashi-source-dir>
#
#  Phase 1 (this file): identity
#    - name "Windroid X", Windroid logo
#    - signed with windroid.keystore (updates install over each other)
#    - the app id stays Ludashi's (com.winlator.cmod): its system files and the
#      components it downloads have that folder name written inside them
#      (imagefs alone: 500 places), so a new id would break them. Windroid X
#      takes Ludashi's place on the phone; Windroid (com.windroid) stays next to it.
# =============================================================================
import os
import sys

APP_NAME = "Windroid Gaming"   # the name on the phone (Windroid X stays inside: side menu, logs)

HERE = os.path.dirname(os.path.abspath(__file__))


def log(msg):
    print(f"[windroid-x] {msg}", flush=True)


def fail(msg):
    sys.exit(f"[windroid-x] ERROR: {msg}")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def edit(path, pairs):
    text = read(path)
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            fail(f"{os.path.basename(path)}: expected 1 match, found {n}: {old[:70]!r}")
        text = text.replace(old, new)
    write(path, text)


# ----------------------------------------------------------------------------- app id + signing
def patch_gradle(root):
    gradle = os.path.join(root, "app", "build.gradle")
    keystore = os.path.join(HERE, "windroid.keystore")
    if not os.path.isfile(keystore):
        fail("windroid.keystore not found next to rebrandx.py")
    edit(gradle, [
        # the release APK is signed with Windroid's key (Ludashi's key is theirs)
        ('    signingConfigs {\n        upstream {\n',
         '    signingConfigs {\n'
         '        windroid {\n'
         f'            storeFile file("{keystore}")\n'
         "            storePassword 'windroid'\n"
         "            keyAlias 'windroid'\n"
         "            keyPassword 'windroid'\n"
         '        }\n'
         '        upstream {\n'),
        ('            signingConfig signingConfigs.upstream\n', '            signingConfig signingConfigs.windroid\n'),
    ])
    log("signed with windroid.keystore")


# ----------------------------------------------------------------------------- name
def patch_name(root):
    res = os.path.join(root, "app", "src", "main", "res")
    for folder in os.listdir(res):
        path = os.path.join(res, folder, "strings.xml")
        if not os.path.isfile(path):
            continue
        text = read(path)
        new = text.replace('<string name="app_name">Winlator</string>', f'<string name="app_name">{APP_NAME}</string>')
        new = new.replace('<string name="app_name">"Winlator"</string>', f'<string name="app_name">"{APP_NAME}"</string>')
        if new != text:
            write(path, new)
    edit(os.path.join(root, "app", "src", "main", "AndroidManifest.xml"), [
        ('android:label="Winlator Ludashi"', f'android:label="{APP_NAME}"'),
    ])
    # the notification at the top of the phone while a computer runs: Windroid logo + name
    edit(os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod", "XServerDisplayActivity.java"), [
        ('                .setSmallIcon(R.drawable.ic_stat_ab_gear_0011)\n'
         '                .setContentTitle("Winlator")\n'
         '                .setContentText("Winlator is running, do not kill or swipe this notification")\n',
         '                .setSmallIcon(R.drawable.winlator_mark)\n'
         f'                .setContentTitle("{APP_NAME}")\n'
         f'                .setContentText("{APP_NAME} is running - do not swipe this away")\n'),
    ])
    log(f'name "{APP_NAME}"')


# ----------------------------------------------------------------------------- logo
def patch_icon(root):
    from PIL import Image
    icon = os.path.join(HERE, "icon.png")
    if not os.path.isfile(icon):
        fail("icon.png not found next to rebrandx.py")
    res = os.path.join(root, "app", "src", "main", "res")
    # the adaptive icon (Ludashi's drawing) is replaced by the plain Windroid logo
    anydpi = os.path.join(res, "mipmap-anydpi-v26")
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        p = os.path.join(anydpi, name)
        if os.path.isfile(p):
            os.remove(p)
    src = Image.open(icon).convert("RGBA")
    sizes = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for density, size in sizes.items():
        folder = os.path.join(res, f"mipmap-{density}")
        os.makedirs(folder, exist_ok=True)
        for base in ("ic_launcher", "ic_launcher_round"):
            for ext in (".webp", ".png"):
                old = os.path.join(folder, base + ext)
                if os.path.isfile(old):
                    os.remove(old)
            src.resize((size, size), Image.LANCZOS).save(os.path.join(folder, base + ".png"))
    # Ludashi's own logo everywhere else: the phone's status bar while a computer runs
    # (notification icon), the welcome screen, the old menu header -> the Windroid logo
    write(os.path.join(res, "drawable", "winlator_mark.xml"), STATUS_ICON)
    for name, size in (("drawable-nodpi/winlator_mark_exact.png", 384), ("drawable-nodpi/winlator_launcher_full.png", 384),
                       ("drawable-hdpi/logo.png", 192)):
        path = os.path.join(res, name)
        if os.path.isfile(path):
            src.resize((size, size), Image.LANCZOS).save(path)
    log("Windroid logo")


# the status bar icon (one colour, Android paints it): the Windroid logo - frame, 4 tiles, the phone
STATUS_ICON = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24">
    <path android:fillColor="#FFFFFFFF" android:fillType="evenOdd"
        android:pathData="M5,1.5H19A3.5,3.5 0,0 1,22.5,5V19A3.5,3.5 0,0 1,19,22.5H5A3.5,3.5 0,0 1,1.5,19V5A3.5,3.5 0,0 1,5,1.5Z
        M5.5,3.3H18.5A2.2,2.2 0,0 1,20.7,5.5V18.5A2.2,2.2 0,0 1,18.5,20.7H5.5A2.2,2.2 0,0 1,3.3,18.5V5.5A2.2,2.2 0,0 1,5.5,3.3Z" />
    <path android:fillColor="#FFFFFFFF" android:fillType="evenOdd"
        android:pathData="M5,5H11.4V11.4H5Z M12.6,5H19V11.4H12.6Z M5,12.6H11.4V19H5Z M12.6,12.6H19V19H12.6Z
        M6.2,8.8H17.8V15.2H6.2Z" />
    <path android:fillColor="#FFFFFFFF"
        android:pathData="M7.4,10H16.6V14H7.4Z" />
</vector>
"""


# ----------------------------------------------------------------------------- Windroid's controls
# Windroid's own gamepad profiles, in the same format Ludashi uses (.icp):
#   90 "PC"            PSP/PPSSPP-style gamepad (L1 L2 R1 R2, D-pad, stick, shapes, SELECT/START)
#   91 "GTA Vice City" FPS layout, R = next weapon, E = previous weapon
WINDROID_PROFILES = (
"""eNq9l9tu2jAYx18F5XqqfI69uzQEihoOC6GHTVXEaEaRKFRAt1ZVn2DX2252s2fYG+1JZiekCeUUF4Il4Itz+v/sz39/PBkCGO9L
T8bgWv4I8K5kjLq3oYyNlm3Io979ZDqetO/CUF0AZU84DG/D0WwqDz89GbPHu+jq447vNxvqjulNN+7yHNtXHZ8Ho+vBqB/dYFSt
utOyykF8feAidUWj2XCWfq/Us3rdoXoWOOLy6CGKlIbHl2g27veHYfvbYNa7kZ1fusNpqLrDh5nSED9/0BuPako/eH5X2l0zzKlZ
rNCMWA7RcP+iPf2BFjoD7RUw0J7+QAutgfY2DXQ5kFIWNNs1z3adtarL6qvTUucXurxa9cRf6i03zxtLna5T8dcnPnuBo9vZNpC1
/Zp9qkOmZAX+Sad+/Iovc2KJMnPuNWvm1ApisYqY452QV2TgFuZ5Dl5qLxtO+Ytqxrer/vfzbxHCL/SFg1S4KfII/1OE8GN9o9IV
/ut7EcKtnVIlj+7fPzRNttlpSP/JYbVtx51fpQVAkY7+9CWFIPiWp0/AtACSV2T0X0kCQ8BMEQUzRVTVt0png15YsgezxxX11BGI
2vq6KvcudOpcBueqVwXlJGgngbUwAjC1WDBXQASAkMF0Qk0cNSIQMgWgh/LferPTduIdIr1p65SmQBwKyjGmDHNAGGJ745EHt+P7
aVgff5Wfa/XW2eQ+3AmzbXtN133ZH3UwzRiTm4wwwkm65cTziTAnkNM8dujtZd6ibGtZtrMvEM6iZhIGsaB5yrk95t98YuJqR4NG
4IiGQUg4x2SX1eTsEScqzt62niAXUTMZpBxmiGhMlEXd6/xscH6Va07Dd7y8dk/THYvEywMSajITpX/MBIwbI0BgAPmhcdq2PgyZ
L3Y5/IRRgMyD0WwygZOa9G5Xn8ak6dqPm6BUIiBzRW4p6y1Cve177lvEo2LEe1a5ZrlB3Wl08hJUki2/mgR2EvhJcLbOvuJyADGE
GCA4zSc8ty+MpCETsFs+eVaj6gT552XlTGxxLRD5MMYQy5UBYVpng/nsQEAgMnm04ejWAZPuqB8JrnjNegACvxkI49CIKsP44o5S
FGEFKsQKRMauyVlLMvBjElwkQT0JPqwBBiJ2OyydW3IxUUx26vmFbx3rmwWG8Z6KOJF6MzXqdusoDMRy32TajMeTYkKKKDXJ3lzw
6vn5Pz9b+J0="""
)


# Road Rash and Tarzan: gamepads made for these games (id 92, 93), built on the layout Ahmed plays with
#   left : one circle that moves in 4 directions = arrow keys
#   right: SPACE (bottom left: punch in Road Rash)   ENTER (bottom right: kick in Road Rash)
#          ESC   (above SPACE)                       HOLD / JUMP (above ENTER)
#   Road Rash: HOLD keeps "up" (gas) pressed until it is pressed again
#   Tarzan   : JUMP is "up" as a normal button (pressed only while the finger is on it)
def _btn(key, x, y, text, toggle=False):
    return {"type": "BUTTON", "shape": "ROUND_RECT", "bindings": [key, "NONE", "NONE", "NONE"],
            "scale": 1.0, "x": x, "y": y, "toggleSwitch": toggle, "text": text, "iconId": 0}


def _arrows_profile(pid, name, up_text, up_toggle, pad_up=True):
    return {
        "id": pid, "name": name, "cursorSpeed": 1,
        "elements": [
            # a D-pad (4 arrows, like a PlayStation pad): the circle spun too fast
            # Road Rash: the pad's "up" does nothing - letting it go released the HOLD gas
            {"type": "D_PAD", "shape": "CIRCLE",
             "bindings": ["KEY_UP" if pad_up else "NONE", "KEY_RIGHT", "KEY_DOWN", "KEY_LEFT"],
             "scale": 1.2, "x": 0.13, "y": 0.68, "toggleSwitch": False, "text": "", "iconId": 0},
            _btn("KEY_ESC",   0.82, 0.72, "ESC"),
            _btn("KEY_UP",    0.93, 0.72, up_text, toggle=up_toggle),
            _btn("KEY_SPACE", 0.82, 0.89, "SPACE"),
            _btn("KEY_ENTER", 0.93, 0.89, "ENTER"),
        ],
    }


# far-away ids: gamepads you make yourself get the next free id (92, 93...), and the same id
# twice made the game show the wrong gamepad or none
ROAD_RASH_PROFILE = _arrows_profile(9092, "Road Rash", "HOLD", True, pad_up=False)
TARZAN_PROFILE = _arrows_profile(9093, "Tarzan", "JUMP", False)

# Feeding Frenzy: the fish follows the mouse, so the circle (right side) moves the mouse in every
# direction; CLICK (left) for the menus, ESC on top for pause/exit
FEEDING_FRENZY_PROFILE = {
    "id": 9094, "name": "Feeding Frenzy", "cursorSpeed": 1,
    "elements": [
        {"type": "STICK", "shape": "CIRCLE",
         "bindings": ["MOUSE_MOVE_UP", "MOUSE_MOVE_RIGHT", "MOUSE_MOVE_DOWN", "MOUSE_MOVE_LEFT"],
         "scale": 1.3, "x": 0.86, "y": 0.66, "toggleSwitch": False, "text": "", "iconId": 0},
        _btn("MOUSE_LEFT_BUTTON", 0.10, 0.82, "CLICK"),
        _btn("KEY_ESC", 0.10, 0.12, "ESC"),
    ],
}


# Windroid 1 has a RADIAL_MENU (one circle that opens 5 keys); Ludashi has not, and the app
# closed by itself when a gamepad with one was shown. Each radial menu becomes 5 small buttons
# in a column at the same place (GTA Vice City: F G C T V on the right, I Z X M Q on the left).
def _without_radial_menus(elements):
    out = []
    for e in elements:
        if e.get("type") != "RADIAL_MENU":
            out.append(e)
            continue
        keys = [k for k in e.get("bindings", []) if k != "NONE"]
        for n, key in enumerate(keys):
            out.append({"type": "BUTTON", "shape": "ROUND_RECT", "bindings": [key, "NONE", "NONE", "NONE"],
                        "scale": 0.7, "x": round(e["x"] - 0.03 if e["x"] < 0.5 else e["x"] + 0.03, 3),
                        "y": round(0.17 + n * 0.075, 3), "toggleSwitch": False,
                        "text": key.replace("KEY_", ""), "iconId": 0})
    return out


def patch_controls(root):
    import base64, json, zlib
    main = os.path.join(root, "app", "src", "main")
    profiles = json.loads(zlib.decompress(base64.b64decode(WINDROID_PROFILES.replace("\n", ""))))
    for profile in profiles.values():
        profile["elements"] = _without_radial_menus(profile["elements"])
    profiles["9092"] = ROAD_RASH_PROFILE
    profiles["9093"] = TARZAN_PROFILE
    profiles["9094"] = FEEDING_FRENZY_PROFILE
    folder = os.path.join(main, "assets", "inputcontrols", "profiles")
    for pid, profile in profiles.items():
        with open(os.path.join(folder, f"controls-{pid}.icp"), "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False)
    # Ludashi (like Winlator) only refreshes profiles the phone already has: also add new ones
    edit(os.path.join(main, "java", "com", "winlator", "cmod", "inputcontrols", "InputControlsManager.java"), [
        ("                if (targetFile != null) {\n"
         "                    FileUtils.copy(context, assetPath, targetFile);\n"
         "                }\n",
         "                if (targetFile != null) {\n"
         "                    FileUtils.copy(context, assetPath, targetFile);\n"
         "                }\n"
         "                else if (originProfile.id >= 90) {   // Windroid's profiles: added on update too\n"
         "                    FileUtils.copy(context, assetPath, new File(profilesDir, assetFile));\n"
         "                }\n"
         "                if (originProfile.id >= 9000) {   // Windroid: older copies with the same name go (one Road Rash only)\n"
         "                    for (File file : files) {\n"
         "                        if (!file.isFile() || file.getName().equals(assetFile)) continue;\n"
         "                        ControlsProfile other = loadProfile(context, file);\n"
         "                        if (other != null && other.id != originProfile.id && other.getName().trim().equalsIgnoreCase(originProfile.getName().trim())) file.delete();\n"
         "                    }\n"
         "                }\n"),
    ])
    # a new version number, so the profiles above are installed on phones that already have Windroid X
    edit(os.path.join(root, "app", "build.gradle"), [
        ("        versionCode 67\n", "        versionCode 6726\n"),
    ])
    log("controls: Windroid's 'PC', 'GTA Vice City', 'Road Rash', 'Tarzan' and 'Feeding Frenzy' gamepads added")


# ----------------------------------------------------------------------------- in-game menu: the gamepad
# The 3rd icon of the in-game menu (the mouse that looks like a lock) becomes a gamepad.
# It opens first, and shows every gamepad as a big button: one tap shows it on screen
# and saves it with the game, so the game opens with it next time.
GAMEPAD_ICON = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp"
    android:viewportWidth="24" android:viewportHeight="24">
  <path android:fillColor="#FFFFFFFF" android:pathData="M21.58,16.09l-1.09,-7.66C20.21,6.46 18.52,5 16.53,5H7.47C5.48,5 3.79,6.46 3.51,8.43l-1.09,7.66C2.2,17.63 3.39,19 4.94,19c0.68,0 1.32,-0.27 1.8,-0.75L9,16h6l2.25,2.25c0.48,0.48 1.13,0.75 1.8,0.75C20.61,19 21.8,17.63 21.58,16.09zM11,11H9v2H8v-2H6v-1h2V8h1v2h2V11zM15,10c-0.55,0 -1,-0.45 -1,-1c0,-0.55 0.45,-1 1,-1s1,0.45 1,1C16,9.55 15.55,10 15,10zM17,13c-0.55,0 -1,-0.45 -1,-1c0,-0.55 0.45,-1 1,-1s1,0.45 1,1C18,12.55 17.55,13 17,13z"/>
</vector>
"""

ACTIVITY_METHODS = """
    // ---- Windroid: gamepad list of the in-game menu
    public java.util.List<ControlsProfile> windroidControlsList() {
        return inputControlsManager != null ? inputControlsManager.getProfiles(true) : new ArrayList<>();
    }

    public int windroidCurrentControls() {
        ControlsProfile p = inputControlsView != null && inputControlsView.getVisibility() == View.VISIBLE ? inputControlsView.getProfile() : null;
        return p != null ? p.id : 0;
    }

    public void windroidPickControls(int profileId) {
        if (inputControlsManager == null || inputControlsView == null) return;
        ArrayList<ControlsProfile> profiles = inputControlsManager.getProfiles(true);
        int position = 0;
        for (int i = 0; i < profiles.size(); i++) if (profiles.get(i).id == profileId) position = i + 1;
        if (position > 0) {
            inputControlsView.setShowTouchscreenControls(true);
            Switch sw = findViewById(R.id.SWShowTouchscreenControls);
            if (sw != null) sw.setChecked(true);
        }
        Spinner spinner = findViewById(R.id.SPInputControlsProfile);
        if (spinner != null && spinner.getAdapter() != null && position < spinner.getAdapter().getCount()
                && spinner.getSelectedItemPosition() != position) {
            spinner.setSelection(position);                 // its listener shows the gamepad
            if (position > 0) showInputControls(profiles.get(position - 1));
        } else if (position > 0) {
            showInputControls(profiles.get(position - 1));
        } else {
            hideInputControls();
        }
        preferences.edit().putInt("selected_profile_index", position - 1).apply();
        if (shortcut != null) {                             // saved with the game
            shortcut.putExtra("controlsProfile", position > 0 ? String.valueOf(profileId) : null);
            shortcut.saveData();
        }
    }

    private void showInputControls(ControlsProfile profile) {"""

PICKER = """
@Composable
private fun WindroidControlsPicker(state: ModernSidebarController, revision: Int) {
    @Suppress("UNUSED_VARIABLE") val snapshot = revision
    val act = state.activity
    val current = act.windroidCurrentControls()
    val items = listOf(0 to uiStr(R.string.sidebar_disabled_profile)) + act.windroidControlsList().map { it.id to it.name }
    items.forEach { (id, name) ->
        val on = id == current
        Surface({ act.windroidPickControls(id); state.refresh() }, Modifier.fillMaxWidth(), shape = WinZShapes.Medium,
            color = if (on) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant,
            contentColor = if (on) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface) {
            Row(Modifier.padding(horizontal = 14.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(painterResource(R.drawable.ic_windroid_gamepad), null, Modifier.size(22.dp))
                Spacer(Modifier.width(12.dp))
                Text(name, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge,
                    fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal)
                if (on) Icon(Icons.Outlined.Check, null)
            }
        }
    }
    HorizontalDivider(Modifier.padding(vertical = 4.dp), color = dividerColor())
}

@Composable
private fun RailButton("""


def patch_sidebar(root):
    main = os.path.join(root, "app", "src", "main")
    write(os.path.join(main, "res", "drawable", "ic_windroid_gamepad.xml"), GAMEPAD_ICON)
    java = os.path.join(main, "java", "com", "winlator", "cmod")
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("\n    private void showInputControls(ControlsProfile profile) {", ACTIVITY_METHODS),
    ])
    edit(os.path.join(java, "ui", "ModernSidebarHost.kt"), [
        # the gamepad icon instead of the mouse, and it is the page that opens first
        ("    Section(R.id.LLSubInput, R.drawable.icon_mouse, R.string.ui_input),",
         "    Section(R.id.LLSubInput, R.drawable.ic_windroid_gamepad, R.string.sidebar_controls),"),
        ("    internal var selected by mutableIntStateOf(R.id.LLSubFPS)",
         "    internal var selected by mutableIntStateOf(R.id.LLSubInput)"),
        # the list of gamepads at the top of that page
        ("                        if (panel == R.id.LLSubScreen) FullscreenModeSelector(state)\n",
         "                        if (panel == R.id.LLSubScreen) FullscreenModeSelector(state)\n"
         "                        if (panel == R.id.LLSubInput) WindroidControlsPicker(state, revision)\n"),
        # the old drop-down is not needed any more
        ("        if (view.visibility != View.VISIBLE) continue\n",
         "        if (view.visibility != View.VISIBLE) continue\n"
         "        if (view.id == R.id.SPInputControlsProfile) continue\n"),
        ("\n@Composable\nprivate fun RailButton(", PICKER),
    ])
    log("in-game menu: gamepad icon with the list of gamepads (saved per game)")


# ----------------------------------------------------------------------------- our menus
# Windroid's words and icons in the app's menus (the bottom bar when the phone is upright,
# the top bar when it is sideways, and the hidden side menu):
#   Library / Shortcuts -> "Games" (gamepad)     Containers -> "Computers" (computer screen)
#   Input Controls      -> d-pad                 Settings   -> stays Ludashi's gear page
COMPUTER_PATH = ("M21,2H3C1.9,2 1,2.9 1,4v12c0,1.1 0.9,2 2,2h7v2H8v2h8v-2h-2v-2h7c1.1,0 2,-0.9 2,-2V4C23,2.9 22.1,2 21,2z"
                 "M21,16H3V4h18V16z")
DPAD_PATH = "M15,7.5V2H9v5.5l3,3 3,-3zM7.5,9H2v6h5.5l3,-3 -3,-3zM9,16.5V22h6v-5.5l-3,-3 -3,3zM16.5,9l-3,3 3,3H22V9h-5.5z"


def _vector(path_data):
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp"\n'
            '    android:viewportWidth="24" android:viewportHeight="24">\n'
            f'  <path android:fillColor="#FFFFFFFF" android:pathData="{path_data}"/>\n'
            '</vector>\n')


def patch_menus(root):
    main = os.path.join(root, "app", "src", "main")
    res = os.path.join(main, "res")
    write(os.path.join(res, "drawable", "windroid_nav_computers.xml"), _vector(COMPUTER_PATH))
    write(os.path.join(res, "drawable", "windroid_nav_controls.xml"), _vector(DPAD_PATH))
    # words (English; Ludashi's other languages keep their own)
    for folder in ("values", "values-en"):
        edit(os.path.join(res, folder, "strings.xml"), [
            ('<string name="shortcuts">Shortcuts</string>', '<string name="shortcuts">Games</string>'),
            ('<string name="containers">Containers</string>', '<string name="containers">Computers</string>'),
            ('<string name="container">Container</string>', '<string name="container">Computer</string>'),
            ('<string name="library">Library</string>', '<string name="library">Games</string>'),
        ])
    # bottom bar (phone upright)
    edit(os.path.join(res, "menu", "enhanced_bottom_navigation.xml"), [
        ('android:icon="@drawable/ui_nav_home"', 'android:icon="@drawable/ic_windroid_gamepad"'),
        ('android:icon="@drawable/ui_nav_grid"', 'android:icon="@drawable/windroid_nav_computers"'),
        ('android:icon="@drawable/ui_nav_controls"', 'android:icon="@drawable/windroid_nav_controls"'),
    ])
    # side menu
    edit(os.path.join(res, "menu", "main_menu.xml"), [
        ('android:icon="@drawable/icon_shortcut" android:id="@+id/main_menu_shortcuts"',
         'android:icon="@drawable/ic_windroid_gamepad" android:id="@+id/main_menu_shortcuts"'),
        ('android:icon="@drawable/icon_menu_container"', 'android:icon="@drawable/windroid_nav_computers"'),
        ('android:icon="@drawable/icon_gamepad"', 'android:icon="@drawable/windroid_nav_controls"'),
    ])
    # top bar (phone sideways)
    edit(os.path.join(main, "java", "com", "winlator", "cmod", "ui", "LandscapeMainNavigation.kt"), [
        ("import androidx.compose.material.icons.outlined.Dns\n",
         "import androidx.compose.material.icons.outlined.Computer\n"
         "import androidx.compose.material.icons.outlined.Gamepad\n"),
        ("Destination(Icons.Outlined.Home, uiStr(R.string.library)",
         "Destination(Icons.Outlined.SportsEsports, uiStr(R.string.library)"),
        ("Destination(Icons.Outlined.Dns, uiStr(R.string.containers)",
         "Destination(Icons.Outlined.Computer, uiStr(R.string.containers)"),
        ("Destination(Icons.Outlined.SportsEsports, uiStr(R.string.input_controls)",
         "Destination(Icons.Outlined.Gamepad, uiStr(R.string.input_controls)"),
    ])
    log("menus: Games / Computers / Input Controls with Windroid's icons (Settings stays Ludashi's)")


# ----------------------------------------------------------------------------- Windroid's side menu
# The app looks like Windroid: a ☰ button opens the side menu (logo, Games, Computers,
# Input Controls, Settings, About, Debug Logs) and the bar at the bottom is gone.
# Settings opens Ludashi's own gear page, unchanged.
# The + of Games adds a game the Windroid way: choose the computer, walk to the game's
# folder, tap its .exe -> it is in Games with its own icon.
MENU_PATH = ("M4,10.5c-0.83,0 -1.5,0.67 -1.5,1.5s0.67,1.5 1.5,1.5 1.5,-0.67 1.5,-1.5 -0.67,-1.5 -1.5,-1.5z"
             "M4,4.5c-0.83,0 -1.5,0.67 -1.5,1.5S3.17,7.5 4,7.5 5.5,6.83 5.5,6 4.83,4.5 4,4.5z"
             "M4,16.5c-0.83,0 -1.5,0.68 -1.5,1.5s0.68,1.5 1.5,1.5 1.5,-0.68 1.5,-1.5 -0.67,-1.5 -1.5,-1.5z"
             "M7,19h14v-2H7v2zM7,13h14v-2H7v2zM7,5v2h14V5H7z")
BUG_PATH = ("M20,8h-2.81c-0.45,-0.78 -1.07,-1.45 -1.82,-1.96L17,4.41 15.59,3l-2.17,2.17C12.96,5.06 12.49,5 12,5"
            "c-0.49,0 -0.96,0.06 -1.41,0.17L8.41,3 7,4.41l1.62,1.63C7.88,6.55 7.26,7.22 6.81,8H4v2h2.09"
            "c-0.05,0.33 -0.09,0.66 -0.09,1v1H4v2h2v1c0,0.34 0.04,0.67 0.09,1H4v2h2.81c1.04,1.79 2.97,3 5.19,3"
            "s4.15,-1.21 5.19,-3H20v-2h-2.09c0.05,-0.33 0.09,-0.66 0.09,-1v-1h2v-2h-2v-1c0,-0.34 -0.04,-0.67 -0.09,-1"
            "H20V8zM14,16h-4v-2h4v2zM14,12h-4v-2h4v2z")
INFO_PATH = ("M11,7h2v2h-2zM11,11h2v6h-2zM12,2C6.48,2 2,6.48 2,12s4.48,10 10,10 10,-4.48 10,-10S17.52,2 12,2z"
             "M12,20c-4.41,0 -8,-3.59 -8,-8s3.59,-8 8,-8 8,3.59 8,8 -3.59,8 -8,8z")
COG_PATH = ("M19.14,12.94c0.04,-0.3 0.06,-0.61 0.06,-0.94c0,-0.32 -0.02,-0.64 -0.07,-0.94l2.03,-1.58c0.18,-0.14 0.23,-0.41 0.12,-0.61"
            "l-1.92,-3.32c-0.12,-0.22 -0.37,-0.29 -0.59,-0.22l-2.39,0.96c-0.5,-0.38 -1.03,-0.7 -1.62,-0.94L14.4,2.81"
            "c-0.04,-0.24 -0.24,-0.41 -0.48,-0.41h-3.84c-0.24,0 -0.43,0.17 -0.47,0.41L9.25,5.35C8.66,5.59 8.12,5.92 7.63,6.29"
            "L5.24,5.33c-0.22,-0.08 -0.47,0 -0.59,0.22L2.74,8.87C2.62,9.08 2.66,9.34 2.86,9.48l2.03,1.58"
            "C4.84,11.36 4.8,11.69 4.8,12s0.02,0.64 0.07,0.94l-2.03,1.58c-0.18,0.14 -0.23,0.41 -0.12,0.61l1.92,3.32"
            "c0.12,0.22 0.37,0.29 0.59,0.22l2.39,-0.96c0.5,0.38 1.03,0.7 1.62,0.94l0.36,2.54c0.05,0.24 0.24,0.41 0.48,0.41h3.84"
            "c0.24,0 0.44,-0.17 0.47,-0.41l0.36,-2.54c0.59,-0.24 1.13,-0.56 1.62,-0.94l2.39,0.96c0.22,0.08 0.47,0 0.59,-0.22"
            "l1.92,-3.32c0.12,-0.22 0.07,-0.47 -0.12,-0.61L19.14,12.94zM12,15.6c-1.98,0 -3.6,-1.62 -3.6,-3.6s1.62,-3.6 3.6,-3.6"
            " 3.6,1.62 3.6,3.6S13.98,15.6 12,15.6z")

# the side menu header: the "Made in Egypt" Windroid logo + Windroid / GAMING (Windroid 1 look)
NAV_HEADER = """<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent" android:layout_height="wrap_content"
    android:background="#3E444B" android:orientation="horizontal" android:gravity="center_vertical"
    android:paddingStart="18dp" android:paddingEnd="18dp" android:paddingTop="40dp" android:paddingBottom="22dp">
    <ImageView android:layout_width="72dp" android:layout_height="72dp"
        android:src="@drawable/windroid_logo_egypt" android:scaleType="fitCenter" />
    <LinearLayout android:layout_width="wrap_content" android:layout_height="wrap_content"
        android:layout_marginStart="14dp" android:orientation="vertical">
        <TextView android:layout_width="wrap_content" android:layout_height="wrap_content"
            android:text="Windroid" android:textColor="#FFFFFF" android:textSize="28sp" android:textStyle="bold" />
        <TextView android:layout_width="wrap_content" android:layout_height="wrap_content"
            android:text="GAMING" android:textColor="#4CAF50" android:textSize="20sp" android:textStyle="bold"
            android:letterSpacing="0.08" />
        <TextView android:layout_width="wrap_content" android:layout_height="wrap_content"
            android:layout_marginTop="2dp"
            android:text="X  \u00B7  build @BUILD@" android:textColor="#B0B8C0" android:textSize="13sp" />
    </LinearLayout>
</LinearLayout>
"""

EGYPT_LOGO_B64 = (
    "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"
)

WINDROID_MENUS_JAVA = r"""package com.winlator.cmod;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Environment;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import com.winlator.cmod.container.Container;
import com.winlator.cmod.container.ContainerManager;
import com.winlator.cmod.ui.filemanager.FileManagerController;

import java.io.File;
import java.io.RandomAccessFile;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Locale;

//  Windroid X - the side menu's own items
//  addGame   : + in Games -> computer -> folders -> the game's .exe
//  debugLogs : Debug Logs -> the newest log files of Wine / Box64 / Winlator
public final class WindroidMenus {
    private static final int THEME = android.R.style.Theme_DeviceDefault_Dialog_Alert;

    private WindroidMenus() {}

    // ------------------------------------------------------------- add a game
    public static void addGame(AppCompatActivity activity) {
        ArrayList<Container> containers = new ContainerManager(activity).getContainers();
        if (containers.isEmpty()) {
            Toast.makeText(activity, "Make a computer first (Computers -> +)", Toast.LENGTH_LONG).show();
            return;
        }
        if (containers.size() == 1) {
            pickExe(activity, containers.get(0), null);
            return;
        }
        String[] names = new String[containers.size()];
        for (int i = 0; i < names.length; i++) names[i] = "\uD83D\uDDA5  " + containers.get(i).getName();
        new AlertDialog.Builder(activity, THEME)
            .setTitle("Add the game to which computer?")
            .setItems(names, (d, which) -> pickExe(activity, containers.get(which), null))
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }

    private static ArrayList<File> storageRoots() {
        ArrayList<File> roots = new ArrayList<>();
        roots.add(Environment.getExternalStorageDirectory());
        File[] volumes = new File("/storage").listFiles();
        if (volumes != null) {
            for (File v : volumes) {
                String n = v.getName();
                if (!n.equals("emulated") && !n.equals("self") && v.isDirectory() && v.canRead()) roots.add(v);
            }
        }
        return roots;
    }

    private static void pickExe(AppCompatActivity activity, Container container, File dir) {
        ArrayList<String> labels = new ArrayList<>();
        ArrayList<File> targets = new ArrayList<>();
        ArrayList<File> roots = storageRoots();
        if (dir == null) {
            for (File root : roots) {
                labels.add((root.equals(Environment.getExternalStorageDirectory()) ? "\uD83D\uDCF1  Phone storage" : "\uD83D\uDCBE  SD card " + root.getName()));
                targets.add(root);
            }
        }
        else {
            labels.add("\u2B06  ..");
            targets.add(roots.contains(dir) ? null : dir.getParentFile());
            File[] files = dir.listFiles();
            if (files != null) {
                Arrays.sort(files, (a, b) -> a.getName().compareToIgnoreCase(b.getName()));
                for (File file : files) {
                    if (file.isDirectory() && !file.getName().startsWith(".")) {
                        labels.add("\uD83D\uDCC1  " + file.getName());
                        targets.add(file);
                    }
                }
                for (File file : files) {
                    if (file.isFile() && file.getName().toLowerCase(Locale.ENGLISH).endsWith(".exe")) {
                        labels.add("\uD83C\uDFAE  " + file.getName());
                        targets.add(file);
                    }
                }
            }
        }
        new AlertDialog.Builder(activity, THEME)
            .setTitle(dir == null ? "Where is the game?" : dir.getPath())
            .setItems(labels.toArray(new String[0]), (d, which) -> {
                File target = targets.get(which);
                if (target != null && target.isFile()) {
                    new FileManagerController(activity, model -> {}).windroidAddGame(target, container);
                    if (activity instanceof MainActivity)
                        ((MainActivity)activity).navigateToMainDestination(R.id.main_menu_shortcuts);
                }
                else pickExe(activity, container, target);
            })
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }

    // ------------------------------------------------------------- Debug Logs
    public static void debugLogs(Activity activity) {
        WindroidLogs.show(activity);
    }
}
"""


def patch_drawer(root):
    main = os.path.join(root, "app", "src", "main")
    res = os.path.join(main, "res")
    java = os.path.join(main, "java", "com", "winlator", "cmod")
    for name, path_data in (("windroid_ic_menu", MENU_PATH), ("windroid_nav_debug", BUG_PATH),
                            ("windroid_nav_about", INFO_PATH), ("windroid_nav_settings", COG_PATH)):
        write(os.path.join(res, "drawable", name + ".xml"), _vector(path_data))
    write(os.path.join(res, "layout", "windroid_nav_header.xml"), NAV_HEADER.replace("@BUILD@", str(WINDROID_X_BUILD)))
    import base64
    os.makedirs(os.path.join(res, "drawable-nodpi"), exist_ok=True)
    with open(os.path.join(res, "drawable-nodpi", "windroid_logo_egypt.png"), "wb") as f:
        f.write(base64.b64decode(EGYPT_LOGO_B64))
    write(os.path.join(java, "WindroidMenus.java"), WINDROID_MENUS_JAVA)
    # landscape layout: same header and look
    edit(os.path.join(res, "layout-land", "main_activity.xml"), [
        ('        android:fitsSystemWindows="false"\n        app:menu="@menu/main_menu" />',
         '        android:fitsSystemWindows="false"\n        app:itemIconTint="#FF3D5AFE"\n        app:itemTextColor="#FFFFFFFF"\n'
         '        app:headerLayout="@layout/windroid_nav_header"\n        app:menu="@menu/main_menu" />'),
    ])
    # the theme painted the menu icons grey after the app started: Windroid blue instead
    edit(os.path.join(java, "ui", "theme", "WinZTheme.kt"), [
        ("                drawer.itemIconTintList = tint\n",
         "                drawer.itemIconTintList = ColorStateList.valueOf(0xFF3D5AFE.toInt())   // Windroid blue\n"),
    ])
    # menu icons in Windroid blue (as in Windroid 1), whatever the theme sets
    edit(os.path.join(java, "MainActivity.java"), [
        ("        setNavigationViewItemTextColor(navigationView, Color.WHITE);\n",
         "        setNavigationViewItemTextColor(navigationView, Color.WHITE);\n"
         "        navigationView.setItemIconTintList(android.content.res.ColorStateList.valueOf(0xFF3D5AFE));   // Windroid blue\n"),
    ])

    # the side menu is shown, the bottom bar is not
    edit(os.path.join(res, "layout", "main_activity.xml"), [
        ('        android:orientation="vertical"\n        android:visibility="gone">',
         '        android:orientation="vertical">'),
        ('            android:background="@drawable/ui_bottom_nav_shell"',
         '            android:background="@drawable/ui_bottom_nav_shell"\n            android:visibility="gone"'),
        ('            app:itemIconTint="@color/ui_accent"\n            app:itemTextColor="@color/ui_text_primary"\n            app:menu="@menu/main_menu" />',
         '            app:itemIconTint="#FF3D5AFE"\n            app:itemTextColor="#FFFFFFFF"\n'
         '            app:headerLayout="@layout/windroid_nav_header"\n            app:menu="@menu/main_menu" />'),
    ])
    # menu items: Games, Computers, Input Controls, Settings, About, Debug Logs
    edit(os.path.join(res, "menu", "main_menu.xml"), [
        ('android:id="@+id/main_menu_steam" android:title="Steam" />',
         'android:id="@+id/main_menu_steam" android:title="Steam" android:visible="false" />'),
        ('android:id="@+id/main_menu_file_manager" android:title="File Manager" />',
         'android:id="@+id/main_menu_file_manager" android:title="File Manager" android:visible="false" />'),
        ('android:icon="@drawable/icon_settings"', 'android:icon="@drawable/windroid_nav_settings"'),
        ('android:icon="@drawable/icon_info" android:id="@+id/main_menu_about" android:title="@string/about" />',
         'android:icon="@drawable/windroid_nav_about" android:id="@+id/main_menu_about" android:title="@string/about" />\n'
         '        <item android:icon="@drawable/windroid_nav_debug" android:id="@+id/main_menu_debug_logs" android:title="Debug Logs" />'),
    ])
    edit(os.path.join(java, "MainActivity.java"), [
        ("        drawerLayout.setDrawerLockMode(DrawerLayout.LOCK_MODE_LOCKED_CLOSED);",
         "        drawerLayout.setDrawerLockMode(DrawerLayout.LOCK_MODE_UNLOCKED);"),
        # ☰ on the top bar
        ("            if (actionBar != null) actionBar.setDisplayHomeAsUpEnabled(false);\n"
         "            onNavigationItemSelected(",
         "            if (actionBar != null) {\n"
         "                actionBar.setDisplayHomeAsUpEnabled(true);\n"
         "                actionBar.setHomeAsUpIndicator(R.drawable.windroid_ic_menu);\n"
         "            }\n"
         "            onNavigationItemSelected("),
        ("            actionBar.setDisplayHomeAsUpEnabled(detail);\n"
         "            if (detail) actionBar.setHomeAsUpIndicator(R.drawable.ui_ic_back);\n",
         "            actionBar.setDisplayHomeAsUpEnabled(true);\n"
         "            actionBar.setHomeAsUpIndicator(detail ? R.drawable.ui_ic_back : R.drawable.windroid_ic_menu);\n"),
        ("            if (editInputControls) {\n"
         "                onBackPressed();\n"
         "                return true;\n"
         "            }\n\n"
         "            return true;",
         "            if (editInputControls) {\n"
         "                onBackPressed();\n"
         "                return true;\n"
         "            }\n\n"
         "            toggleDrawer();\n"
         "            return true;"),
        ("    public void toggleDrawer() {\n    }",
         "    public void toggleDrawer() {\n"
         "        if (drawerLayout == null) return;\n"
         "        if (drawerLayout.isDrawerOpen(GravityCompat.START)) drawerLayout.closeDrawer(GravityCompat.START);\n"
         "        else drawerLayout.openDrawer(GravityCompat.START);\n"
         "    }"),
        ("        bottomNavigation.setVisibility((visible && !isLandscapeOrientation()) ? View.VISIBLE : View.GONE);",
         "        bottomNavigation.setVisibility(View.GONE);   // Windroid: the side menu replaces the bottom bar"),
        ("            case R.id.main_menu_about:\n",
         "            case R.id.main_menu_debug_logs:\n"
         "                drawerLayout.closeDrawer(GravityCompat.START);\n"
         "                WindroidMenus.debugLogs(this);\n"
         "                break;\n"
         "            case R.id.main_menu_about:\n"
         "                drawerLayout.closeDrawer(GravityCompat.START);\n"),
    ])
    # sideways: ☰ next to the title
    edit(os.path.join(java, "ui", "LandscapeMainNavigation.kt"), [
        ("import androidx.compose.material.icons.outlined.Computer\n",
         "import androidx.compose.material.icons.outlined.Computer\n"
         "import androidx.compose.material.icons.outlined.Menu\n"),
        ("        verticalAlignment = Alignment.CenterVertically\n    ) {\n        Text(\n            title,",
         "        verticalAlignment = Alignment.CenterVertically\n    ) {\n"
         "        Destination(Icons.Outlined.Menu, \"Menu\", false) { activity?.toggleDrawer() }\n"
         "        Spacer(Modifier.size(10.dp))\n"
         "        Text(\n            title,"),
    ])
    lib = os.path.join(java, "ui", "library", "BitmapComposeCompat.kt")
    edit(lib, [
        ("import androidx.compose.material.icons.outlined.Dns\n",
         "import androidx.compose.material.icons.outlined.Dns\n"
         "import androidx.compose.material.icons.outlined.Computer\n"
         "import androidx.compose.material.icons.outlined.Gamepad\n"
         "import androidx.compose.material.icons.outlined.Menu\n"),
        # + in Games: Windroid's way of adding a game
        ("    if (showAddGames.value) {\n        ModalBottomSheet(",
         "    LaunchedEffect(showAddGames.value) {\n"
         "        if (showAddGames.value) {\n"
         "            showAddGames.value = false\n"
         "            activity?.let { com.winlator.cmod.WindroidMenus.addGame(it) }\n"
         "        }\n"
         "    }\n"
         "    if (false && showAddGames.value) {\n        ModalBottomSheet("),
        # sideways Games bar: ☰ and Windroid's icons
        ("    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {\n        Text(\n            uiStr(R.string.library),",
         "    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {\n"
         "        LibraryTopIcon(Icons.Outlined.Menu, false) { activity?.toggleDrawer() }\n"
         "        Spacer(Modifier.width(8.dp))\n"
         "        Text(\n            uiStr(R.string.library),"),
        ("        LibraryTopIcon(Icons.Outlined.Home, true) {}\n"
         "        LibraryTopIcon(Icons.Outlined.Dns, false) { activity?.navigateToMainDestination(R.id.main_menu_containers) }\n"
         "        LibraryTopIcon(Icons.Outlined.SportsEsports, false) { activity?.navigateToMainDestination(R.id.main_menu_input_controls) }\n",
         "        LibraryTopIcon(Icons.Outlined.SportsEsports, true) {}\n"
         "        LibraryTopIcon(Icons.Outlined.Computer, false) { activity?.navigateToMainDestination(R.id.main_menu_containers) }\n"
         "        LibraryTopIcon(Icons.Outlined.Gamepad, false) { activity?.navigateToMainDestination(R.id.main_menu_input_controls) }\n"),
    ])
    # adding a game uses Ludashi's own "add to library" (icon, drive letter, artwork)
    edit(os.path.join(java, "ui", "filemanager", "FileManagerController.java"), [
        ("    private void createShortcutDirectly(File file, Container container) {",
         "    public void windroidAddGame(File file, Container container) {\n"
         "        createShortcutDirectly(file, container);\n"
         "    }\n\n"
         "    private void createShortcutDirectly(File file, Container container) {"),
    ])
    log("side menu: ☰ Games / Computers / Input Controls / Settings / About / Debug Logs, + adds a game from its .exe")


# ----------------------------------------------------------------------------- Windroid's game settings
# A "Windroid" card at the top of every game's settings (Ludashi's computer settings stay as
# they are). A big blue button turns the game's Special Settings on; off = nothing below works.
#   Old game fixes  : exact x87 math, careful memory, 1 GHz timer, one CPU core
#                     (Box64 when WOWBox64 runs the game, FEX when FEXCore runs it)
#   Game videos off : Wine's video decoder is off for this game's .exe only
#   Windows version : this game only (Wine: AppDefaults\<game.exe>\Version)
WINDROID_GAME_JAVA = r"""package com.winlator.cmod;

import com.winlator.cmod.container.Container;
import com.winlator.cmod.container.Shortcut;
import com.winlator.cmod.core.EnvVars;
import com.winlator.cmod.core.WineRegistryEditor;

import java.io.File;

//  Windroid X - Special Settings of a game (saved in the game's own shortcut)
public final class WindroidGame {
    public static final String KEY_SPECIAL = "windroidSpecial";
    public static final String KEY_OLD_GAME = "windroidOldGame";
    public static final String KEY_NO_VIDEOS = "windroidNoVideos";
    public static final String KEY_WIN_VERSION = "windroidWinVersion";
    // faster loading: Box64 keeps what it already translated on the phone (DynaCache, Box64 0.3.8+),
    // so the next start of the game does not translate everything again
    public static final String KEY_FAST_LOAD = "windroidFastLoad";
    public static final String[] WIN_NAMES = {"Same as the computer", "Windows 98", "Windows XP", "Windows 7", "Windows 10"};
    public static final String[] WIN_VERSIONS = {"", "win98", "winxp", "win7", "win10"};

    private WindroidGame() {}

    private static boolean on(Shortcut shortcut, String key) {
        return "1".equals(shortcut.getExtra(key));
    }

    public static boolean special(Shortcut shortcut) {
        return shortcut != null && on(shortcut, KEY_SPECIAL);
    }

    public static String winName(Shortcut shortcut) {
        String v = shortcut.getExtra(KEY_WIN_VERSION);
        for (int i = 0; i < WIN_VERSIONS.length; i++) if (WIN_VERSIONS[i].equals(v)) return WIN_NAMES[i];
        return WIN_NAMES[0];
    }

    public static String winValue(String name) {
        for (int i = 0; i < WIN_NAMES.length; i++) if (WIN_NAMES[i].equals(name)) return WIN_VERSIONS[i].isEmpty() ? null : WIN_VERSIONS[i];
        return null;
    }

    // Every game keeps its own settings: the first time a game is opened (settings or play),
    // the computer's current values are copied into the game. After that, changing the
    // computer or another game never changes this game - even on the same computer.
    private static final String KEY_FROZEN = "windroidFrozen";

    public static void freeze(Shortcut shortcut) {
        if (shortcut == null || shortcut.container == null || on(shortcut, KEY_FROZEN)) return;
        Container c = shortcut.container;
        String[][] values = {
            {"screenSize", c.getScreenSize()}, {"graphicsDriver", c.getGraphicsDriver()},
            {"graphicsDriverConfig", c.getGraphicsDriverConfig()}, {"dxwrapper", c.getDXWrapper()},
            {"dxwrapperConfig", c.getDXWrapperConfig()}, {"audioDriver", c.getAudioDriver()},
            {"emulator", c.getEmulator()}, {"box64Version", c.getBox64Version()},
            {"box64Preset", c.getBox64Preset()}, {"fexcoreVersion", c.getFEXCoreVersion()},
            {"fexcorePreset", c.getFEXCorePreset()}, {"wincomponents", c.getWinComponents()},
            {"lc_all", c.getLC_ALL()}};
        for (String[] v : values) {
            if (v[1] != null && !v[1].isEmpty() && shortcut.getExtra(v[0]).isEmpty()) shortcut.putExtra(v[0], v[1]);
        }
        shortcut.putExtra(KEY_FROZEN, "1");
        shortcut.saveData();
    }

    // GTA Vice City (DirectX 8). The settings that ran it on Ahmed's phone (build 23):
    // DXVK 2.3.1 + d8vk, VKD3D 2.14.1 (12_2), DDraw dd7to9, X11, Vulkan screen BGRA,
    // screen fifo + driver mailbox, Sync Frame + Disable Present Wait on.
    // Less lag: Box64 Intermediate instead of Stability, and no old-game fixes (they used 1 CPU core).
    public static boolean isGta(Shortcut shortcut) {
        String text = (shortcut.name + " " + shortcut.path).toLowerCase(java.util.Locale.ENGLISH);
        return text.contains("gta") || text.contains("vice city");
    }

    public static void gtaPreset(Shortcut shortcut) {
        Container container = shortcut.container;
        shortcut.putExtra(KEY_SPECIAL, "1");
        shortcut.putExtra(KEY_OLD_GAME, null);
        shortcut.putExtra(KEY_WIN_VERSION, "winxp");
        shortcut.putExtra(KEY_NO_VIDEOS, "1");
        shortcut.putExtra("screenSize", "800x600");
        shortcut.putExtra("controlsProfile", "91");   // the GTA Vice City gamepad
        shortcut.putExtra("displayServer", "java");    // X11
        vulkanScreen(shortcut);
        shortcut.setSurfaceFormat("bgra8");
        shortcut.setRendererPresentMode("fifo");
        String graphics = shortcut.getExtra("graphicsDriverConfig", container != null ? container.getGraphicsDriverConfig() : "");
        graphics = setConfigSep(graphics, "presentMode", "mailbox", ";");
        graphics = setConfigSep(graphics, "syncFrame", "1", ";");
        graphics = setConfigSep(graphics, "disablePresentWait", "1", ";");
        shortcut.putExtra("graphicsDriverConfig", graphics);
        shortcut.putExtra("dxwrapper", "dxvk+vkd3d");
        String config = shortcut.getExtra("dxwrapperConfig", container != null ? container.getDXWrapperConfig() : "");
        config = setConfig(config, "version", "2.3.1");
        config = setConfig(config, "vkd3dVersion", "2.14.1");
        config = setConfig(config, "vkd3dLevel", "12_2");
        config = setConfig(config, "ddrawrapper", "dd7to9");
        config = setConfig(config, "framerate", "0");
        shortcut.putExtra("dxwrapperConfig", config);
        if (isArm64(container)) shortcut.putExtra("fexcorePreset", "INTERMEDIATE");
        else shortcut.putExtra("box64Preset", "INTERMEDIATE");
        shortcut.saveData();
    }

    private static boolean isArm64(Container container) {
        return container != null && container.getWineVersion() != null
            && container.getWineVersion().toLowerCase(java.util.Locale.ENGLISH).contains("arm64ec");
    }

    // the app's own screen draws with Vulkan, not EGL: EGL crashed inside Mali's OpenGL driver
    // ("libGLES_mali.so ... null pointer") in Road Rash, twice
    private static void vulkanScreen(Shortcut shortcut) {
        shortcut.setRendererNative(false);
    }

    // DXVK 1.x ships its own small d3d8.dll (d3d8to9: DirectX 8 -> DirectX 9 on DXVK 1).
    // Ludashi put d8vk over it, and d8vk is DXVK 2 inside: the same vkQueueSubmit2 crash on Mali.
    public static boolean keepOwnD3D8(String dxvkWrapper) {
        return dxvkWrapper != null && dxvkWrapper.startsWith("dxvk-1.");
    }

    // the name of the one-tap settings this game has (null = none)
    public static String presetName(Shortcut shortcut) {
        if (isRoadRash(shortcut)) return "Road Rash";
        if (isGta(shortcut)) return "GTA Vice City";
        if (isPes(shortcut)) return "PES 2021";
        return null;
    }

    public static void applyPreset(Shortcut shortcut) {
        if (isRoadRash(shortcut)) oldGamePreset(shortcut);
        else if (isGta(shortcut)) gtaPreset(shortcut);
        else if (isPes(shortcut)) pesPreset(shortcut);
    }

    // PES 2021 (64-bit, DirectX 11): first try = GTA's recipe that works on this Mali
    // (DXVK 2.3.1 + VKD3D 2.14.1, Sync Frame + Disable Present Wait), 1280x720, Box64 Intermediate
    public static boolean isPes(Shortcut shortcut) {
        String text = norm(shortcut.name + " " + shortcut.path);
        return text.contains("pes20") || text.contains("efootball") || text.contains("proevolution");
    }

    public static void pesPreset(Shortcut shortcut) {
        Container container = shortcut.container;
        shortcut.putExtra(KEY_SPECIAL, "1");
        shortcut.putExtra(KEY_OLD_GAME, null);
        shortcut.putExtra(KEY_WIN_VERSION, "win10");
        shortcut.putExtra("screenSize", "1280x720");
        vulkanScreen(shortcut);
        shortcut.setSurfaceFormat("bgra8");
        shortcut.setRendererPresentMode("fifo");
        String graphics = shortcut.getExtra("graphicsDriverConfig", container != null ? container.getGraphicsDriverConfig() : "");
        graphics = setConfigSep(graphics, "presentMode", "mailbox", ";");
        graphics = setConfigSep(graphics, "syncFrame", "1", ";");
        graphics = setConfigSep(graphics, "disablePresentWait", "1", ";");
        shortcut.putExtra("graphicsDriverConfig", graphics);
        shortcut.putExtra("dxwrapper", "dxvk+vkd3d");
        String config = shortcut.getExtra("dxwrapperConfig", container != null ? container.getDXWrapperConfig() : "");
        config = setConfig(config, "version", "2.3.1");
        config = setConfig(config, "vkd3dVersion", "2.14.1");
        config = setConfig(config, "vkd3dLevel", "12_2");
        shortcut.putExtra("dxwrapperConfig", config);
        if (isArm64(container)) shortcut.putExtra("fexcorePreset", "INTERMEDIATE");
        else shortcut.putExtra("box64Preset", "INTERMEDIATE");
        shortcut.putExtra(KEY_FAST_LOAD, "1");
        shortcut.saveData();
    }

    // ---- "Save this game's settings": a copy of everything the game has, kept in the app's
    // own folder (stays while Windroid X is installed, updates included). Kept by the game's
    // name, so it can come back even if the game is deleted and added again.
    private static File savedFile(android.content.Context context, Shortcut shortcut) {
        File dir = new File(context.getFilesDir(), "windroid/saved_settings");
        dir.mkdirs();
        String key = norm(shortcut.name);
        return new File(dir, (key.isEmpty() ? "game" : key) + ".json");
    }

    public static boolean saveSettings(android.content.Context context, Shortcut shortcut) {
        try (java.io.FileOutputStream out = new java.io.FileOutputStream(savedFile(context, shortcut))) {
            org.json.JSONObject data = new org.json.JSONObject(shortcut.windroidExtras().toString());
            data.remove("uuid");
            out.write(data.toString(2).getBytes("UTF-8"));
            return true;
        }
        catch (Throwable e) { return false; }
    }

    // when it was saved ("" = never)
    public static String savedTime(android.content.Context context, Shortcut shortcut) {
        File f = savedFile(context, shortcut);
        if (!f.isFile()) return "";
        return new java.text.SimpleDateFormat("d MMM  HH:mm", java.util.Locale.ENGLISH).format(new java.util.Date(f.lastModified()));
    }

    public static boolean restoreSettings(android.content.Context context, Shortcut shortcut) {
        try {
            byte[] bytes = java.nio.file.Files.readAllBytes(savedFile(context, shortcut).toPath());
            org.json.JSONObject data = new org.json.JSONObject(new String(bytes, "UTF-8"));
            java.util.Iterator<String> keys = data.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                shortcut.putExtra(key, data.optString(key, null));
            }
            shortcut.saveData();
            return true;
        }
        catch (Throwable e) { return false; }
    }

    public static String configValue(String config, String key, String fallback) {
        if (config != null) for (String part : config.split(",")) if (part.startsWith(key + "=")) return part.substring(key.length() + 1);
        return fallback;
    }

    // the one-tap Road Rash settings are shown only in Road Rash (ROADRASH, DEMORASH...)
    public static boolean isRoadRash(Shortcut shortcut) {
        String text = (shortcut.name + " " + shortcut.path).toLowerCase(java.util.Locale.ENGLISH);
        return text.contains("rash");
    }

    // Settings -> "Controls by game name": a game shows the gamepad whose name looks like the
    // game's name (Road Rash -> ROADRASH / DEMORASH, Tarzan -> TARZAN, GTA Vice City -> GTA VC 8)
    public static final String PREF_AUTO_CONTROLS = "windroid_auto_controls";

    private static String norm(String text) {
        return text == null ? "" : text.toLowerCase(java.util.Locale.ENGLISH).replaceAll("[^a-z0-9]", "");
    }

    private static int common(String a, String b) {
        int best = 0;
        int[][] d = new int[a.length() + 1][b.length() + 1];
        for (int i = 1; i <= a.length(); i++)
            for (int j = 1; j <= b.length(); j++)
                if (a.charAt(i - 1) == b.charAt(j - 1)) { d[i][j] = d[i - 1][j - 1] + 1; best = Math.max(best, d[i][j]); }
        return best;
    }

    public static com.winlator.cmod.inputcontrols.ControlsProfile autoProfile(android.content.Context context, Shortcut shortcut,
                                                                         java.util.List<com.winlator.cmod.inputcontrols.ControlsProfile> profiles) {
        if (shortcut == null || profiles == null) return null;
        if (!androidx.preference.PreferenceManager.getDefaultSharedPreferences(context).getBoolean(PREF_AUTO_CONTROLS, true)) return null;
        String exe = shortcut.path == null ? "" : shortcut.path.replace('\\', '/');
        exe = exe.substring(exe.lastIndexOf('/') + 1).replaceAll("(?i)\\.exe.*$", "");
        String[] names = {norm(shortcut.name), norm(exe)};
        com.winlator.cmod.inputcontrols.ControlsProfile best = null;
        double bestScore = 0;
        for (com.winlator.cmod.inputcontrols.ControlsProfile profile : profiles) {
            String p = norm(profile.getName());
            if (p.length() < 2) continue;
            for (String g : names) {
                if (g.isEmpty()) continue;
                int c = g.equals(p) ? 99 : common(g, p);
                double score = c >= 99 ? 99 : (c >= 4 ? (double)c / Math.min(g.length(), p.length()) : 0);
                if (score >= 0.5 && score > bestScore) { bestScore = score; best = profile; }
            }
        }
        return best;
    }

    // One tap for Road Rash (1996, DirectDraw). Ahmed's settings that ran it with no lag (build 23):
    // FEXCore Intermediate, 640x480, X++, Vulkan screen RGBA, mailbox, cnc-ddraw.
    // His picture was broken because WineD3D needs OpenGL ("Failed to get a GL context" on Mali):
    // cnc-ddraw had nothing to draw with. DXVK gives cnc-ddraw Direct3D 9 on Vulkan = the good
    // picture of build 22, now together with FEXCore's speed.
    public static void oldGamePreset(Shortcut shortcut) {
        Container container = shortcut.container;
        shortcut.putExtra(KEY_SPECIAL, "1");
        shortcut.putExtra(KEY_OLD_GAME, null);   // the fixes only slowed it (1 CPU core)
        shortcut.putExtra(KEY_WIN_VERSION, "winxp");
        shortcut.putExtra("controlsProfile", "9092");   // the Road Rash gamepad
        shortcut.putExtra("screenSize", "640x480");
        shortcut.putExtra("displayServer", "native");   // X++
        vulkanScreen(shortcut);
        shortcut.setSurfaceFormat("rgba8");
        if (isArm64(container)) {
            shortcut.putExtra("emulator", "FEXCore");
            shortcut.putExtra("fexcorePreset", "INTERMEDIATE");
        }
        else shortcut.putExtra("box64Preset", "INTERMEDIATE");
        String wrapper = shortcut.getExtra("dxwrapper", container != null ? container.getDXWrapper() : "");
        if (!wrapper.contains("dxvk")) shortcut.putExtra("dxwrapper", "dxvk+vkd3d");
        String config = shortcut.getExtra("dxwrapperConfig", container != null ? container.getDXWrapperConfig() : "");
        config = setConfig(config, "ddrawrapper", "cnc-ddraw");
        if (configValue(config, "version", "").isEmpty()) config = setConfig(config, "version", "2.3.1");
        shortcut.putExtra("dxwrapperConfig", config);
        String graphics = shortcut.getExtra("graphicsDriverConfig", container != null ? container.getGraphicsDriverConfig() : "");
        graphics = setConfigSep(graphics, "syncFrame", "0", ";");
        graphics = setConfigSep(graphics, "disablePresentWait", "0", ";");
        shortcut.putExtra("graphicsDriverConfig", graphics);
        noTearing(shortcut);
        shortcut.saveData();
    }

    // the picture cut in two (tearing): every picture waits for the screen
    private static void noTearing(Shortcut shortcut) {
        Container container = shortcut.container;
        String graphics = shortcut.getExtra("graphicsDriverConfig", container != null ? container.getGraphicsDriverConfig() : "");
        // mailbox: no picture cut in two, and no waiting like fifo (fifo made Road Rash stutter)
        shortcut.putExtra("graphicsDriverConfig", setConfigSep(graphics, "presentMode", "mailbox", ";"));
        shortcut.setRendererPresentMode("mailbox");
    }

    private static String setConfigSep(String config, String key, String value, String sep) {
        StringBuilder out = new StringBuilder();
        boolean found = false;
        if (config != null) {
            for (String part : config.split(java.util.regex.Pattern.quote(sep))) {
                if (part.isEmpty()) continue;
                if (part.startsWith(key + "=")) { part = key + "=" + value; found = true; }
                out.append(out.length() > 0 ? sep : "").append(part);
            }
        }
        if (!found) out.append(out.length() > 0 ? sep : "").append(key).append("=").append(value);
        return out.toString();
    }

    private static String setConfig(String config, String key, String value) {
        StringBuilder out = new StringBuilder();
        boolean found = false;
        if (config != null) {
            for (String part : config.split(",")) {
                if (part.isEmpty()) continue;
                if (part.startsWith(key + "=")) { part = key + "=" + value; found = true; }
                out.append(out.length() > 0 ? "," : "").append(part);
            }
        }
        if (!found) out.append(out.length() > 0 ? "," : "").append(key).append("=").append(value);
        return out.toString();
    }

    // cnc-ddraw: draw with Direct3D 9 (= DXVK -> Vulkan). Its "auto" can pick OpenGL, and the
    // phone's OpenGL driver (Mali) crashed the app (SIGSEGV in libGLES_mali.so).
    public static void writeCncDdrawIni(File ini) {
        String text = "[ddraw]\r\n"
            + "renderer=direct3d9\r\n"
            + "singlecpu=false\r\n"
            + "vsync=true\r\n"
            + "maintas=true\r\n"
            + "adjmouse=true\r\n";
        try (java.io.FileOutputStream out = new java.io.FileOutputStream(ini)) {
            out.write(text.getBytes("UTF-8"));
        }
        catch (Throwable ignored) {}
    }

    // called when the game starts, after the game's own variables: these win over the presets
    public static void apply(Shortcut shortcut, Container container, EnvVars envVars) {
        if (shortcut == null) return;
        boolean special = special(shortcut);
        if (special && on(shortcut, KEY_OLD_GAME)) {
            String[][] fixes = {
                {"BOX64_DYNAREC_FASTROUND", "0"}, {"BOX64_DYNAREC_FASTNAN", "0"}, {"BOX64_DYNAREC_X87DOUBLE", "1"},
                {"BOX64_DYNAREC_SAFEFLAGS", "2"}, {"BOX64_DYNAREC_STRONGMEM", "1"}, {"BOX64_DYNAREC_BIGBLOCK", "0"},
                {"BOX64_DYNAREC_CALLRET", "0"}, {"BOX64_RDTSC_1GHZ", "1"}, {"BOX64_MAXCPU", "1"},
                {"FEX_X87REDUCEDPRECISION", "0"}, {"FEX_MULTIBLOCK", "0"}, {"FEX_TSOENABLED", "1"},
                {"FEX_VECTORTSOENABLED", "1"},
                {"WINE_CPU_TOPOLOGY", "1:0"}, {"WINE_LARGE_ADDRESS_AWARE", "0"}};
            for (String[] f : fixes) envVars.put(f[0], f[1]);
        }
        registry(shortcut, container, special);
        if (special && on(shortcut, KEY_FAST_LOAD)) {
            envVars.put("BOX64_DYNACACHE", "1");
            envVars.put("BOX64_DYNACACHE_MIN", "16");
            android.util.Log.i("Windroid", "windroid: faster loading on (Box64 keeps its translation)");
        }
        // DXVK 1 + d3d8to9: Wine must take the DXVK files, not its own (WineD3D = OpenGL, which fails on Mali)
        String wrapper = shortcut.getExtra("dxwrapper", container != null ? container.getDXWrapper() : "");
        String config = shortcut.getExtra("dxwrapperConfig", container != null ? container.getDXWrapperConfig() : "");
        if (container != null) {
            File wow = new File(container.getRootDir(), ".wine/drive_c/windows/syswow64");
            long d3d8 = new File(wow, "d3d8.dll").length(), d3d9 = new File(wow, "d3d9.dll").length();
            String d8 = d3d8 == 123904 ? "DXVK 1 d3d8to9" : d3d8 == 3313678 ? "d8vk (DXVK 2)" : d3d8 == 0 ? "none" : "Wine's own (" + d3d8 + ")";
            String d9 = d3d9 == 3305486 ? "DXVK 1.10.3" : d3d9 == 4046862 ? "DXVK 2.3.1" : d3d9 == 0 ? "none" : "Wine's own (" + d3d9 + ")";
            android.util.Log.i("Windroid", "windroid: DirectX files - wrapper " + wrapper + " [" + config + "], 32-bit d3d8.dll = " + d8 + ", d3d9.dll = " + d9);
        }
        if (special && wrapper.contains("dxvk")) {
            // with DXVK, Ludashi leaves WineD3D on OpenGL; something in the game (GTA: the DirectDraw
            // check) still opened WineD3D and OpenGL failed on Mali -> Vulkan for WineD3D too
            if (envVars.get("WINE_D3D_CONFIG") == null || envVars.get("WINE_D3D_CONFIG").isEmpty())
                envVars.put("WINE_D3D_CONFIG", "renderer=vulkan,csmt=0x3");
            // Debug Logs on: write which DirectX DLL Wine really loads (Windows' own / DXVK / cnc-ddraw)
            String debug = envVars.get("WINEDEBUG");
            if (debug != null && !debug.isEmpty() && !debug.equals("-all") && !debug.contains("loaddll"))
                envVars.put("WINEDEBUG", debug + ",+loaddll");
        }
        if (wrapper.contains("dxvk") && configValue(config, "version", "").startsWith("1.")) {
            String old = envVars.get("WINEDLLOVERRIDES");
            String add = "d3d8,d3d9,dxgi,d3d11,d3d10core=n,b";
            envVars.put("WINEDLLOVERRIDES", old == null || old.isEmpty() ? add : old + ";" + add);
            android.util.Log.i("Windroid", "windroid: WINEDLLOVERRIDES = " + envVars.get("WINEDLLOVERRIDES"));
        }
    }

    private static void registry(Shortcut shortcut, Container container, boolean special) {
        if (container == null || shortcut.path == null) return;
        String exe = shortcut.path.replace('"', ' ').trim().replace('\\', '/');
        exe = exe.substring(exe.lastIndexOf('/') + 1);
        if (exe.isEmpty()) return;
        File userReg = new File(container.getRootDir(), ".wine/user.reg");
        if (!userReg.isFile()) return;
        String appKey = "Software\\Wine\\AppDefaults\\" + exe;
        try (WineRegistryEditor registry = new WineRegistryEditor(userReg)) {
            if (special && on(shortcut, KEY_NO_VIDEOS)) registry.setStringValue(appKey + "\\DllOverrides", "winegstreamer", "");
            else registry.removeValue(appKey + "\\DllOverrides", "winegstreamer");
            String win = special ? shortcut.getExtra(KEY_WIN_VERSION) : "";
            if (win.isEmpty()) registry.removeValue(appKey, "Version");
            else registry.setStringValue(appKey, "Version", win);
        }
        catch (Throwable e) {}
    }
}
"""

WINDROID_GAME_KT = r"""package com.winlator.cmod.ui.shortcut

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.winlator.cmod.WindroidGame
import com.winlator.cmod.container.Shortcut
import com.winlator.cmod.ui.settings.SettingChoice
import com.winlator.cmod.ui.settings.SettingToggle
import com.winlator.cmod.ui.settings.SettingsDivider

// Windroid X - the "Windroid" card at the top of a game's settings
@Composable
internal fun WindroidGameSettings(shortcut: Shortcut, onApplied: () -> Unit = {}) {
    val context = LocalContext.current
    fun isOn(key: String) = shortcut.getExtra(key) == "1"
    fun save(key: String, value: String?) { shortcut.putExtra(key, value); shortcut.saveData() }
    var special by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_SPECIAL)) }
    var oldGame by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_OLD_GAME)) }
    var noVideos by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_NO_VIDEOS)) }
    var fastLoad by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_FAST_LOAD)) }
    var win by remember(shortcut) { mutableStateOf(WindroidGame.winName(shortcut)) }

    Column(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp)) {
        Text("Windroid", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = { special = !special; save(WindroidGame.KEY_SPECIAL, if (special) "1" else null) },
            modifier = Modifier.fillMaxWidth(),
            colors = ButtonDefaults.buttonColors(
                containerColor = if (special) Color(0xFF2962FF) else Color(0xFF5F6368),
                contentColor = Color.White
            )
        ) {
            Text(if (special) "\uD83D\uDD35  Special Settings: ON" else "\u26AA  Special Settings: OFF",
                fontWeight = FontWeight.SemiBold)
        }
        val presetName = WindroidGame.presetName(shortcut)
        if (presetName != null) {
        Spacer(Modifier.height(8.dp))
        OutlinedButton(
            onClick = {
                WindroidGame.applyPreset(shortcut)
                special = true
                oldGame = shortcut.getExtra(WindroidGame.KEY_OLD_GAME) == "1"
                fastLoad = shortcut.getExtra(WindroidGame.KEY_FAST_LOAD) == "1"
                win = WindroidGame.winName(shortcut)
                android.widget.Toast.makeText(context, "$presetName settings applied \u2713", android.widget.Toast.LENGTH_LONG).show()
                onApplied()
            },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("\u26A1  Best settings for $presetName")
        }
        }
        // Windroid: keep this game's settings, and bring them back any time
        var savedAt by remember(shortcut) { mutableStateOf(WindroidGame.savedTime(context, shortcut)) }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = {
                if (WindroidGame.saveSettings(context, shortcut)) {
                    savedAt = WindroidGame.savedTime(context, shortcut)
                    android.widget.Toast.makeText(context, "Settings of this game saved \u2713", android.widget.Toast.LENGTH_SHORT).show()
                }
                else android.widget.Toast.makeText(context, "Could not save", android.widget.Toast.LENGTH_SHORT).show()
            },
            modifier = Modifier.fillMaxWidth(),
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF2E7D32), contentColor = Color.White)
        ) {
            Text("\uD83D\uDCBE  Save this game's settings", fontWeight = FontWeight.SemiBold)
        }
        if (savedAt.isNotEmpty()) {
            Spacer(Modifier.height(8.dp))
            OutlinedButton(
                onClick = {
                    if (WindroidGame.restoreSettings(context, shortcut)) {
                        special = WindroidGame.special(shortcut)
                        oldGame = shortcut.getExtra(WindroidGame.KEY_OLD_GAME) == "1"
                        fastLoad = shortcut.getExtra(WindroidGame.KEY_FAST_LOAD) == "1"
                        noVideos = shortcut.getExtra(WindroidGame.KEY_NO_VIDEOS) == "1"
                        win = WindroidGame.winName(shortcut)
                        android.widget.Toast.makeText(context, "Saved settings are back \u2713", android.widget.Toast.LENGTH_LONG).show()
                        onApplied()
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("\u21A9  Restore saved settings ($savedAt)")
            }
        }
    }
    if (special) {
        SettingsDivider()
        SettingToggle("Old game fixes (games from 1995-2005)", oldGame) {
            oldGame = it; save(WindroidGame.KEY_OLD_GAME, if (it) "1" else null)
        }
        SettingsDivider()
        SettingToggle("\uD83D\uDE80 Faster loading (keeps the translation)", fastLoad) {
            fastLoad = it; save(WindroidGame.KEY_FAST_LOAD, if (it) "1" else null)
        }
        SettingsDivider()
        SettingToggle("Game videos off", noVideos) {
            noVideos = it; save(WindroidGame.KEY_NO_VIDEOS, if (it) "1" else null)
        }
        SettingsDivider()
        SettingChoice("Windows version (this game)", win, WindroidGame.WIN_NAMES.toList()) {
            win = it; save(WindroidGame.KEY_WIN_VERSION, WindroidGame.winValue(it))
        }
    }
}
"""


def patch_game_settings(root):
    java = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod")
    edit(os.path.join(java, "container", "Shortcut.java"), [
        ("    public String getExtra(String name) { return getExtra(name, \"\"); }\n",
         "    public String getExtra(String name) { return getExtra(name, \"\"); }\n\n"
         "    // Windroid: all of the game's settings (Save / Restore this game's settings)\n"
         "    public JSONObject windroidExtras() { return extraData; }\n"),
    ])
    write(os.path.join(java, "WindroidGame.java"), WINDROID_GAME_JAVA)
    write(os.path.join(java, "ui", "shortcut", "WindroidGameSettings.kt"), WINDROID_GAME_KT)
    edit(os.path.join(java, "ui", "shortcut", "ShortcutEditorV2.kt"), [
        ("            SettingsCard { SettingText(uiStr(R.string.name), s.name) { s.name = it } }\n",
         "            SettingsCard { SettingText(uiStr(R.string.name), s.name) { s.name = it } }\n"
         "            SettingsCard { WindroidGameSettings(s.shortcut) {\n"
         "                s.screen = s.shortcut.getExtra(\"screenSize\", s.screen)\n"
         "                s.wrapper = StringUtils.parseIdentifier(s.shortcut.getExtra(\"dxwrapper\", s.wrapper))\n"
         "                s.wrapperConfig = s.shortcut.getExtra(\"dxwrapperConfig\", s.wrapperConfig)\n"
         "                s.ddrawWrapper = com.winlator.cmod.WindroidGame.configValue(s.wrapperConfig, \"ddrawrapper\", s.ddrawWrapper)\n"
         "                s.dxvkVersion = readConfig(s.wrapperConfig, \"version\", ',').ifBlank { s.dxvkVersion }\n"
         "                s.vkd3dVersion = readConfig(s.wrapperConfig, \"vkd3dVersion\", ',').ifBlank { s.vkd3dVersion }\n"
         "                s.vkd3dLevel = readConfig(s.wrapperConfig, \"vkd3dLevel\", ',').ifBlank { s.vkd3dLevel }\n"
         "                s.displayServer = if (s.shortcut.getExtra(\"displayServer\", \"native\") == \"native\") \"X++\" else \"X11\"\n"
         "                s.renderer = if (s.shortcut.getUseDisplayX()) \"DisplayX\" else if (s.shortcut.getRendererNative()) \"EGL\" else \"Vulkan\"\n"
         "                s.presentMode = s.shortcut.getRendererPresentMode()\n"
         "                s.surfaceFormat = s.shortcut.getSurfaceFormat()\n"
         "                s.graphicsConfig = s.shortcut.getExtra(\"graphicsDriverConfig\", s.graphicsConfig)\n"
         "                s.graphicsPresentMode = readConfig(s.graphicsConfig, \"presentMode\", ';').ifBlank { \"mailbox\" }\n"
         "                s.syncFrame = readConfig(s.graphicsConfig, \"syncFrame\", ';') == \"1\"\n"
         "                s.disablePresentWait = readConfig(s.graphicsConfig, \"disablePresentWait\", ';') == \"1\"\n"
         "                if (s.arm64 && s.shortcut.getExtra(\"emulator\") == \"FEXCore\") s.emulator = \"FEXCore\"\n"
         "                s.fexPreset = s.shortcut.getExtra(\"fexcorePreset\", s.fexPreset)\n"
         "                s.boxPreset = s.shortcut.getExtra(\"box64Preset\", s.boxPreset)\n"
         "                s.controlsProfile = s.shortcut.getExtra(\"controlsProfile\", s.controlsProfile)\n"
         "            } }\n"),
    ])
    edit(os.path.join(java, "ui", "shortcut", "ShortcutEditorV2.kt"), [
        ("        OpenGLDriverDefaults.migrateAutomaticMesaOverride(shortcut)\n        ShortcutEditorStateV2(shortcut)",
         "        OpenGLDriverDefaults.migrateAutomaticMesaOverride(shortcut)\n"
         "        com.winlator.cmod.WindroidGame.freeze(shortcut)   // Windroid: this game's own settings\n"
         "        ShortcutEditorStateV2(shortcut)"),
    ])
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("            shortcut.putExtra(\"lastRunAt\", String.valueOf(System.currentTimeMillis()));\n",
         "            WindroidGame.freeze(shortcut);   // Windroid: this game's own settings\n"
         "            shortcut.putExtra(\"lastRunAt\", String.valueOf(System.currentTimeMillis()));\n"),
        ("            if (!wineCpuTopologyValue.isEmpty()) {\n"
         "                envVars.put(\"WINE_CPU_TOPOLOGY\", wineCpuTopologyValue);\n"
         "            }\n",
         "            if (!wineCpuTopologyValue.isEmpty()) {\n"
         "                envVars.put(\"WINE_CPU_TOPOLOGY\", wineCpuTopologyValue);\n"
         "            }\n"
         "            WindroidGame.apply(shortcut, container, envVars);   // Windroid: the game's Special Settings\n"),
        ("                TarCompressorUtils.extract(TarCompressorUtils.Type.ZSTD, this, \"ddrawrapper/\" + ddrawrapper + \".tzst\",\n"
         "                        windowsDir, onExtractFileListener);\n",
         "                TarCompressorUtils.extract(TarCompressorUtils.Type.ZSTD, this, \"ddrawrapper/\" + ddrawrapper + \".tzst\",\n"
         "                        windowsDir, onExtractFileListener);\n"
         "                if (ddrawrapper.equals(\"cnc-ddraw\"))   // Windroid: Direct3D 9 (Vulkan), not OpenGL\n"
         "                    WindroidGame.writeCncDdrawIni(new File(windowsDir, \"syswow64/ddraw.ini\"));\n"),
    ])
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("                if (compareVersion(dxvkWrapper, \"2.4\") < 0) {\n",
         "                if (compareVersion(dxvkWrapper, \"2.4\") < 0 && !WindroidGame.keepOwnD3D8(dxvkWrapper)) {   // Windroid: DXVK 1 keeps d3d8to9\n"),
        # a new mark, so a computer that still has d8vk (or Wine's own files) gets the DXVK 1 files again
        ("            dxwrapper = dxvkWrapper + \";\" + vkd3dWrapper + \";\" + ddrawrapper;\n",
         "            dxwrapper = dxvkWrapper + \";\" + vkd3dWrapper + \";\" + ddrawrapper;\n"
         "            if (WindroidGame.keepOwnD3D8(dxvkWrapper)) dxwrapper += \";d3d8to9\";   // Windroid\n"),
    ])
    log("game settings: Windroid card (Special Settings, old game fixes, videos off, Windows version)")


# ----------------------------------------------------------------------------- Windroid's look
#   - the app always reads left-to-right (☰ and the side menu on the left, even in Arabic)
#   - the bottom bar never comes back
#   - Games: no Stores/Recent/Favorites row, no view/search/rotate icons - only + ;
#     games side by side like Windroid (icon, name, computer, ▶ and ⋮)
#   - Computers: Windroid's rows (screen icon, name, ▶ and ⋮ with Edit/Duplicate/Remove/Storage)
#   - a big Save button in the computer's settings and in the game's settings
WINDROID_GAME_CARD = r"""

// Windroid X - a game like in Windroid: icon, name, computer, ▶ and ⋮
@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun WindroidGameCard(item: LibraryItem, cb: LibraryCallbacks) {
    val line = Color(0xFF5A6B7D)
    Surface(
        modifier = Modifier.fillMaxWidth().combinedClickable(
            onClick = { cb.onOpen(item.shortcutPath) },
            onLongClick = { cb.onAction(item.shortcutPath, LibraryComposeHost.ACTION_SETTINGS) }
        ),
        shape = RoundedCornerShape(4.dp),
        color = Color.Black,
        border = BorderStroke(1.dp, Color(0xFF3A4048))
    ) {
        Column(
            Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 14.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            ArtworkCompat(userArtworkPath(item) ?: item.iconPath ?: item.coverPath, item.fallbackIcon, Modifier.size(64.dp))
            Spacer(Modifier.height(10.dp))
            Text(item.name, color = Color(0xFF8C9DB2), fontWeight = FontWeight.SemiBold, fontSize = 17.sp,
                maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
            Text(item.containerName, color = Color(0xFFC5CDD6), fontSize = 15.sp,
                maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Surface(
                    onClick = { cb.onRun(item.shortcutPath) },
                    modifier = Modifier.size(width = 52.dp, height = 40.dp),
                    shape = RoundedCornerShape(4.dp), color = Color.Black, border = BorderStroke(1.5.dp, line)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(Icons.Outlined.PlayArrow, uiStr(R.string.play), tint = Color(0xFF6E8094), modifier = Modifier.size(30.dp))
                    }
                }
                Surface(
                    modifier = Modifier.size(width = 52.dp, height = 40.dp),
                    shape = RoundedCornerShape(4.dp), color = Color.Black, border = BorderStroke(1.5.dp, line)
                ) {
                    Box(contentAlignment = Alignment.Center) { WindroidGameMenu(item, cb) }
                }
            }
        }
    }
}
// Windroid X - the game's ⋮ : a short list like in Windroid
@Composable
private fun WindroidGameMenu(item: LibraryItem, cb: LibraryCallbacks) {
    var open by remember { mutableStateOf(false) }
    Box {
        IconButton(onClick = { open = true }) {
            Icon(Icons.Outlined.MoreVert, uiStr(R.string.ui_more_options), tint = Color(0xFF6E8094))
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            WindroidGameMenuItem("Settings", Icons.Outlined.Settings) { open = false; cb.onAction(item.shortcutPath, LibraryComposeHost.ACTION_SETTINGS) }
            WindroidGameMenuItem("Copy", Icons.Outlined.ContentCopy) { open = false; cb.onAction(item.shortcutPath, LibraryComposeHost.ACTION_CLONE) }
            WindroidGameMenuItem("Remove", Icons.Outlined.DeleteOutline) { open = false; cb.onAction(item.shortcutPath, LibraryComposeHost.ACTION_REMOVE) }
        }
    }
}

@Composable
private fun WindroidGameMenuItem(label: String, icon: ImageVector, onClick: () -> Unit) {
    DropdownMenuItem(
        text = { Text(label, fontSize = 17.sp) },
        leadingIcon = { Icon(icon, null, tint = Color(0xFF3D5AFE)) },
        onClick = onClick
    )
}
"""

WINDROID_CONTAINER_ROW_KT = r"""package com.winlator.cmod.ui.containers

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Storage
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.winlator.cmod.R

private val WINDROID_LINE = Color(0xFF5A6B7D)
private val WINDROID_ICON = Color(0xFF6E8094)

// Windroid X - a computer like in Windroid: screen icon, name, ▶ and ⋮
@Composable
internal fun WindroidContainerRow(container: ContainerUiModel, callbacks: ContainersCallbacks) {
    var menu by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(painterResource(R.drawable.windroid_nav_computers), null, tint = WINDROID_LINE, modifier = Modifier.size(52.dp))
            Spacer(Modifier.width(18.dp))
            Text(container.name, Modifier.weight(1f), color = Color.White, fontSize = 20.sp,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
            WindroidBoxButton({ callbacks.onRun(container.id) }) {
                Icon(Icons.Outlined.PlayArrow, null, tint = WINDROID_ICON, modifier = Modifier.size(32.dp))
            }
            Spacer(Modifier.width(8.dp))
            Box {
                WindroidBoxButton({ menu = true }) {
                    Icon(Icons.Outlined.MoreVert, null, tint = WINDROID_ICON, modifier = Modifier.size(28.dp))
                }
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    WindroidMenuItem("Edit", Icons.Outlined.Edit) { menu = false; callbacks.onEdit(container.id) }
                    WindroidMenuItem("Duplicate", Icons.Outlined.ContentCopy) { menu = false; callbacks.onDuplicate(container.id) }
                    WindroidMenuItem("Remove", Icons.Outlined.DeleteOutline) { menu = false; callbacks.onRemove(container.id) }
                    WindroidMenuItem("Storage", Icons.Outlined.Storage) { menu = false; callbacks.onStorage(container.id) }
                }
            }
        }
        HorizontalDivider(color = Color(0xFF3A4048))
    }
}

@Composable
private fun WindroidMenuItem(label: String, icon: ImageVector, onClick: () -> Unit) {
    DropdownMenuItem(
        text = { Text(label, fontSize = 17.sp) },
        leadingIcon = { Icon(icon, null, tint = Color(0xFF3D5AFE)) },
        onClick = onClick
    )
}

@Composable
private fun WindroidBoxButton(onClick: () -> Unit, content: @Composable () -> Unit) {
    Surface(
        onClick = onClick,
        modifier = Modifier.size(width = 56.dp, height = 46.dp),
        shape = RoundedCornerShape(4.dp),
        color = Color.Black,
        border = BorderStroke(1.5.dp, WINDROID_LINE)
    ) {
        Box(contentAlignment = Alignment.Center) { content() }
    }
}
"""

SAVE_BUTTON_CONTAINER = """        bottomBar = {
            if (editing != null) {
                Surface(
                    modifier = Modifier.navigationBarsPadding(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    Button(
                        onClick = {
                            editing?.let { runCatching { saveExisting(it) } }
                            Toast.makeText(context, "Saved \\u2713", Toast.LENGTH_SHORT).show()
                            onBack()
                        },
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 10.dp).height(50.dp),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Text("Save", fontWeight = FontWeight.SemiBold)
                    }
                }
            }
            if (editing == null) {"""

SAVE_BUTTON_GAME = """            )
        },
        bottomBar = {
            Surface(
                modifier = Modifier.navigationBarsPadding(),
                color = MaterialTheme.colorScheme.background
            ) {
                Button(
                    onClick = {
                        shortcut.saveData()
                        Toast.makeText(context, "Saved \\u2713", Toast.LENGTH_SHORT).show()
                        closeEditor()
                    },
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 10.dp).heightIn(min = 50.dp),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Text("Save", fontWeight = FontWeight.SemiBold)
                }
            }
        }
    ) { padding ->"""


def _add_imports(path, imports):
    text = read(path)
    missing = [i for i in imports if ("\n" + i + "\n") not in text]
    if missing:
        first = text.index("\nimport ")
        text = text[:first] + "\n" + "\n".join(missing) + text[first:]
        write(path, text)


def patch_look(root):
    main = os.path.join(root, "app", "src", "main")
    java = os.path.join(main, "java", "com", "winlator", "cmod")
    # left-to-right everywhere
    edit(os.path.join(main, "AndroidManifest.xml"), [
        ('android:supportsRtl="true"', 'android:supportsRtl="false"'),
    ])
    # the bottom bar stays hidden
    edit(os.path.join(java, "ui", "WinZBottomNavigationView.kt"), [
        ("        if (topLevel && visibility != View.VISIBLE) visibility = View.VISIBLE",
         "        if (topLevel && visibility != View.GONE) visibility = View.GONE   // Windroid: no bottom bar"),
    ])
    # Games: only + on the top bar
    edit(os.path.join(java, "ShortcutsFragment.java"), [
        ("        moreItem.setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);\n",
         "        moreItem.setShowAsAction(MenuItem.SHOW_AS_ACTION_ALWAYS);\n"
         "        viewItem.setVisible(false);     // Windroid: only + on the bar\n"
         "        searchItem.setVisible(false);\n"
         "        moreItem.setVisible(false);\n"),
    ])
    lib = os.path.join(java, "ui", "library", "BitmapComposeCompat.kt")
    edit(lib, [
        ("        val source = filterLibraryStores(filterLibraryItems(items, filter), storeMask)\n",
         "        val source = items   // Windroid: every game, no filters\n"),
        ("    if (landscape && visible.isNotEmpty() && !grid) {",
         "    if (false && landscape && visible.isNotEmpty() && !grid) {"),
        ("        LibraryFilters(filter, { filterName = it.name }, storeMask, changeStores)\n        if (visible.isEmpty()) {",
         "        Spacer(Modifier.height(10.dp))\n        if (visible.isEmpty()) {"),
        ("                columns = GridCells.Adaptive(if (grid) 172.dp else 360.dp),",
         "                columns = GridCells.Adaptive(160.dp),"),
        ("                    if (grid) CoverArtworkCard(item, cb) else CompactArtworkCard(item, cb)",
         "                    WindroidGameCard(item, cb)"),
    ])
    write(lib, read(lib) + WINDROID_GAME_CARD)
    _add_imports(lib, ["import androidx.compose.ui.unit.sp", "import androidx.compose.ui.text.style.TextAlign",
                       "import androidx.compose.material3.DropdownMenu", "import androidx.compose.material3.DropdownMenuItem",
                       "import androidx.compose.material.icons.outlined.Settings",
                       "import androidx.compose.material.icons.outlined.ContentCopy",
                       "import androidx.compose.material.icons.outlined.DeleteOutline"])
    # Computers: Windroid's rows
    write(os.path.join(java, "ui", "containers", "WindroidContainerRow.kt"), WINDROID_CONTAINER_ROW_KT)
    edit(os.path.join(java, "ui", "containers", "ContainersComposeHost.kt"), [
        ("ContainerCard(container, callbacks, compact = true)", "WindroidContainerRow(container, callbacks)"),
        ("ContainerCard(container, callbacks, compact = false)", "WindroidContainerRow(container, callbacks)"),
        ("                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 14.dp),\n"
         "                verticalArrangement = Arrangement.spacedBy(10.dp)",
         "                contentPadding = PaddingValues(0.dp),\n"
         "                verticalArrangement = Arrangement.spacedBy(0.dp)"),
    ])
    # Save buttons
    edit(os.path.join(java, "ui", "container", "ContainerEditorV2.kt"), [
        ("        bottomBar = {\n            if (editing == null) {", SAVE_BUTTON_CONTAINER),
    ])
    game = os.path.join(java, "ui", "shortcut", "ShortcutEditorV2.kt")
    edit(game, [
        ("            )\n        }\n    ) { padding ->", SAVE_BUTTON_GAME),
    ])
    _add_imports(game, ["import androidx.compose.foundation.layout.navigationBarsPadding"])
    log("look: left-to-right, no bottom bar, Windroid games grid and computer rows, Save buttons")


# ----------------------------------------------------------------------------- Debug Logs like Windroid 1
# ☰ -> Debug Logs: one line per run (date, game, number of errors) + Delete All.
# A run opens as a report: SUMMARY, HINTS (what to change), IMPORTANT ERRORS and the end of
# the log, with Share / Delete / Copy.
# Settings (gear) -> the last card "Debug Logs": one blue button turns on every log
# (Wine debug + Winlator + Box64). The app also writes its own crash ("closes by itself")
# into the same folder, so even a crash before the game starts can be read.
WINDROID_X_BUILD = 26
WINDROID_LOGS_JAVA = r"""package com.winlator.cmod;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.PrintWriter;
import java.io.RandomAccessFile;
import java.io.StringWriter;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.LinkedHashSet;
import java.util.Locale;

//  Windroid X - Debug Logs (the Windroid 1 way)
public final class WindroidLogs {
    public static final String BUILD = "build " + 26;
    private static final int THEME = android.R.style.Theme_DeviceDefault_Dialog_Alert;
    private static final SimpleDateFormat TIME = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.ENGLISH);

    private WindroidLogs() {}

    public static File logsDir() {
        return new File(SettingsFragment.DEFAULT_WINLATOR_PATH, "logs");
    }

    // ------------------------------------------------------------- the app's own crashes
    public static void installCrashLog() {
        final Thread.UncaughtExceptionHandler previous = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            try {
                File dir = logsDir();
                dir.mkdirs();
                StringWriter trace = new StringWriter();
                error.printStackTrace(new PrintWriter(trace));
                String name = "windroid_crash_" + new SimpleDateFormat("yyyy-MM-dd_HH-mm-ss", Locale.ENGLISH).format(new Date()) + ".txt";
                try (FileOutputStream out = new FileOutputStream(new File(dir, name))) {
                    out.write(("FATAL: Windroid X " + BUILD + " closed by itself (thread " + thread.getName() + ")\n\n" + trace).getBytes("UTF-8"));
                }
            }
            catch (Throwable ignored) {}
            if (previous != null) previous.uncaughtException(thread, error);
        });
    }

    // ------------------------------------------------------------- reading a log
    private static String readEnd(File file, int max) {
        try (RandomAccessFile raf = new RandomAccessFile(file, "r")) {
            long size = raf.length();
            long start = Math.max(0, size - max);
            byte[] data = new byte[(int)(size - start)];
            raf.seek(start);
            raf.readFully(data);
            return new String(data, "UTF-8");
        }
        catch (Exception e) {
            return "";
        }
    }

    // lines every run has, that say nothing about the game
    private static final String[] NOISE = {"gralloc", "graphicbufferallocator", "ahardwarebuffer", "blastbufferqueue",
        "avc:  denied", "avc: denied", "_r_debug not found", "machine-id", "winehid", "winebth", "nsi:poll_events",
        "start_rpcss", "wined3d_dll_init setting", "a resource failed to call close", "invalid gpu override",
        "forcing serialization", "crash_dump64", "crash_mini_dump", "aee_aed", "tombstone",
        "program break not found", "pthread_kill not found", "lscpu", "x connection to :0 broken",
        "fillblock", "avc:  granted", "avc: granted", "gnutls_ecdh_compute_key", "start_tabtip_process"};

    private static boolean isNoise(String line) {
        String l = line.toLowerCase(Locale.ENGLISH);
        for (String n : NOISE) if (l.contains(n)) return true;
        return false;
    }

    private static boolean isError(String line) {
        if (isNoise(line)) return false;
        String l = line.toLowerCase(Locale.ENGLISH);
        if (l.contains("windroid: directx files") || l.contains("windroid: winedlloverrides")) return true;
        if (l.contains("loaddll") && (l.contains("d3d") || l.contains("ddraw") || l.contains("dxgi") || l.contains("opengl32"))) return true;
        // DXVK's own words about the phone's GPU (PES 2021: which DirectX 11 level the GPU can give)
        if (l.contains("feature level") || l.contains("featurelevel") || l.contains("d3d11coreCreateDevice".toLowerCase(Locale.ENGLISH))
            || l.contains("dxvk:") || l.contains("unsupported") || l.contains("geometryshader") || l.contains("tessellation")
            || l.contains("faileddevice") || l.contains("windroid: faster loading")) return true;
        return l.contains("err:") || l.contains("exception") || l.contains("fatal") || l.contains("crash")
            || l.contains("failed") || l.contains("not found") || l.contains("page fault") || l.contains("segfault")
            || l.contains("signal 11") || l.contains("sigsegv") || l.contains("vk_error")
            || l.contains(" f debug ") || l.contains("backtrace") || l.contains("cause:");
    }

    private static int countErrors(String text) {
        int n = 0;
        for (String line : text.split("\n")) if (isError(line)) n++;
        return n;
    }

    private static String gameName(File file) {
        String n = file.getName().replace(".txt", "").replace(".log", "");
        int cut = n.lastIndexOf('_');
        if (cut > 0) cut = n.lastIndexOf('_', cut - 1);
        return cut > 0 ? n.substring(0, cut) : n;
    }

    // ------------------------------------------------------------- the list
    public static void show(Activity activity) {
        File[] files = logsDir().listFiles((d, name) -> name.endsWith(".txt") || name.endsWith(".log"));
        if (files == null || files.length == 0) {
            new AlertDialog.Builder(activity, THEME)
                .setTitle("Debug Logs")
                .setMessage("No logs yet.\n\nSettings (gear) \u2192 the last card \"Debug Logs\" \u2192 ON, run the game, then come back here.")
                .setPositiveButton(android.R.string.ok, null)
                .show();
            return;
        }
        Arrays.sort(files, (a, b) -> Long.compare(b.lastModified(), a.lastModified()));
        int count = Math.min(files.length, 40);
        String[] rows = new String[count];
        for (int i = 0; i < count; i++) {
            File f = files[i];
            String text = readEnd(f, 400000);
            String what = f.length() == 0 ? "empty" : countErrors(text) + " errors";
            rows[i] = TIME.format(new Date(f.lastModified())) + "\n" + gameName(f) + "  (" + what + ")";
        }
        new AlertDialog.Builder(activity, THEME)
            .setTitle("Debug Logs")
            .setItems(rows, (d, which) -> showReport(activity, files[which]))
            .setNeutralButton("Delete All", (d, w) -> {
                for (File f : files) f.delete();
                Toast.makeText(activity, "All logs deleted", Toast.LENGTH_SHORT).show();
            })
            .setPositiveButton(android.R.string.ok, null)
            .show();
    }

    // ------------------------------------------------------------- one report
    private static String report(File file) {
        String text = readEnd(file, 2000000);
        StringBuilder out = new StringBuilder();
        out.append("Windroid X ").append(BUILD).append("\n");
        out.append("File: ").append(file.getName()).append("\n");
        out.append("Time: ").append(TIME.format(new Date(file.lastModified()))).append("\n\n");
        if (text.trim().isEmpty()) {
            out.append("The log is EMPTY: the game closed before Wine wrote anything.\n\n")
               .append("1) Settings (gear) \u2192 last card \"Debug Logs\" \u2192 ON\n")
               .append("2) Run the game again\n")
               .append("3) Come back here. If the app itself closed, look for a file named windroid_crash_...\n");
            return out.toString();
        }
        String[] lines = text.split("\n");
        int wineErr = 0, fixme = 0, box64 = 0, fex = 0, graphics = 0, audio = 0, missing = 0, crashes = 0;
        LinkedHashSet<String> important = new LinkedHashSet<>();
        for (String line : lines) {
            String l = line.toLowerCase(Locale.ENGLISH);
            if (l.contains("err:")) wineErr++;
            if (l.contains("fixme:")) fixme++;
            if (l.contains("box64")) box64++;
            if (l.contains("fex")) fex++;
            if (l.contains("d3d") || l.contains("ddraw") || l.contains("dxvk") || l.contains("vulkan") || l.contains("vk_") || l.contains("opengl") || l.contains("wined3d")) graphics++;
            if (l.contains("dsound") || l.contains("xaudio") || l.contains("pulse") || l.contains("alsa") || l.contains("winmm")) audio++;
            if (!isNoise(line) && (l.contains(".dll") && l.contains("not found") || l.contains("library") && l.contains("missing"))) missing++;
            if (l.contains("unhandled exception") || l.contains("page fault") || l.contains("fatal") || l.contains("sigsegv") || l.contains("signal 11")) crashes++;
            if (isError(line) && important.size() < 80) important.add(line.replaceAll("^[0-9a-f]{4}:", "").trim());
        }
        out.append("=========== SUMMARY ===========\n");
        out.append("Lines: ").append(lines.length).append("\n");
        out.append("Crashes: ").append(crashes).append("\n");
        out.append("Wine errors (err:): ").append(wineErr).append("\n");
        out.append("Missing files / DLLs: ").append(missing).append("\n");
        out.append("Graphics (DirectX / Vulkan / OpenGL): ").append(graphics).append("\n");
        out.append("Audio: ").append(audio).append("\n");
        out.append("Box64 lines: ").append(box64).append("   FEX lines: ").append(fex).append("\n");
        out.append("Not done yet in Wine (fixme, usually harmless): ").append(fixme).append("\n\n");

        String all = text.toLowerCase(Locale.ENGLISH);
        StringBuilder hints = new StringBuilder();
        if (all.contains("libgles_mali") && (all.contains("sigsegv") || all.contains("signal 11")))
            hints.append("\u2192 The phone's OpenGL driver (Mali) crashed the app. Don't draw with OpenGL: DX Wrapper = DXVK (+ DDraw Wrapper cnc-ddraw for old games), and in the game menu Renderer = Vulkan instead of EGL.\n");
        if (all.contains("wg_init_gstreamer: failed to create opengl context"))
            hints.append("\u2192 The game's videos wanted OpenGL. Special Settings \u2192 Game videos off (GTA Vice City: the \u26A1 button does it).\n");
        if (all.contains("vkqueuesubmit2"))
            hints.append("\u2192 The GPU refused vkQueueSubmit2 (DXVK 2 / d8vk). On Mali use DXVK 1.10.3 (GTA Vice City: the \u26A1 button in the game's settings).\n");
        if (all.contains("failed to get a gl context") || all.contains("failed to find a suitable pixel format"))
            hints.append("\u2192 WineD3D could not open OpenGL on this phone, so the game had no picture and closed. DX Wrapper = DXVK (DirectX 8 games like GTA Vice City: a DXVK version with d3d8 / d8vk).\n");
        if (all.contains("glsl 3.30 is not supported") || all.contains("using the opengl renderer"))
            hints.append("\u2192 Wine is drawing with OpenGL (WineD3D). On Mali that is weak: DX Wrapper = DXVK.\n");
        if (file.getName().startsWith("windroid_crash"))
            hints.append("\u2192 The app itself closed. Send this file to Claude: the error is in Windroid X, not in the game.\n");
        if (all.contains("c0000005") || all.contains("page fault"))
            hints.append("\u2192 The game read memory that isn't there (c0000005). Try: 32-bit emulator WOWBox64 \u2194 FEXCore, DX Wrapper DXVK \u2194 WineD3D, Windows XP, Old game fixes.\n");
        if (all.contains("ddraw"))
            hints.append("\u2192 DirectDraw game: DX Wrapper = DXVK, then DDraw Wrapper = cnc-ddraw.\n");
        if (all.contains("vk_error") || all.contains("vkcreatedevice") || all.contains("vkcreateinstance"))
            hints.append("\u2192 Vulkan could not start: try another Graphics Driver, or DX Wrapper WineD3D.\n");
        if (all.contains("d3d8") || all.contains("d3d9") && all.contains("err:"))
            hints.append("\u2192 DirectX 8/9 errors: try DX Wrapper WineD3D instead of DXVK (or the other way).\n");
        if (all.contains(".dll") && all.contains("not found"))
            hints.append("\u2192 A DLL is missing: check Windows components in the game's settings, or the game's own folder.\n");
        if (all.contains("out of memory") || all.contains("cannot allocate") || all.contains("enomem"))
            hints.append("\u2192 Out of memory: close other apps, lower the screen size.\n");
        if (all.contains("dsound") && all.contains("err:") || all.contains("xaudio") && all.contains("err:"))
            hints.append("\u2192 Sound errors: try another audio driver in the game's settings.\n");
        if (hints.length() == 0) hints.append("\u2192 Nothing known. Send this report to Claude.\n");
        out.append("============ HINTS ============\n").append(hints).append("\n");

        out.append("====== IMPORTANT ERRORS ======\n");
        if (important.isEmpty()) out.append("(none)\n");
        for (String line : important) out.append("\u2022 ").append(line).append("\n");
        out.append("\n===== THE END OF THE LOG =====\n");
        int from = Math.max(0, lines.length - 120);
        for (int i = from; i < lines.length; i++) out.append(lines[i]).append("\n");
        return out.toString();
    }

    private static void showReport(Activity activity, File file) {
        final String content = report(file);
        TextView view = new TextView(activity);
        view.setText(content);
        view.setTextSize(12);
        view.setTextColor(0xFFFFFFFF);
        view.setTextIsSelectable(true);
        view.setTypeface(android.graphics.Typeface.MONOSPACE);
        int pad = (int)(12 * activity.getResources().getDisplayMetrics().density);
        view.setPadding(pad, pad, pad, pad);
        ScrollView scroll = new ScrollView(activity);
        scroll.addView(view);
        AlertDialog dialog = new AlertDialog.Builder(activity, THEME)
            .setTitle("Debug Logs")
            .setView(scroll)
            .setNeutralButton("Share", (d, w) -> {
                Intent send = new Intent(Intent.ACTION_SEND);
                send.setType("text/plain");
                send.putExtra(Intent.EXTRA_SUBJECT, file.getName());
                send.putExtra(Intent.EXTRA_TEXT, content.length() > 90000 ? content.substring(0, 90000) : content);
                activity.startActivity(Intent.createChooser(send, "Share the log"));
            })
            .setNegativeButton("Delete", (d, w) -> {
                file.delete();
                Toast.makeText(activity, "Deleted", Toast.LENGTH_SHORT).show();
            })
            .setPositiveButton("Copy", (d, w) -> {
                ClipboardManager clipboard = (ClipboardManager)activity.getSystemService(Context.CLIPBOARD_SERVICE);
                clipboard.setPrimaryClip(ClipData.newPlainText(file.getName(), content.length() > 200000 ? content.substring(0, 200000) : content));
                Toast.makeText(activity, "Copied - paste it in the chat", Toast.LENGTH_SHORT).show();
            })
            .create();
        dialog.show();
        if (dialog.getWindow() != null)
            dialog.getWindow().setLayout(android.view.ViewGroup.LayoutParams.MATCH_PARENT, android.view.ViewGroup.LayoutParams.MATCH_PARENT);
    }
}
"""

WINDROID_DEBUG_CARD_KT = r"""package com.winlator.cmod.ui.settings

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

// Windroid X - the last card of Settings: one button for every log
@Composable
internal fun WindroidDebugCard(on: Boolean, onChange: (Boolean) -> Unit) {
    Surface(
        modifier = Modifier.fillMaxWidth().padding(top = 16.dp),
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surfaceVariant
    ) {
        Column(Modifier.fillMaxWidth().padding(16.dp)) {
            Text("Debug Logs", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Text("Saves what happens in every game. Read it from \u2630 \u2192 Debug Logs. Turn it off when you are done: it slows games a little.",
                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(10.dp))
            Button(
                onClick = { onChange(!on) },
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (on) Color(0xFF2962FF) else Color(0xFF5F6368),
                    contentColor = Color.White
                )
            ) {
                Text(if (on) "\uD83D\uDD35  Debug Logs: ON" else "\u26AA  Debug Logs: OFF", fontWeight = FontWeight.SemiBold)
            }
        }
    }
}
"""


def patch_logs(root):
    java = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod")
    write(os.path.join(java, "WindroidLogs.java"), WINDROID_LOGS_JAVA)
    write(os.path.join(java, "ui", "settings", "WindroidDebugCard.kt"), WINDROID_DEBUG_CARD_KT)
    edit(os.path.join(java, "WinlatorApplication.java"), [
        ("        super.onCreate();\n",
         "        super.onCreate();\n        WindroidLogs.installCrashLog();   // Windroid: the app's own crashes go to Debug Logs\n"),
    ])
    edit(os.path.join(java, "ui", "settings", "SettingsComposeHost.kt"), [
        ("            item(\"about\") {\n"
         "                NavigationRow(Icons.Outlined.Info, uiStr(R.string.about), null) { activity?.showAboutDialog() }\n"
         "            }\n",
         "            item(\"about\") {\n"
         "                NavigationRow(Icons.Outlined.Info, uiStr(R.string.about), null) { activity?.showAboutDialog() }\n"
         "            }\n"
         "            item(\"windroid-debug\") {\n"
         "                WindroidDebugCard(model.wineDebug && model.winlatorLogs && model.box64Logs) { on ->\n"
         "                    callbacks.onBooleanChanged(\"enable_wine_debug\", on)\n"
         "                    callbacks.onBooleanChanged(\"enable_winlator_logs\", on)\n"
         "                    callbacks.onBooleanChanged(\"enable_box64_logs\", on)\n"
         "                }\n"
         "            }\n"),
    ])
    log(f"Debug Logs: Windroid 1 style report (Share / Delete / Copy), crash log, Settings card - build {WINDROID_X_BUILD}")


# ----------------------------------------------------------------------------- safe gamepads
# A gamepad file with an element or shape this app does not know (made in Windroid 1 or
# another Winlator) used to close the app ("No enum constant ...RADIAL_MENU"). Such an
# element is now skipped and the rest of the gamepad is shown.
def patch_safe_profiles(root):
    path = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod", "inputcontrols", "ControlsProfile.java")
    edit(path, [
        ("                JSONObject elementJSONObject = elementsJSONArray.getJSONObject(i);\n"
         "                ControlElement element = new ControlElement(inputControlsView);\n",
         "                JSONObject elementJSONObject = elementsJSONArray.getJSONObject(i);\n"
         "                if (!windroidKnown(ControlElement.Type.values(), elementJSONObject.optString(\"type\"))\n"
         "                        || !windroidKnown(ControlElement.Shape.values(), elementJSONObject.optString(\"shape\"))) continue;   // Windroid: skip, don't crash\n"
         "                ControlElement element = new ControlElement(inputControlsView);\n"),
        ("    public void loadElements(InputControlsView inputControlsView) {\n",
         "    private static boolean windroidKnown(Enum<?>[] values, String name) {\n"
         "        for (Enum<?> v : values) if (v.name().equals(name)) return true;\n"
         "        return false;\n"
         "    }\n\n"
         "    public void loadElements(InputControlsView inputControlsView) {\n"),
        ("                if (elementJSONObject.has(\"range\")) element.setRange(ControlElement.Range.valueOf(elementJSONObject.getString(\"range\")));",
         "                if (elementJSONObject.has(\"range\") && windroidKnown(ControlElement.Range.values(), elementJSONObject.getString(\"range\")))\n"
         "                    element.setRange(ControlElement.Range.valueOf(elementJSONObject.getString(\"range\")));"),
    ])
    log("gamepads: unknown elements (like Windroid 1's RADIAL_MENU) are skipped instead of closing the app")


# ----------------------------------------------------------------------------- gamepads that show up again
# Why no gamepad showed on any game: Ludashi's in-game list leaves out "Template" gamepads but
# the code that shows the chosen one counted them, so it showed the wrong one (often the empty
# Template) or none. Now both use the same list.
# New: Settings -> "Controls by game name" (blue button, ON by default): the game opens with the
# gamepad that has its name. A gamepad chosen for the game is used when no name matches.
WINDROID_CONTROLS_CARD_KT = r"""package com.winlator.cmod.ui.settings

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.preference.PreferenceManager
import com.winlator.cmod.WindroidGame

// Windroid X - Settings card: each game opens with the gamepad that has its name
@Composable
internal fun WindroidControlsCard() {
    val prefs = PreferenceManager.getDefaultSharedPreferences(LocalContext.current)
    var on by remember { mutableStateOf(prefs.getBoolean(WindroidGame.PREF_AUTO_CONTROLS, true)) }
    Surface(
        modifier = Modifier.fillMaxWidth().padding(top = 16.dp),
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surfaceVariant
    ) {
        Column(Modifier.fillMaxWidth().padding(16.dp)) {
            Text("Controls", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Text("Every game opens with the gamepad that has its name: Road Rash, Tarzan, GTA Vice City... Make a gamepad in Input Controls and give it the game's name.",
                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(10.dp))
            Button(
                onClick = { on = !on; prefs.edit().putBoolean(WindroidGame.PREF_AUTO_CONTROLS, on).apply() },
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (on) Color(0xFF2962FF) else Color(0xFF5F6368),
                    contentColor = Color.White
                )
            ) {
                Text(if (on) "\uD83D\uDD35  Controls by game name: ON" else "\u26AA  Controls by game name: OFF", fontWeight = FontWeight.SemiBold)
            }
        }
    }
}
"""


def patch_controls_show(root):
    java = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod")
    write(os.path.join(java, "ui", "settings", "WindroidControlsCard.kt"), WINDROID_CONTROLS_CARD_KT)
    edit(os.path.join(java, "ui", "settings", "SettingsComposeHost.kt"), [
        ("            item(\"windroid-debug\") {\n",
         "            item(\"windroid-controls\") { WindroidControlsCard() }\n"
         "            item(\"windroid-debug\") {\n"),
    ])
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        # the in-game list and the code that shows its choice use the same list
        ("            int position = spInputControlsProfile.getSelectedItemPosition();\n"
         "            ArrayList<ControlsProfile> profiles = inputControlsManager.getProfiles();\n",
         "            int position = spInputControlsProfile.getSelectedItemPosition();\n"
         "            ArrayList<ControlsProfile> profiles = inputControlsManager.getProfiles(true);   // Windroid: same list as the drop-down\n"),
        # at start: gamepad by the game's name, else the one saved for the game
        ("            String controlsProfile = shortcut.getExtra(\"controlsProfile\");\n"
         "            if (!controlsProfile.isEmpty()) {\n"
         "                ControlsProfile profile = inputControlsManager.getProfile(Integer.parseInt(controlsProfile));\n"
         "                if (profile != null)\n"
         "                    showInputControls(profile);\n"
         "            }\n",
         "            String controlsProfile = shortcut.getExtra(\"controlsProfile\");\n"
         "            ControlsProfile windroidAuto = WindroidGame.autoProfile(this, shortcut, inputControlsManager.getProfiles(true));\n"
         "            if (windroidAuto != null) {   // Windroid: the gamepad with the game's name\n"
         "                inputControlsView.setShowTouchscreenControls(true);\n"
         "                showInputControls(windroidAuto);\n"
         "            }\n"
         "            else if (!controlsProfile.isEmpty()) {\n"
         "                ControlsProfile profile = null;\n"
         "                try { profile = inputControlsManager.getProfile(Integer.parseInt(controlsProfile)); } catch (NumberFormatException ignored) {}\n"
         "                if (profile != null) {\n"
         "                    inputControlsView.setShowTouchscreenControls(true);\n"
         "                    showInputControls(profile);\n"
         "                }\n"
         "            }\n"),
        # don't let the "no gamepad for this game" default hide a gamepad that is already shown
        ("            if (controlsProfile.isEmpty()) {\n\n"
         "                simulateConfirmInputControlsDialog();\n"
         "            }\n",
         "            if (controlsProfile.isEmpty() && inputControlsView.getVisibility() != View.VISIBLE) {\n\n"
         "                simulateConfirmInputControlsDialog();\n"
         "            }\n"),
    ])
    log("gamepads: shown again (same list everywhere), Settings card 'Controls by game name'")


# ----------------------------------------------------------------------------- launch screen
# While a game / computer starts: black screen, a green box on top with the game's name and
# "Starting...", and a green bar at the bottom that runs until the game is on screen.
# (No picture from the internet any more.)
LAUNCH_LOOK_JAVA = """
    // Windroid X: the launch screen - green on black
    private void windroidLaunchLook() {
        if (dialog == null) return;
        float dp = activity.getResources().getDisplayMetrics().density;
        int green = 0xFF00E676;
        View root = dialog.findViewById(R.id.PreloaderRoot);
        root.setBackgroundColor(0xFF000000);
        dialog.findViewById(R.id.LaunchArtwork).setVisibility(View.GONE);
        dialog.findViewById(R.id.LaunchScrim).setVisibility(View.GONE);
        View info = dialog.findViewById(R.id.LaunchInfo);
        android.widget.FrameLayout.LayoutParams lp = new android.widget.FrameLayout.LayoutParams(
            android.widget.FrameLayout.LayoutParams.WRAP_CONTENT, android.widget.FrameLayout.LayoutParams.WRAP_CONTENT,
            android.view.Gravity.TOP | android.view.Gravity.CENTER_HORIZONTAL);
        lp.topMargin = (int)(36 * dp);
        info.setLayoutParams(lp);
        android.graphics.drawable.GradientDrawable box = new android.graphics.drawable.GradientDrawable();
        box.setColor(0xFF000000);
        box.setStroke((int)(2 * dp), green);
        box.setCornerRadius(10 * dp);
        info.setBackground(box);
        info.setPadding((int)(28 * dp), (int)(14 * dp), (int)(28 * dp), (int)(14 * dp));
        TextView title = dialog.findViewById(R.id.LaunchTitle);
        TextView status = dialog.findViewById(R.id.LaunchStatus);
        title.setTextColor(green);
        title.setGravity(android.view.Gravity.CENTER);
        status.setTextColor(green);
        status.setText("Starting...");
        LinearProgressIndicator bar = dialog.findViewById(R.id.LaunchProgress);
        bar.setIndicatorColor(green);
        bar.setTrackColor(0xFF0B3D1E);
        bar.setTrackThickness((int)(6 * dp));
    }
"""


def patch_launch_screen(root):
    path = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod", "core", "PreloaderDialog.java")
    edit(path, [
        ("        if (!hasUserArtwork && !hasBanner && banner != null) {\n"
         "            requestTheGamesDbBanner(launchTitleText, banner);\n"
         "        }\n",
         "        windroidLaunchLook();   // Windroid: green on black, no picture from the internet\n"),
        ("    private int withAlpha(int color, int alpha) {",
         LAUNCH_LOOK_JAVA.lstrip("\n") + "\n    private int withAlpha(int color, int alpha) {"),
    ])
    log("launch screen: green box with the game's name + green loading bar, on black")


# ----------------------------------------------------------------------------- Windroid's start / stop screen
# Starting a computer: black screen, a green box on top (top-right corner cut) with a spinning
# circle and "STARTING", and a green line across the whole bottom that fills until it is on.
# Closing: the same box with "SHUTDOWN" and no line. Games keep Ludashi's start screen.
WINDROID_BOOT_JAVA = r"""package com.winlator.cmod;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.app.Dialog;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

//  Windroid X - green on black start / stop screen
//  STARTING : a box on top (top-right corner cut, like the old phone screens) with a spinning
//             circle, and a green line across the whole bottom that fills until the computer is on
//  SHUTDOWN : the same box, no line
public final class WindroidBoot {
    private static final int GREEN = 0xFF00E676;
    private static final String TAG = "windroid-boot";

    private WindroidBoot() {}

    public static void cover(Activity activity, Dialog dialog, String text, boolean bar) {
        cover(activity, dialog, text, bar, null);
    }

    public static void cover(Activity activity, Dialog dialog, String text, boolean bar, String gameName) {
        if (dialog == null) return;
        View found = dialog.findViewById(R.id.PreloaderRoot);
        if (!(found instanceof ViewGroup)) return;
        ViewGroup root = (ViewGroup)found;
        View old = root.findViewWithTag(TAG);
        if (old != null) root.removeView(old);
        if (text == null) return;
        float dp = activity.getResources().getDisplayMetrics().density;

        FrameLayout screen = new FrameLayout(activity);
        screen.setTag(TAG);
        screen.setBackgroundColor(Color.BLACK);
        screen.setClickable(true);

        LinearLayout box = new LinearLayout(activity);
        box.setOrientation(LinearLayout.HORIZONTAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setBackground(new CutCornerBox(dp));
        box.setPadding((int)(34 * dp), (int)(22 * dp), (int)(40 * dp), (int)(22 * dp));

        if (bar) {
            View spin = new Spinner(activity, dp);
            LinearLayout.LayoutParams spinParams = new LinearLayout.LayoutParams((int)(44 * dp), (int)(44 * dp));
            spinParams.rightMargin = (int)(22 * dp);
            box.addView(spin, spinParams);
        }

        TextView title = new TextView(activity);
        title.setText(text);
        title.setTextColor(GREEN);
        title.setTextSize(26);
        title.setTypeface(Typeface.create("sans-serif-light", Typeface.NORMAL));
        title.setLetterSpacing(0.03f);
        if (gameName != null && !gameName.isEmpty()) {
            LinearLayout words = new LinearLayout(activity);
            words.setOrientation(LinearLayout.VERTICAL);
            words.addView(title);
            TextView name = new TextView(activity);
            name.setText(gameName);
            name.setTextColor(Color.WHITE);
            name.setTextSize(28);
            name.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            name.setMaxLines(1);
            name.setEllipsize(android.text.TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams nameParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            nameParams.topMargin = (int)(6 * dp);
            words.addView(name, nameParams);
            box.addView(words);
        }
        else box.addView(title);

        box.setMinimumWidth((int)(260 * dp));
        box.setMinimumHeight((int)(104 * dp));
        box.setGravity(Gravity.CENTER);
        screen.addView(box, new FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER));

        if (bar) {
            ProgressBar line = new ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
            line.setIndeterminate(false);
            line.setMax(1000);
            line.setProgressTintList(ColorStateList.valueOf(GREEN));
            line.setProgressBackgroundTintList(ColorStateList.valueOf(0xFF0B3D20));
            screen.addView(line, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, (int)(6 * dp), Gravity.BOTTOM));
            // the start has no real percent: the line runs fast at first and slows near the end
            ValueAnimator fill = ValueAnimator.ofInt(0, 950);
            fill.setDuration(25000);
            fill.setInterpolator(new DecelerateInterpolator(2f));
            fill.addUpdateListener(a -> line.setProgress((Integer)a.getAnimatedValue()));
            fill.start();
        }

        root.addView(screen, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    // a green arc that turns (the phone's own spinner was drawn as a small dot)
    private static final class Spinner extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.RectF oval = new android.graphics.RectF();
        private float angle;

        Spinner(android.content.Context context, float dp) {
            super(context);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(4 * dp);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setColor(GREEN);
            ValueAnimator turn = ValueAnimator.ofFloat(0, 360);
            turn.setDuration(1000);
            turn.setRepeatCount(ValueAnimator.INFINITE);
            turn.setInterpolator(new android.view.animation.LinearInterpolator());
            turn.addUpdateListener(a -> { angle = (Float)a.getAnimatedValue(); invalidate(); });
            turn.start();
        }

        @Override
        protected void onDraw(Canvas canvas) {
            float w = paint.getStrokeWidth();
            oval.set(w, w, getWidth() - w, getHeight() - w);
            paint.setAlpha(60);
            canvas.drawArc(oval, 0, 360, false, paint);
            paint.setAlpha(255);
            canvas.drawArc(oval, angle - 90, 100, false, paint);
        }
    }

    // a green frame: top-right corner cut off, the other three corners round
    private static final class CutCornerBox extends Drawable {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float dp;

        CutCornerBox(float dp) {
            this.dp = dp;
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(2.5f * dp);
            paint.setColor(GREEN);
        }

        @Override
        public void draw(Canvas canvas) {
            float l = getBounds().left + dp, t = getBounds().top + dp;
            float r = getBounds().right - dp, b = getBounds().bottom - dp;
            float cut = 16 * dp, round = 14 * dp;
            Path path = new Path();
            path.moveTo(l + round, t);
            path.lineTo(r - cut, t);
            path.lineTo(r, t + cut);
            path.lineTo(r, b - round);
            path.quadTo(r, b, r - round, b);
            path.lineTo(l + round, b);
            path.quadTo(l, b, l, b - round);
            path.lineTo(l, t + round);
            path.quadTo(l, t, l + round, t);
            path.close();
            canvas.drawPath(path, paint);
        }

        @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); }
        @Override public void setColorFilter(android.graphics.ColorFilter filter) { paint.setColorFilter(filter); }
        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
    }
}
"""


def patch_boot(root):
    java = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod")
    write(os.path.join(java, "WindroidBoot.java"), WINDROID_BOOT_JAVA)
    edit(os.path.join(java, "core", "PreloaderDialog.java"), [
        ("        dialog.setCancelable(textResId == R.string.starting_up && launchCancel != null);\n",
         "        String windroidGame = activity.getIntent().getStringExtra(\"shortcut_path\");   // Windroid: green start / stop screen\n"
         "        if (windroidGame != null) windroidGame = new java.io.File(windroidGame).getName().replaceAll(\"\\\\.desktop$\", \"\");\n"
         "        com.winlator.cmod.WindroidBoot.cover(activity, dialog,\n"
         "            textResId == R.string.starting_up ? (windroidGame == null ? \"Restarting...\" : \"Starting...\")\n"
         "                : textResId == R.string.shutdown ? \"Shutting down...\" : null,\n"
         "            textResId == R.string.starting_up, textResId == R.string.starting_up ? windroidGame : null);\n"
         "        dialog.setCancelable(textResId == R.string.starting_up && launchCancel != null);\n"),
    ])
    log("start screen: green box (one corner cut, three round, turning green arc) + full-width green line")



# ----------------------------------------------------------------------------- desktop look
# The Windroid desktop (from Windroid 1):
#   - default wallpaper: black / white curve / beige, the Windroid logo in the middle
#   - XP taskbar drawn by the app over Wine's own: blue bar, open programs, clock,
#     and Start = the Windroid logo square (it opens Wine's real Start menu)
TASKBAR_JAVA = r'''package com.winlator.cmod;

import android.app.Activity;

import com.winlator.cmod.R;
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

import com.winlator.cmod.container.Container;
import com.winlator.cmod.winhandler.OnGetProcessInfoListener;
import com.winlator.cmod.winhandler.ProcessInfo;
import com.winlator.cmod.winhandler.WinHandler;
import com.winlator.cmod.xserver.Pointer;
import com.winlator.cmod.xserver.XServer;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

// =====================================================================
//  Windroid X - XP taskbar (the Windroid / Win Linux Gaming look)
//  An Android bar drawn over Wine's own taskbar:
//    blue bar | open programs | clock | Start = the Windroid logo square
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
        // the power button (like the one in the side panel), not a red X
        android.widget.ImageView quit = new android.widget.ImageView(activity);
        quit.setImageResource(R.drawable.windroid_power);
        quit.setColorFilter(0xFFFF8A80);
        quit.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        quit.setPadding(dp(9, density), dp(6, density), dp(9, density), dp(6, density));
        GradientDrawable quitBg = new GradientDrawable();
        quitBg.setColor(0x33000000);
        quitBg.setCornerRadius(dp(6, density));
        quit.setBackground(quitBg);
        quit.setOnClickListener((v) -> {
            try {
                activity.getClass().getMethod("windroidQuickExit").invoke(activity);
            }
            catch (Throwable e) {
                activity.finish();
            }
        });
        LinearLayout.LayoutParams quitParams = new LinearLayout.LayoutParams(dp(42, density), LinearLayout.LayoutParams.MATCH_PARENT);
        quitParams.setMargins(dp(2, density), dp(3, density), dp(4, density), dp(3, density));
        bar.addView(quit, quitParams);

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

        // Start = the Windroid logo square, on the right
        android.widget.ImageView start = new android.widget.ImageView(activity);
        start.setImageResource(R.mipmap.ic_launcher);
        start.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        start.setAdjustViewBounds(true);
        start.setPadding(dp(3, density), dp(2, density), dp(3, density), dp(2, density));
        GradientDrawable startBg = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{0xff5b95ff, BLUE_BOTTOM});
        startBg.setStroke(Math.max(1, dp(1, density)), 0x99ffffff);
        start.setBackground(startBg);
        start.setOnClickListener((v) -> clickWineStart());
        bar.addView(start, new LinearLayout.LayoutParams(dp(40, density), LinearLayout.LayoutParams.MATCH_PARENT));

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


def _wallpaper(path):
    from PIL import Image, ImageDraw
    W, H, s = 1920, 1080, 2

    def bez(p0, p1, p2, p3, steps=240):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
            pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
        return pts

    big = Image.new("RGB", (W * s, H * s), (0, 0, 0))
    d = ImageDraw.Draw(big)

    def curve(dx):
        return [(x * W * s + dx * W * s, y * H * s) for x, y in bez((0.70, -0.02), (0.45, 0.35), (0.28, 0.65), (0.40, 1.02))]

    d.polygon(curve(0.0) + [(W * s, H * s), (W * s, 0)], fill=(255, 255, 255))
    d.polygon(curve(0.07) + [(W * s, H * s), (W * s, 0)], fill=(200, 190, 180))
    d.polygon(curve(0.082) + [(W * s, H * s), (W * s, 0)], fill=(140, 117, 86))
    img = big.resize((W, H), Image.LANCZOS)
    size = int(H * 0.5)
    logo = Image.open(os.path.join(HERE, "icon.png")).convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=int(size * 4 * 0.22), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    alpha = Image.composite(logo.getchannel("A"), Image.new("L", (size, size), 0), mask)
    logo.putalpha(alpha)
    img.paste(logo, ((W - size) // 2, (H - size) // 2), logo)
    img.save(path)


def patch_desktop(root):
    main = os.path.join(root, "app", "src", "main")
    java = os.path.join(main, "java", "com", "winlator", "cmod")
    _wallpaper(os.path.join(main, "res", "drawable-hdpi", "wallpaper.png"))
    write(os.path.join(java, "WindroidTaskbar.java"), TASKBAR_JAVA)
    write(os.path.join(main, "res", "drawable", "windroid_power.xml"), _vector(
        "M13,3h-2v10h2V3zM17.83,5.17l-1.42,1.42C17.99,7.86 19,9.81 19,12c0,3.87 -3.13,7 -7,7s-7,-3.13 -7,-7"
        "c0,-2.19 1.01,-4.14 2.58,-5.42L6.17,5.17C4.23,6.82 3,9.26 3,12c0,4.97 4.03,9 9,9s9,-4.03 9,-9"
        "c0,-2.74 -1.23,-5.18 -3.17,-6.83z"))
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("        rootView.addView(inputControlsView);\n",
         "        rootView.addView(inputControlsView);\n"
         "        if (container != null && winHandler != null && xServer != null)   // Windroid: the XP taskbar\n"
         "            WindroidTaskbar.attach(this, rootView, xServer, winHandler, shortcut == null, container);\n"),
        ("    private void exit() {\n",
         "    // Windroid taskbar: the power button\n"
         "    public void windroidQuickExit() { exit(); }\n\n"
         "    private void exit() {\n"),
    ])
    log("desktop: Windroid wallpaper (default) + XP taskbar, Start = Windroid logo")

# ----------------------------------------------------------------------------- the Windroid 1 desktop
# windesk.exe (Windroid 1, LGPL-2.1, C source in the Windroid_Gaming repo): the computer's real
# Windows desktop - icons in columns, drag, right click (3 quick taps), Recycle Bin, Properties.
# The computer starts windesk.exe instead of the file manager, so closing the file manager keeps
# the computer running. "Computer" on the desktop opens Winlator's own file manager (wfm.exe 1.5,
# BrunoSX - the one from Winlator 11, the look Ahmed likes), which replaces Ludashi's.
DESKTOP_JAVA = r"""package com.winlator.cmod;

import android.content.Context;

import com.winlator.cmod.container.Container;
import com.winlator.cmod.core.WineRegistryEditor;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class WindroidDesktop {
    private WindroidDesktop() {}

    private static final String SHELL32 = "%SystemRoot%\\system32\\shell32.dll";
    private static final int ICON_COMPUTER = -16;
    private static final int ICON_RECYCLE_BIN = -33;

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

    // the computer's start program: the Windroid desktop if it is there, else the file manager
    public static String startProgram(Container container) {
        if (container != null && new File(container.getRootDir(), ".wine/drive_c/windows/windesk.exe").isFile())
            return "\"windesk.exe\"";
        return "\"wfm.exe\"";
    }

    public static void setup(Context context, Container container) {
        if (container == null) return;
        try {
            File windowsDir = new File(container.getRootDir(), ".wine/drive_c/windows");
            File desktopDir = container.getDesktopDir();
            if (!desktopDir.isDirectory()) desktopDir.mkdirs();
            byte[] desk = asset(context, "windroid/windesk.exe");
            if (desk != null) writeIfChanged(new File(windowsDir, "windesk.exe"), desk);
            byte[] wfm = asset(context, "windroid/wfm.exe");
            if (wfm != null) writeIfChanged(new File(windowsDir, "wfm.exe"), wfm);

            writeIfChanged(new File(desktopDir, "Computer.lnk"),
                link("C:\\windows\\wfm.exe", "C:\\windows", "", SHELL32, ICON_COMPUTER));
            writeIfChanged(new File(desktopDir, "Recycle Bin.lnk"),
                link("C:\\windows\\windesk.exe", "C:\\windows", "/recyclebin", SHELL32, ICON_RECYCLE_BIN));
            writeIfChanged(new File(windowsDir, "windroid_sendto.vbs"), SEND_TO_SCRIPT.getBytes(StandardCharsets.US_ASCII));

            File userReg = new File(container.getRootDir(), ".wine/user.reg");
            if (userReg.isFile()) {
                try (WineRegistryEditor registry = new WineRegistryEditor(userReg)) {
                    registry.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Send To", "Desktop (create shortcut)",
                        "C:\\windows\\system32\\wscript.exe C:\\windows\\windroid_sendto.vbs \"%FILE%\"");
                    registry.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Recycle Bin", "Move to Recycle Bin",
                        "C:\\windows\\windesk.exe /recycle \"%FILE%\"");
                    registry.setStringValue("Software\\Winlator\\WFM\\ContextMenu\\Properties", "Show properties",
                        "C:\\windows\\windesk.exe /properties \"%FILE%\"");
                }
            }
        }
        catch (Throwable e) {
            android.util.Log.w("Windroid", "windroid: desktop setup failed: " + e);
        }
    }

    private static byte[] asset(Context context, String name) {
        try (InputStream in = context.getAssets().open(name)) {
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            byte[] buffer = new byte[16384];
            for (int n; (n = in.read(buffer)) > 0; ) data.write(buffer, 0, n);
            return data.toByteArray();
        }
        catch (IOException e) { return null; }
    }

    private static void writeIfChanged(File file, byte[] data) throws IOException {
        if (file.isFile() && file.length() == data.length) {
            byte[] old = new byte[data.length];
            try (FileInputStream in = new FileInputStream(file)) {
                int off = 0;
                for (int n; off < old.length && (n = in.read(old, off, old.length - off)) > 0; ) off += n;
            }
            if (Arrays.equals(old, data)) return;
        }
        try (FileOutputStream out = new FileOutputStream(file)) { out.write(data); }
    }

    // a minimal Windows shortcut (.lnk): header + LinkInfo + working dir, arguments, icon
    public static byte[] link(String target, String workingDir, String args, String iconLocation, int iconIndex) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        int flags = 0x02 | 0x10 | 0x40 | 0x80;
        if (!args.isEmpty()) flags |= 0x20;
        int32(out, 0x4C);
        out.write(new byte[]{0x01, 0x14, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, (byte)0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}, 0, 16);
        int32(out, flags);
        int32(out, 0x20);
        for (int i = 0; i < 6; i++) int32(out, 0);
        int32(out, 0);
        int32(out, iconIndex);
        int32(out, 1);
        int16(out, 0);
        int16(out, 0);
        int32(out, 0);
        int32(out, 0);
        byte[] path = target.getBytes(StandardCharsets.US_ASCII);
        int headerSize = 0x1C, volumeSize = 0x11;
        int localPathOffset = headerSize + volumeSize;
        int suffixOffset = localPathOffset + path.length + 1;
        int32(out, suffixOffset + 1);
        int32(out, headerSize);
        int32(out, 1);
        int32(out, headerSize);
        int32(out, localPathOffset);
        int32(out, 0);
        int32(out, suffixOffset);
        int32(out, volumeSize);
        int32(out, 3);
        int32(out, 0);
        int32(out, 0x10);
        out.write(0);
        out.write(path, 0, path.length);
        out.write(0);
        out.write(0);
        string(out, workingDir);
        if (!args.isEmpty()) string(out, args);
        string(out, iconLocation);
        int32(out, 0);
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
"""

# windesk.exe from Windroid 1 (zlib + base64)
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
Wju4GWgbm0wJZXNNfr7i+5v/zf/mf/O/+d/8fwf/H/eDBRsSumijLIEoA86CBRZJkCmAKZCUQU4D7IaFBU2QUZQYjj7XDtsDTofk
im4P6A4pDGQvQA6keJD5gEGQEkGOBjwAKRlkFJXhYnYaWo6a+EPIWSCj6AcpH2QUqyGVgoyiIiyu14CM4kS4EaMZZBQdIHWCjGIS
3IBxG2QUleBmincgo1gBSVJFQoRPIKmDjKIvXBDXBBnFUFgc1wUZxT5IZiCjqAEX9Rkgo5gCyRVkFJfDzSheIKN4GBYm+CCjmACL
NIkgo+gGC+JZIKM4HxYX9oCMojks1DeDjGI0pNMgo6gGC8ydIKPIhIvRD0FG0Rku3L4BGcW1kCSHSYjQGi6Yy4KMIhUuziqDjOJu
uJA7EWQUOyFRQEbxDCyg24CM4mxYLPcCGUXDWdBmIKMYDikeZBQvzIb2AhnFMlN43hZkFOlwI3cdyCjy4Z7N8yCjGGoDPoOMorUz
3NOH+gaothR8U5UQ4S0P8A3kIk8EeQDJDOQ3gKu8wDeQ+YCpkJaCnAbo7o0gHiB7AaZB4qB2wGFwsT0MZG3A8ZASQTYCnAgX2ZNR
GdAEUgXIFEAapD0gOwEeglQDciugDizataLbA26BBawOtHzAs5CegNwBeBvSO5C7AXfAQ1IfUP8BR8MDPZLwznltwEJI6iAXAc6B
B5EmgkwBnA4PBZmiMiAHkgXIfMBWSDYgo+gHDxYxUDvgG0geIKOoDw/seYFsBFgCyRfkGsAeSAHoNoDhfHS8Qf8BXAAPOPFRGVAZ
HsYRgoziOkjxqB1QAx4iykJ9BjwLqQLkDsC58HBPHeonoF4F+IfuFzAI0m00L+BpSOg3IjoAEyph/RPkNMCrVdAP4dst3YDr9sB9
7yBH70EXYKHu6DddAL1qEcQJZBQ/QgpA7fshnpCEIBcBuhyA8YBuAyjbAO0NsjKgGaQKkCmo3AjtiMqAn+CO0Ga0nMuw7RXwDWQU
825Bu4yAMgGrbsMYH4F+2Q+e94ZkBPIbwPg/4f5VkNMAC+6Bn+j2gEn3wU/UDngLkhfI3YBXH0CcURmQ8RDGIchOgHKPoO+BrAx4
AVI+yB2Asx+DzyBTANueQDxRO2DfUxiTICPPoP0hvUDLAVR9AW0PsjbgtJdQ/5EQf0DbV9CvQHYCFECaDHI0YOhrqAsqA2q+gX4F
sjYgE9JSkPmADyF5gPwGtfVCzEH2AlwNiYNuAxgJiY+WA7gZkhDkNMBcSGEgFwHuhrQW5BrA65CiQe4G9PsLxhpaDuBBSLkgtwKe
fAt1B7kDcOR7qDvqG2AqpA60fMBdfeAfWiagSj/0JXSbT9D3ICmrSyC/f//9P/T1xyRZspTsdEkyyQmTnTFZRVZPhTzEXNZIxkua
L9VK7iA5yf2wrXa/OP8TOCf4GxI6N6L4q23U4XhvOFy8DYo/7RPBJfjouqT5DygjichMJxtJeJH4JGkyIu0jYUSC4wJJVR5RJY0i
DTFS8JLnyznJtkp3SHZLvCHJSCAypByMv4oM4hWkEQWSIyJpRPaS4JOcSEqyiNIVeSM5L1m+jJN0q2SHRPc/fvh828/IweXISyPy
ztJGUl6SfLKTRCtJSgKRmk4yIslJInKkJAT1Urwvve/7UpFDVEj1yM97g32g9Wr7sV7XBu9PVgqRvf+tJFEMEVmSA0IywvIXY/lF
+0z/vk80flew+CnKIIokG+S71z/EHK2ryL/cwf6J7A6kQfafYqTyC59RH23EPoq2OTi4vb7FTeRb18++iWyLf7aNkkdGkfolVYyU
vYbylZwUWxU65NByROUzB5f/qzJE22oN9ldkfzrYPlQWGUoqQbCx4CTZKtHxUx8eIqU3hIz10m99epj01mFkedIwBKxoOxBtP0rB
clSiNDI8TApRDpBEgL/yE4+I8s0Eu/M/dkVpN0WybPE/ba0mb6lGVo7F/G+V6ZDqJr/B9p3xw3hTkNRTIEubQ49x+tU4h3L1oFzz
f8rF+/tj/m++4fMgvxjbv9oOr//Knx/392McRyskjCarksYh+BoDN1IqYSR5KElOQob/Sx0tR4CVoybvphYghcB+237ar5p8CMTz
/qB4qsnPBLvP/7P9x30pSLpBXYpFdcHH9d/a71dxm652bXqFCjIlVxmZmDgUGR+mhGgFKCJoPPR+FY//qs9DZKSGkH+Mxg9t+G9+
4n38sd3wffdHbqiM3lCy/HRsjLZi/EzgfUT8v/n4q3xq8nqwrfkvY6gqp6dKVpqOzWOtUh3kbnFfkJKSJf8wtyrL6CkHSCA/+Yv8
+pgItpkqAWQE6h37U9+XkZSSIROMBXy//jZGFaVnQnk+P4zrf2kjKUvwUSCeYUT+WYJ/sbg+/Ou2GipjCbET/BS736dE/6t+3TXf
73gcclof6agHvfa7TRtsb8Cm/IPNF2xIgz4S/YNt8hl9hA825MB3GwVsbxoh7w829bMgH9JHaup+yAu2oiZ95PQPNlewNYJN9uB3
m9E5feQD2Grqv9tswFbUrP+v9WvFuIsY3sFt+xdOl28R68MxnIqhBYbOGPphKMAwFsM0DIsw3INhK4YdLT/v7w6mv/hmPyJGJQwn
YLgAw2UYCjFMxjAXwyoMmzA8j+F9DD9hqHxUjLoYzsDQAsOlGHIwjMWwAMMaDNsw7MTwGYafMJRvFaMOhlMxnIvhYgxXYRiLYRqG
+Rjux/AIhp0YPsFQ+hgWNww1MZyK4QIMXY/9HH8BTo/G9FwMqzFsx/AKhg8x/IChfJsY1TGcgKERhmYYWmHohKEHhn4YCjFcj+Em
DDMwzMewFMNqDBsxbMXwLIbXMXyI4SsMP2AocRzzH8PhGI7FcCKG0zE0w9AGQ1cMV2K4CkMhhusxTMQwA8N8DMswrMGwCcN2DC8e
/7l9ujD9Bc4+gOnD2rF+jaEZhk4Y+mC4pv3n/BswPQvDYgzrMDyJYReGzzAcwFD+BNb+GE7E0AxDWwwXY+iDIRfDCAwTMczGsAzD
OgzbMLyO4TMMP2E45KQYNTCcjOECDBkYLsXQD0MhhrEYpmFYhOF+DE9i2IXhEwz7MJQ4hcUBw6kYmmJogeFSDAMwjMAwEcM8DKtP
/dxORzC9C8NXOP73fP97vv893/+e73/P9/875nsLaWeWP43DC2bZscKREFRz5LO4oFiGLUFiUX1RCEsQvtibE8JCTcg6hM5lC2m8
wEAel8bjCgU8TrAlvDZxOGLOFppzYO3LGKEJWN5CFmzD9xayfTgsYAK9YXVt+iDGggbPwGNWKyhtCbIc01x4HLavuSAkGK54x5As
WByWULR1PCY7+qxiMWFv+ySsWUKxAt75kV2AZQq/sVzQhear7Xm+LCQdlV2EApaQGQCOimxbUZsrKwwqxOHB2l4x+fsGsJqJiEJj
48315bCQ45hnFmwBlM0ThMP+Or/5zuawlsBVVbFvNAFbyGZ6c1xgOzaPi8wnWXKFLAHejPBJlmF8KNySu4Yt4HEDWVzUPzbXP3gJ
EkpCy3RlB7JceQwe5PqmImE/MC7hwUJWoMiMxIGd6yvyGEkRyVZsQbBQ7BqSJ7I4QFXFhh4SxA1tRtg/g80Fiz4aSVqIQABuOAl4
TFZwMN0XWYxa0SxUIbjmEyJkBYv6gftgO1gDRdYQDsfJWxjg4B2I7lmI2hjewUJLgQCN8RqRjlZJ7Pdase6PhsZCwF7DgrXUZNQG
LRTCwaIP5WxDbQ7Qb9awxNWmc/14yDHU6gTZoBXAaz/wSBxDyNEu5nhMqq+vAKoD8/w3C2g2LLRP9qAWF6G3QBjCRwtcgvSJLKI9
/NDUY8hgdWUzV9N4IVzoGyaovpglCIaWRAPiTLbm8Hy8OfasQNgeChSGiMbFCjK6HyqHw2MiTJFsJWBBrSPI6Dhie3PYEYP6y1Yy
PdjCnObCYHn7mocLWWg518mgrRm0KUKWtOetEfU/1Avpf7QliLykfQhHyEYLcOUtYfuyaAHeAnijhDOUim4BVyekXH7RhhO+WZ14
bLTbonvnoTY3boCoLXwtw5gsPrp72Ao2QKKkXDgsFh8plnLlBKNhQWcL5LLUYjZE1ZsD8RaKRuPVbxbRnAIrtNLf3HLl/eMroiO9
BCrJ+pc2JSFUDj/A25zDQj92YYp4etI8g/ksJtuPzfQU+wd9jAJ2Tw7TkwmDnO/tz/L0C+EyERpqDfTxZIYIPAO9w8RGxBWsbJ4P
pnmDFswSenrz+Z7CcD5EiSm2hASzBIHQq1kCKJ8LtlB/FkxrbK63wB96Fg+1sKFJWVx4SWgY4ukdGOzvyQpjQ72TEE+mWNoKEjp1
wtSDNCOeUBYX7kC4hXj6iW1jSJ5oGRDUQMRAwpPHFWVjS3gGc0P5EAEhPOAsSfYMZQb6criIAioFs5mB0I83kr19eAIhkkuG3oF2
NmQXWbzPGrIfeBqK3rVB9sMKaSX7iXrhBbJfKBpsBHlKZgeHMsU17iNz0OHJYvLQunwmB2IlSkkGsgKZfGg5GVSCoCDICMmgYHS/
GpIwEYo205MMZvtzveHOjZmSwUKByDszVIImgzdqoxIXNS6XFPJCObxQtL08UDmEz0fllZIhXLHDXpJrvjmMBEtCVZkB6D0ZIgkt
NQKVRKVGohKX6S1E1oslcDIGlfg+gtVILCoJ0MwJqAQOQJugkpAHXiaLpRAOslfSE3UzVIBoITSeeGanc4OF3lwmRMUNbN/HLHzb
Bflh+nTlUQX+a6B/GiGWYUKBN1NIZ4onBqQAcbHBHTlE9iNgR4cZHHAF3uhoAtsVsGHzqngyQm5jFh7HlyVAZ1WwuZJcAlgcjmUY
iwljdgkyBKFC6Li+9ixuyBJEBTFn+bO5TtA1oX3GITRoliUw9/NC0YlvCcKAoxob5ng4ejChE0D0grCjmBOPH8JHC0GEmEWcD3V3
F2LB8vuxGKQaLBAuXjhaU7hBBdNE+Wu/aeIcSBNiwQ6GYz4zwB5mXhiQkP8qYiHwDhWHCR0DqIYeipcgvYgl1xfzX5ZkGQQzhjM6
gSiiRz6xCKup6PFMXPwSREd0NPPmC0ME0DJGIk1USdHG1qhuwfGnw5QO/1lQ7R836kni2V50AoCdbzSS/jkC2LNg4mHC+L6D2sS7
E5X56LsudhrpJ0GTcSBoIl5egs5dAz3F95sBmSFBDxZnWMwORk9+EIoEg+ftC4dcGEFLEHORhsZjCWIhlgPFkeJIYO6a86AlBBLo
HI8FFo6ejn5+MBLF+0iVcOIFf68ckibSF4Wwv9mQJgk4p2MHo6cjHO9g8bG8C2wclncw658I/iXhIupP38rpA/17fJXQsyYrHjME
4jJULAtY/gI4MGINAkdLFzTG3BDoNN4ws4sjb4RaRY5SROddcPiHkWiPyuJ8DB7X30kIsXD6boMKwNj7rmPR9ia7BEDLY1GIJLvC
mFv9vQMjMaiFG4y2x7eqI3lkN77vP70a+haCjTXsOI4OORcY20sQuV8wSxBVBNTv58NL0D9i+v8kqsViqhPdZPpUX47oNdrDwUZz
tKe5Mr7bJoLtv5qsLb4Xagb6f2qys3R2sPwhFk5gs3eh21tjJl/Q/6ekwOA1TIFQXNMw0NHE47D+qXwy6P+WXGwsGd/CVAT6/6Tk
5mLp/C0IdaB/S4stnV3ojg7fusZ/3A/u96b8au0X7gn/pR3uvxXZvbx/zf/+/f79/v0H/OC+YPSdSKZV4rtB0fdbahcVFdUUtRZ1
FHUXPSl6U4RokxDRe3mKZYuVi9WLi4orimuKG4u7i58Uvyn+UFxU2Vp5urKjsqsSvQBOQpzQ+wqAQUqUS7RLjEooJU4lXiX8kuiS
tJKikpqS1pKOku6SNyXwYEepdqlRKaXUqdSrlF8aXZpWWlRaU9pa2lHaXfqmFE7ZYQFFH31EBZEt0i4yLaIU/W6w/7+//wOi60JB
"""

# wfm.exe 1.5 (BrunoSX) from Winlator 11 (zlib + base64)
WFM11_EXE = """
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
nnS+2mqFjj44nKFwRqtXxV2xO5gDg6gwJynj7rn1o3u7tMIeTqHCGd9yXnt14lD/wld4rpw4oSCMfTXMs+MauiqfR/J7BenCRbz1
B5x5afbr+YeDaWmkMvV6i4x9KdfLOsTOhrJxYUPZtzGjermO6wkfw3C3qGpXmUKGmc9e2cr59CbTvHU0OkpiwG+F88LR5A+65+bV
ItHlK8jwG34fK/c8FWUJyRFE5/tyzAxCcvwM6GQIZmdjcJFTSkqGyYVX9RUMjbqDxbDpfdotbJ4ckE8qel2TO8xx6Y8Vq+oO7X0T
/1YjakFmEhF1rfnoRql0XQYPepNlHQZEsvn0IwPst32BoPEcfrcw96P7NDHo4Jt8u3g1JvnqjSgoxww0CXifCsaeZct5KVRmR81T
QsoY49pF/28lWC0u9QO9BN32pR3+E/ZW3r0nMtP1at5oJ6u5IiIIj15PKtwJUjz1Hh2h7Bb0Pk7YrTwvdkcN6zwi5ENGt5hsAmys
b1nqcfhVbN7YUoufMPpx4Meyc5/oKrE5XOi9slLPe6O2Z5Auvj2ILp84f4iB00Obt/Ruamb5VZ1amZmHy0r7AlhB41kUuU0ldXkR
kR62dqTR/KncSuEVv28PHdD1foqvTx2uzje0ZSpziiuHJ3EWfMSH9j+3rXz01TAtA96BnnfJtZlre8rw6C2yIQTRwHYYmlF0ylo0
Ny2xYLQdV5fSNRtWo3hk1+BYsN2dq/CeJ3kCZncwViUXrsTb21/CdnuR5NHdkWXXpr4n0O3qxtS0748ev9q0ll1YyYeKScVXft+7
TKh891akl029/DozscLjxOZbt2T8j7dv8fL+ZI2ONWTaEgC/nckEag89CLOAMAMIM4PwBhDeCMKMIPyxSNN0KJwFX/pG1shqrW+j
WZ9nf68lv1bME+1uE/Xo+waiSbkB7beJYdxznIrIM+4+1+8vWRab4ApLZNMvbOiyEpQK1jqBSSHGh2jw8b5hPyadscNS64aVVorU
6g3POnFDr/fp3yvR+7SqT0t7PRDQ/HZLlnVneQqaWNyn8T5jqV6mhzFN+vWlFtIF42CtWkM3TcFKvZrrs57atdvGw5+yqT3Zvxo9
iDkAwaYbN/bwGGQy3uLpehF/ZhDXYK+TUiTzun7gVuKRr6c2Y4JbDhI8T8bbuSNZpOoq5XUi0tV5lmVOdIYZH2Tx2divVVZaVWcc
yiOgWX/xhcjGq8S4wblZn3rkCVl642iOel5CwuKREztdjtHr0f3+fbs+CMMgnL9hCAgHrimhdRcGoLU25P1tHku9RQ2diztGoCl5
5OeR+Q7ziVuda5d/nr9YeDiymKgyAu2JAfa32/dZWB+vLXtwJYCQwkwQe2vUhgiUvfxl5tZP/kq+6/NtycPQei/yfrhqCUTzDUu9
3iA0nR0S2P/hbVivQYjwr3hSCuH5/JfyQ6ykG1bvR6BFEuTzAG8CNl4um3vTeR8XLGT9yPaWbUC9fIHPaipw3hlNPe+cj6DTDtcH
zhu3APv5fhjdKSOJRk+t4R/nu+NaDU6tCvYhSnlz2MPS2Y5XuN2VCdAcJ0aHff4+/Pm5cOdYr/ckrx+xZRvs7RyMbtL75U6XRYaj
uMAZRfm9cnscJneMv+UOHYAWXAbsJROXIPoEF/l0IE03M45xM//4Ae9VRR/e5JLnyOZUsVD7q+XbJvdFWGioD0KD2AH/Vck++Zi1
7TNaFvjbS93Hl9RzHnrJi9FvuFI1BL04BeQL8BteTSpKu3deUjeUruo808nzUA/oGu7JnDM6OYzX2rAUJegOwpDXiR/gPD/bNymn
ZxD4ZggaVUU+X5KxCwvyB20Q5gJhcRBORC6pprMPQPMHyed9WNtSZeZSb7+axPWuvbW+mXAkEeV4oLfYZuu5c/6TbdwjpUuB/mYr
VhfpMBnB6GM9i9BvGw8vFhZKNCO7OKu3aH7Izd41hxGdu4lGF11xnpWYQW06MRBqE3z2Ei7qxrUu+o5YFQQ0VS4jwFi7Qyj3zUSU
jgYrmyER+sJHt6g6cc+QqOQ2hwJv4dSVanjC9Y2HZiO0ubPeakgLTY9iwli6rmaM7TXZe1aR51pqPrbrpWOOw71RSB7pkLp8XoF2
RtaNWQ0NVqZqC/jioS0HdCqMfA6XBPSGVMWKJFe+2YsKUgwMGFG69FYadH4lkTFGI2l5BBpfQT2f1ZJHX6KkPgzNyST7/7lKBM+Y
R9j2IK14Uvl2Ia5YE/D5mLr5YWmNh83YrKcbxp7lGV60BJ3P78X3ziUpA/6aRvXXD4hhdUf1EWhXJfn7JamxM2bM7fH3DsCrMkf7
T3OHVtczfNRNB95/iDkAjE/o7PPULMdDmnTD0Dgl6vm8S9uuQ7fz3Ce2X2mSv2i01MsJak8BHfZbxS/fv90B6dsHwivEssqX8Ycw
kY8+X2V47HH7Fii/F4RP33svr209DI1XJ9tHxblAeCBGZOM27oY1yDgd+23sddRT7m6hu9AYJao9D5V6aAw9RxLqevVFOpBmcTef
nBT95rkZndB69QRj9dQDeVUPwV/fz0axHFtN+jYEzXhAlm8Rzb+/kWXX/hFoWzEVe93sN3eOAnALFUuB2r9pEvS+CghDvAVPYk8M
Q5s2APW1S7+L0moo8kwqx0UVMRXUymSXbcQuZ1mb7tQtg/V9imVxmc6/wsK9yRs4L/oOOD/g4v4BDho/dKD6ExrTG5o6BLhbcgD5
SkLMGiB+8HmqTok3D9UOIOENrDqDj8TuGTLo0c8iBYHzxrLU88YDoPLvQN93bklT5E6VHIEm7qedhxOvuZ6q8BYRZHOSDz8kaJLM
scyx1X4Uc8F01MJtfMb2XuQNrr03MvAVHhhJuQKv60JhbRxH5F5rJ7OMxCocpnsQkxyR4lW9go9ulEm5UmKQGA5qTygI94L0mwHp
9wH8fe3kty4+YP6K46b6s/yrjUr7DwPnUb9Qz6N210JZItiMdM+7G8Uu4+hOSIPk3+z6/f39BZD8byAMV1wUPWu0jTuevP7JDPMb
8PN4DU0+R6UECgViVQfdGUHv/3OCMBMIc4FwkNKZEcHDjVrRlZc4O2dFz6eoJln1wQWwQXFw97VYt9tGsnarc3AXQjZusKFMz+/B
iTLXL622UHzau3A+6NbZLS0Q9WbRzFP4hg/j330Il7Plv14bQ12fxpVqmWi67kc7Ht4OU4ooK0KUFF90HpQOI64YPi7xuhcIL4Al
set4nAsM3Wy2kV0wEpXjrMdp0RN6MUzBd1Op5iq8Ccb74WyxcGctf1/iVi6YVsE7KMq2mGvW8ySrmOGokE7p3Xup6l+/a4g4pyV5
A+t3sgB1vPZMKFg1R7hhEnuPmTSxFJ+PLrSEMcem4uN53JSvida2mZhLFSLnMuHn1AzzWvSMduqWnyv3UInUqo953ZMRt4ioZHok
O8XzBJo3D4Gi8g+uGKoqIQRmCnFJd0R81Totn6eB8stBuBOGFTxpslWrJGj3zDjnNRN+nfdNITu8CanLb5T2mVx+Eh31wMgivwze
3T9j09UhS7Lu0he0mFjFnMu0Knm4uF/vqMm4NmP1uG4gLpv+zpYPuqe/f5oV5HfG1KRlGJ+6WHFuv4ue5PLrAkyn9mqY8eF2kzDh
PHu5fkViAn+YF3H18ABKQEQy6qyrdlDQLotDjbCaYpB+2qK8THquhzHJWtCYVTVzZsu7PJ1vH2fhK4U2d8AFvwhf1h+b9HGtxV+4
P+O18YKpymUNo919g1BkOGnwkaCrYtpOjx3B0KAzpK4PzX18B62/F4Dkl4JwHgiXgfAHd97aoaM+2pkxyb7a0i/UvPLobArjzuAu
yD4tImLnXxDOnf+eduAMvHnsVuq92c9nskHlq0D4Egh3vXyxZ20SQ4i1zi+/Ish7twSUP1LYYWlU1Ypocz/lT8dULHI2XEg28dJ1
RK2/UkUE/auSBx5KWMydXFKu6h6eykDe3GpQ+UIQTgXhJBAuAuHzIFwBwrkgbCtdxi346gMq88D4hzYZNp0+sP+BMIeuf7asEhOi
II8kwbActcgPvLyzN9qZEGYrV+h955lFJgizfC2JSdOfglebcpzLUaWjpweVh4IwHfF3fF0QL1NT/BkRInoz/JvmNa+NIH4uEE4A
YQgIx9ys12d7w68VwRH/7JYeX3+q6B1h56e1xPALnEnmg/V+hARr45jbaHRJTXPRA5ekC/Y7sHWsiiWYLDO6foEl3bitN+g1fW+H
4VpEdyXXuG3ZIeZkq7e7bZ5Y4H7ExT9MdDLq9VczJoFJTGPw9EpPkaMRQ5Vymp6CHCJ407eRz3a+ipx5dSKphApiRphs64lYNqXL
7Dclb1zqhDcH2LUq88jw9d+Xt3nFfBJZvPXlAH54JtAvYQZyfWQWV+5Ev+utIUrYj7es1/2hED7QY+FS9b2Gb77JoYGZ/RnasYoM
zPlnzzPReSFOrsSxEsuixY9nGHeszcryjN0YTkY2KovNa8w2eD0ROk/MveOuXa4M2cqWHbnKeDKq9gWkR6szXlJodCx+Gzq23TJY
2E63a8h9MEHEPyiye4vVHSM4vAoNw2y7LmzPx5a6DblTmFAl3J5dw77/OBvY3qD+o2uxx0FyJ3RDMPEBdqb8Ldwgfk4QTnbPL6yL
0kJ1y13VyOt0yWMB+wcIs4NwC4zz3qfPNcgqGL4ugfdpZYiP1mVM+YB2GmygdNnFUzvV8Zrt+LglvtRx8bHipaahszXyV7dkp6Eq
fDvkBj+rjqepL2/T23kUntm3b99FofwCZpD8CBA+jNzA8tFklJBqU+7lFqLDQg9q/wYQPwMIM4IwKwgfqKe/UWbegcvcJ6164bS/
4p2hvXje7abInHPbNikuj6uxFPHKX3xSqV2mzS8WPkzQqUxo8TqrdAiRoJVvzUV3J6v7S/jtg4+F4GEvp29MSPq8CmMzwb4dvkMq
1Hu9l1m0Xrky4E5pa/1undR94ZalJhm3Os58HEelzWAKZJaY878HzA9fwRee9/6ECtx0bs3YaeuUC/8R0sVLx3AX6YQn7sbjHL7i
Yl1OFrlpN8GlWMxFWxE1KwrZty+Wwoty71+3CTWBKYoO+u7zwuJy923HJD8xMf+qGbwhIU6QmFW4jG+8tfpO+sbjPO+tl7F1NeLt
pNCKljFn1zGf6khisGFQ7krnO7jUV3z+Assoqjin4uLFWy/Crz9HbK3fko3tuo4erL8/UetU0dMbNfkVHV+387OvReLjSlfZzq/N
wfD4EyoxsV8Sn7FcDf64j4sdl+mz5+3Aztgv6UcUVL4uiMI76OV8j7hJmFmYm8VHW8brBlt3zphduD/eMoaywW77iKwKfuXfj9q5
/CQ3aGZRVxx+cefRWWlN5laOmeC5J/qKpJR7Y2eSxGtjx72bz/vkhROCKmOqjs8kTmkz9462RhxDthHQwyzGrKtBVU3ZAlUJhGam
bwwwNpeXpQ/4ePbrxSLqkTnd4o6rLnb5Y0/j2GywEUceNOk79Vm/t4p/IjNsgGvyO6ZF7xi+S3/O9bGucQT6HPfi0ErTdMmk62R9
cpAAseHmvgcIbe7GaeX321+ahpBKk8dEhY/d85cw+/r5wjUvUvF1VNbSgrHuUiWvK8tIFDGrCZu29y4pxyXcf4PzRxNUeV1uVbeL
OOfGj9WSZgHL2HDo+y10rFaB1kLyaqdGo5CRGaKfk2Pc32sJLllwqnvq5MzZcXNk3Z95vHOx7HNJBLrEmncaZWKzXf9IjvrRzGFs
dtwXs9qJUbM5gZRLYdIwUjjX14JVcZetRwhvuA9nRGHaZ4YqL3NNK+oLPZYS2WSEDsR//JYXLsxlwOQndHzrNUTYAPuR6Xu1Tspu
lnuqDCHIRAvGLxVVWitLfAYY+4ODqOb2ZSEjQ8GC44ffQJ/oa+GqlFxiReQ5/w977xkVRbPF/ZIlKohkBEQygiQRBWWGIcwwQxSQ
LCogKEiWJJJzzjlnRHKOEiQISEYURYKACoiAkkS8zfFd63lOue7bH++He1ir1t5/ft09nbt6V9XufGM+dFYxN69Ca+xUqEW3nBb9
6XRf4WZBZP334pnVuYjRlOqHWW/VDeTCRFXXpjptt0Oo2AzPP95Hh+kV8+u++k0T+uxt1QRhu0r8qthT7N2Rp/MrNFylp4dxrWcS
kz7dUHl+O5KQ/4oUj2L0L1ILV3xmYvKybPKTB37YAPm5W3tLpbUHzmtazrTL8mFiQb9uyffhTiXOOD+604Ru4juBj6q5coEhAI/4
108NRGHUGbRfzU6xK+H1a7P7uirNVoxT/DGbBczt6V8i+gLk/ZWTSvCltinXzO3ce8+VyVcx95eJMS9aupSRO9tsNakU8XPL+I5W
B7Je7VO3n0PjAiskRQ4kC0aCT0ekV7++pejNw31SImXPqOFiZ9n2oyuKqXN8q6gCN+GZrwRll3qjFMM19cM7CWhLimaH8FJjfbG5
iAJ/TnPzwa4DViZkLpVS1cMi0+98omk1V28RCqPVVWvYQzxDpxMoXGkTRMgUkcrJEVpHOk/mOqxqD1923Q9GtytlnG8eM1mLEVlW
5r3LgvMqa58XzhUMeJ+Q95ShrgFXZN4i/3qVPSdLkkp0ZYwcV0J0P/18Q9D9XQVyVzmqR+ikq+Taw8vfS6iB9xkv3KhlRAc0/uQV
VP+OO09TOfjf4xdP4v/f4xVTO9zXBLAyqGi/x+LPLo3gWw1du/r0+jtUy6zCPdZPeH3ngfm5AJ1Vf9JuXeGf/vHfTG8lUU8QqLZx
vj2xVfti3mN0Flk9dVsu2SOo5yT2rK5rSdSjwz06xVxeyd3RSKNoz5sTiMsLM9hWS91vwSiW+15N088E8UZoIk/9iX/EserLaPTX
45qtpWO3KV/F2s+fWr3KDMWvqv8z/rL0o/Wo69en5xDh6dGWVbenbh5yf3TeHziBarrffJPXUee2AzB99wPTjqStaLUcolWhUdt0
5mIdwUbt0DOqKcH4yc11+9IsLoEhhVfYlUuqc1PTJArf0ALv52cATQdoblK3G4GEB6p1F+1W2Un1n3C6hI0PbA6gahpLKR+5IYUH
7iQ3BF8TlG/WVU86OJVJ35Tu9BNng48LVGXqy9I7sd+gIPuxRu46onKLVzpSg1SkZvzHz17bu8hYTn0bcyqbls/E1Af013Do9v47
dWw6a6ofNfg6kui5FRsrH+euMd6luHyXwnXP9IdajmW1YGc5b+GvO2UVEm0rimkl47cPBhoHr+k38GWZtKJTsw0/vfly1br0pUzM
/G1/VD0PvttmcJDA23Pn4jOn9hUq9reuyIsxW8eoWJ+UugfFX4/H+1lQ1ajnaxyuTL6hKdfGI1ZF/SbQAPTj2S4M//gIzVOH43ju
dS884H03Ue9Xz4PMIHQgYdynk2GzsnPEU4E00Hja4OL/5H/jv9CbSjeubIxOuPyaWPgDviLHGyF8HvcRmrBjLtT+yc1sTIn3X7rz
ooTAv3lzc+H9fU8PTJTaGEWwK/90wK7BrBs0/to3/U9/bCqPOd9blHeR7cwmVY7EbIhzwPksCGhOQIcC489/CX5qCrnEivbPmq55
Q250ezbKNY5vcIwmaxcaf+sfWfkan+ddBvGhXFa6wK9zdZO7vJqvIt8SjdJkEUE8pI2kabGeoFoFGo//5j/x67Db4q4PexxGaPws
j+NZ0DfkZ1tt/319U3c6RqQPl6vmETroyEWS65dRSyUmxwdhM1Qefg6L13xLA8SrSIH19wfiL4GA7gCm3+MJKrJhDMSUzH6h3Ihs
/zRPYXuyLn2UJvvV8fVpREsITC9HxzSi5UqKaSGpkqRoU2jCA9aHBJi+B4hnnQD4FhCPIQA4Cd5/j18mBDQRML3wE9YLJ4X0EL5s
bDY+4obCfUA8CNG1Up0ItXek9h/HsyPwFajmbv+ONFGNUTW7XEd/+v0i+7SQTFGxSq6IEle6hEE2MbB8aUBfATQVcL+QA/KRiEfd
sb27yKecf4+q3otk+TU+MD8eoImA60tyKzRsjfkWJikuevKxjIUNR+UW67/jV4iXvKIP5V/ReF/6M96ywj/aM2bgBcqrOIbXTc1d
q5i5itFv/ptapvGez8hlu+ocMQss0a10XEO6vRvdKOFK/rjSdMXLJOUwsbUaQ71nXLV14x8oOz5j/XcKLC2/E+z0trJIfl2mVW3T
1V3govQ+NfIxLIv74Kl87ePeyq7zc40aDAmml0ifoyKPJh8F3DhpajLwtvXmozIlP4Wx68zDPmVr1LZzDC3P5RMrFHv7DTLeMQH7
axU4Hw4A/fi2cDMH2ShNCsVx+8ZUx9dK6fiaWKj9I/c4/2bgWwSwPEmNPbknM2ko/82PJ4xob/X1qjnervWPViqu4OV8JJJKK2dO
I0n7OhGb6uvoVzxCJM489mtZlt4JkxZWkMmSaysxQ30p0dNDUCHYybFIl29c69tAtinz1dvy0bqXLS0tr6gH2T+efDZhodRGkJ4Q
L/bG5NZTtzhDclpczRR219emf69ws4IoKq5FPmFeLiH3tObC+aEWv9lbM7iyvHLThmsuT7O/RguJJUPx3IA/8Vzq8Hn8UOh+4W/0
n3wd926dGL46Y3eg7P1NtvvXVn7DN2B/bAN6D9DU314mGyOHaYLOQOdDreUPRH1LMNNtZuqWeigeT6JdHs/+XMl//gKy9oUa74cE
/S8BfJ1pEe+g8dMjf+LFPzQKnofWQONd1v+Mj6ngXhnqH2RSiH4iZmR/UPPqXt42s9q5JLmoCJKK6xRX9gki89n0J88iKzIyzErP
mRjYAuObxxz7ZQiqJVWeXSd5I2tpJOuRFFaWGDiu2mYvoPQ+NryCYG6nzbEIau9t+j/tw4Amp95RDSqH8icoHh//5FgF8P59XvPm
Ny59jM/mxUmoj2qC+w0rzkdsGSqFJuIz/DEXGUm/nypPP82Bjf5G0Hp+2ldTEZjfAIynI7lHvH+aqpSJ/eDYK5gZDbztUXmCDKuY
bXFy043OvvLwx3/nPxpx+NlxdS0HW3s6bCY6sG4002tw2Ij/k1zmoRxWvDtwOVCZ7FJl6GW5hJ5uhq+tFS4bJM7JXnvSCt6MV+Zz
xsz0u4D7ZS+gXwC6E9DdgH4zKu1WfKlaLe/e97DSSwsjYwAfyMxU+z63iq5/eiBcLGlYQ95Xd7NTgkCxhcc86+ILuxuvoekP/jW9
d3vFj9owFmwchpkug9JB5qVslMf+FDXaVyzOCt95QYmW7pb69Qcx6Bx7vb2gFJXrw/on/NnPf0EkUI89cNfdkfJOOvWwSE5ALXEv
5PsczxshCeB6bRl7bmdtP6hQ8FxYtGPmnJ65wmg9GfErXCE7ubaceGuqbJuDp+tPGUxB75N5VS5dZK3wfFe4x5583fuTztUq1h/T
a7gaSjlvI0tDkuk/Hch6tk5YXL9kR63ixZhZ92ZbNrtEjc8CDbW/hbn85/le4/+czpJCY0g+rpzvQ77VvmCM78ymKPR8Dkv+U9/g
ta8dO38tHhv7HCM4odWlQwOs7zlAzwH7F8znW083l3uhaEglW10n5eu65NM6r62rsgNQ/ZXtT/7gVWD6j4A2jyjupaa+gMnu6yOb
39UjXgP4IqCXAP0N0F8Bvbluuvl4kEotJU6Ck4e7KzaGYGkzvpABGUEmqENuX2qyDky/AuhPgN4A9BXxzjySCDZU6vcndqykOmg9
p451o/eK6IiN0LUmfeV2bNWhVsR8jlLN+NrAilNyDoWz0sqrKz6opyLTP2XFbbg2X387e6+KTyWU+vSCGEF+95PywquSqZRyRYu7
HoqOeUH20wuhJQFKKvWPxAbzKG0Zo4D6rfkl3EejaFtEcg+R+2990h/kwPEjAPRZQBMCehi4Xyz/2JomuH0XnckjlaL4aGN2iChI
5/XAP/liVstXRoX/df7RA8vL0nPcTWkfpmlSPa5/kdLfpJ+peW1rjI64bjOgb8hIcAqY3vPWy3wlxkCVNINof7JdjbMcAK986XJH
p5ZZuWYOGTKoKYY/e3rbbh0VhfRz/nzjgc8litzTPgS8dZ+VgnQ65My0VdWmy3ofn+RvwQQrdCBY+0WsdAulhb6KT8o1u9+SEJ22
cpky69nf6mTCtYv7cr6+dFHD3/V17HS1n7wv470L77MIXvnS2H6uXt5S87fwlqQ76m0TIbL9eeFf+f1OYU3sKhJNlfydL9J+DjnD
WTj96qay7AVUrLrIlrzvrtpePP8b4+FHyu16X8YzchqfCGJ63SK6QlCBMxYOLvK/bQmA+h8xoMkBfQLQpIAmA+uTgMYDND6g33lW
vKuVZlWIakswlz96XTEPPH93wfyMLzROWDj1IyMMFoSlomMk/XAtY/aymsoFRO4D20kXmlks+9ZmOp6r+Bub7bzQKMfcBvoLDKW/
jOHUacIWERtnarFM9+dViumELJIjYkImhu6eJ4hvfTh9dePHNXQzYyWRgJKRKZ8jacGitINKNeljonxEO7P3O4OBjthhmkgO6P3k
wohpAv6MpFnCqGJq4bhtxtr++v37zGLsU9vYxLIzbfwBzZL+Da5bn8n9saUk79f2EcFInqj0+w9P4hQr8OTWnnssO/wk+WT3NfxQ
sT3MGV2UXUZbmEV5SN81phYlev1OhLXa+ebJNNbPSdHyBadESwbtG2Rygf4HNMD1wwZoPkDzA5oR0ANAfZ8F4EHA+1AwoF8A8/cC
ugfQDMDy6QFNC+hBHQ7W78Ys1KF9x/mrpPmZwHjPswtpXBLDNHW2EMdNTWc9E475t6YDpmcF9FlAswP6NKBFtg+y//0+xAG+j2zh
j/ybAxKvYlw5+N//OAPMf2eaeXTW/LtKuxW7zrnk+5viDl+/HS6nQvkri0w6JXIjNBoyKfuXVlG5tt/uudMG4iT6mMJdg6D2/s/H
9bueiW98zJoUH1/RVB0v34Lssi1CCkP+L00G3O9GLH9MSusxU9daQu9DQu1uIlceb/F7jSrHLV5rQrpQd9wRqGSZFhBEhQ1TXtAs
HzLwr8ur9q8jRie/MfoyFigmeXJ94x7vJ1L5mliX7SRBC0NmYHtKxh9cVpD6Jz8UJcApAP0FuP6/veliNvxX/qAPat9e2R+N0QTm
/yff7PBhqSt1Kz+Uf5bqT/7ZuSXm1rICKF/+ZXU5PCgLdz/wPDVRm748IPfP+5637g9OCr4RmqLjeAklB9HNZ4yLWeSnFErzbZ7a
Eb5hsDjYcE5SM0c12d+UvhZEbEcOrC8ZeD6en/Q8AZ3vZUJ/tteLbM9drP2f/pjTRow/TnNQYEvefNPsaUULegP85dWLMwEXof5A
RP/pL5XyCtCDgMZnkTmV7O2AbHJJ0vXhsXHz+GkoRalKgowWDvuJY2JXyKJI0i65BF0Pdn+uh57K+CD2GlZc/h0qHTl1X5tyt76j
/Utu8s/qOc7LRyOY8/cfMClWf1MtYTMaqr9nUWmZfEYykrwPE4qnvFZFwPnTS2npkeOzRXRBvHRxVvkmVT9wfXflaOqKmI3S1OVC
+UCc3PfflqWoX9GBdPYfrU0lZS8YnovypxV8uH1G4vMk2P8y1H4gYPcVTcyz/3wfYYToccuqsegYTd3FP/HZLN3XxQyKwzTxh3/q
JzvA+YInwKv97+PrAxzfkBaG/SYWF/kcBZZZwtU40WeGp6SMWbbkvIzueo7HjLPpTrraJFzHKGSPejiN8QWdWV8fu3lH/SSi8oRR
mevRzYJDIrudfYFfitVCXDJniLZHRzoy2VO7eLDenvhM98blT36PdVC/JmCiXJvxpvcmfef71ujIEzn8p+RjVBVzojUVOPZ/ztPo
CD1QDq9+PBqbZ7fFSvww9b3ROVSU7ZHAgPZK3He8uGK/azcV4ppOy/280F8QAtxvCVp+pm5uMEPX0x8dDnAzxY/4pVz/XG9hAL8K
7G8pQK9GWAdthSnKhxMMNZ1tHU62JmYQiU6JUo31cLSyf9quZj650PeQEaPSjrQk+zJ5f9Cagqbl0000srgnGl+/ajs/RNX+5XKX
oHxQnk3FjNel3De34g/apFzRBa98cD+ETDIzPdycUqIZkcmvZ6pI+wbNc6PYp3W8d+Wf8ek3B+KJOX4l7nD4nX5CuUHmyW9+Sp6H
vmD/qKstBSUz/+TH6ih+Wugb/M/zOcQsANE8AJ3vx9fH9KQZL3C/IwV0c1J0ydqgkFLbOlPejoOsW1S+Vbcs1J+wbRk6X4lf3nT4
tPE+0dJCtY3nSp34s7bTrySrer2+QvXTW3/ygxoSn3BQrnqAzuSmv67nxlds0BYVJaj+E9kyiAe9c3Fj8eiA+MK6xvDRHSi+dRy/
IERLPn+QuXVO/RVNCRQ4t8Tnl91weye5LB6tWD4vuMKLvSZedI1kV883DRWT2PyCP8UjMH+B8k7k02JEwMCsjJNequ7jLaOzSsHc
8g1vXF3ca0waRi3eT/0KEEMFmKe0zeaM4S4C28vJpFl8mlReJaPLczzM3uaa27JMYWXIpnw4auyw/QHryKdGytUEV+j+Cn0Ya4+U
VO8IuL58+ScNMXFjNAnH+b5dn32zLltKmL/Pio2i7EGfLAniS9uZVeufUVVIpq5WkzGtpcaj+u/5CQF9Gsx/BmiTB//9fBoRVdNj
8hyhqYz7T/+2djydSm46/BGadirofGj4MIYBzmd5QJ8Ali9x/7+XD0g8YmD6Q2ACJv8s3T6uS5gaH9np8+JX1XjA+kC4i/8JixGa
huP8Za9J1qiB5X3TbCyozIPyMR/HOy0C17hOKW3/ovsn//OZXpPzm1gebJNZ6jnR27yrzl6h1V3s+XJhZROUnHTE+nlXYpomr/3T
vzzyupw9jRd0/rr+iY8BOgfQubJzO/dNp76rJvDszq1LOhnn6OyQlSMp0UG79INU9Ip0fC2/s3y0zFFtvNe9VyJIOsMvxpBe5VrE
5MW3qqXtPc3I4exX+vfvk06/FJioElLIOxH9m3n0XlU5YejPD9IT6FZJZjNX6XkLEeD7QdeB/dWB0LCWdHxF4yVxXD8iOwiRH6oJ
SDOXj8EXvkNtEFi2AJyPlUD+1TWAP6f7Nu3yr/yJF4J78oqlx2jSv0DTV96+89LEjkG/mRXpd7ZV6mDoS5YQdnpjGJsk18a9qiWg
9/Nto9S9gC2rTyqB93bjVlfUVFlsHvLR2mmj4u8k1H+ewmn9AH7vJ6A/AZoIyLe1DPCwna1YFqi/b+5xPmLXp6N9lJ88lTqhfPJX
/+ST51hU4ije+mf8gVd59kqCyj/jAeqUOkRnyWWUa8+83xfbsGawiljjH1dkRzaV3Ga2Sis1XwJ+zzbEwoO2Bzr/Uv9PvnI5K8rg
F5BO+aMljCk2pd8XypV4XFR9ga1IDaPpQ3M1QvHjyT/xYzZrHxTjyle5Fu3shdtd7kfjFZlPMqNPoJ4KpzKaiFLGWhder/Nnt1HI
TkPTZRz4hzrV6PE0fK1HR56odvE+hR52De1ooW+6KO/VHaLXRako3Rar83vuAlql9gXC24N5qPHgYQGNsBSzQowE28nTGyL+X4H1
L6tZUOiqhPbPxT/7B88wKwjv2z/jITALT0SFN6H47Mc/8dl9YP7Lj9i/Ss1D9WfXP+1X2Xi5uPBU6PtJnH90/7j9UtvlBWUfo8lz
j66Lkn4G5p9r/XhogfXCRqQ58ojqOwTNuQ9Y/ft631vItC9ig/JX+v/JX/n24VGhGJO3XIN3YDVL6IsLi8DyvDIWg1yg+lqZ5Z/j
G3RwZa187wXS75xU21ikIvRx8AH/+H8db/yTgo7LZ1ioo1X/1B87wg0q53tHaAK8juOrA3ahwPPTRHH9yzV3V3TOsqThMuH2yCWj
Bzbc2l5q9br+SlJiv3vfpozi8rnFlKvrJdy/Giw+YATuVxSApgS0mTnF0cu5Rky2i6BhTXhM/ttfFiHv2DlwYatIc1RtATcPHthe
9d8aU1fH9PqHtXLrwOkYzTbdEJNrFB8i/9VewwlMPwG+nwFcHNBigBYF26sBjTTpdBy1HaWp1z9ujzU9ImGe4X9FsItLldMxUnvK
8bVAzaGR3dlFJS2KmyE5FjMUTxiQVp1IjqkV8A/rFNg05wLy9fMCWhDQckC+z3iMkMnVylS5godMlz6qoRiifzJ/4csIwEZ9zsgM
Md4oT+q91j0a/wUbJdKcvJB0lblxQQgX2Reklk2zOS5ZP1pcQyz5hfjqSUTtvmp0zanbjy70B1/avnsPldz8rOBG/eOt9eUXVPTX
N7GRKcWugaEd8e7PlG5od+0plv+IihLXvXj3wseW1HNMjGrBL2eyo8kJAxYjg/iyOq+ic7+EVb7S+H0tDjfByZQnp5BjX8ZDdv3V
sHlMriqNfSaijnPnWiv9C3HS3vSER4bQeIuA4/zSFTeFsQaLb/E6sJm0Ui00PyYYynYoWlz+9f46QjGi871bBlUkyayZ/4Q0Znok
brIw3F2huuaVUVMpRZDY+2fofBku5NPF2kJu0aoTk/FbzjZCTKoNZWIXr9sz1xJWPMP73NqjEME/khl7Y560+z2/RbTagVqDTet1
/sAB3EVHXaVON0rFFjTZIZlISKzip3vWaQYNKmkt7+cvymltUgPth4SAFgbOD3yAnwY0AaBpAC0ELM9jaUBk5I2AwlNatxelaO6v
v6/aS6RTjmCSEtxqhfaGQt5avHbQSA3Gxj7sJOMnc1gReB5Ms0fMhIo494lhcYbPpA9vl5t++iai+J1M61fnBZ239nMli/zXkIGF
TELt3uvUFeKu+2XhCfLBiQZZdEdUPpLlI4WnG48UkrTJzr5jUF47Z8CQkiFeiYwIvSP7wII6SZhdlWXViUIlWFPfMini/InaGIFq
7hYXRBrp66/x3RGE2i/Xda9f8MJUNup0ePLmZBX9vHjJgewxqoB9B1c+fXbf7dwXfHOGdaWCwdLvMf5Y9sSNpV+mZ3bQUe2okbiI
gDXb2t6zWuzPsC1vx+/bX6xv3Y3Psvz49SQq78FPh8qyK/klpOfGXoTkY3zdLzdXv9Zj8+3B3KPaDZQvSLrlOqkZNSXxwc5vrgxf
uXDWo7H8dGeCzPmH0j817yLy+p2fO3VmPTjLeibpJJUTsnnhwW8FXblC9QkvpZehzpjy/Lx8hh/ai/b+qhxdwzS4ij6PQrkT6vUe
50zCaLRmcS3PWddzzvtSlt4Su5JOeFI+N9e4gdlwrSteQfRMS402In5Ld+vjhSRtBhmrM8KbnKphvHtxjfVpllunv/ZLd5DKJz++
m3zmsqdqwFzqbVX2j6pNB+fw+RwCRWp3bDstDaPkEhXcPBPp4yxubuy5dJmTqbY+XknlIApWeSeDQz7wN1DzlxIV7RHhVm/zvPyz
IGJSMc3BNNlUSESv6ldUTxGvjJy3kFyiQz+p6jNtLx+DS5fkAyalNTqUU1miZbjDX5ytxVZGPpu3yYv/dLOO74e7XxgmKGFSUEfr
RPZlnoHezmVKFf9ZDPr5Oafear9OO5WOMypJbExOLFRO1mLfbgRWXqtVyj58KJFj3nt6m9P2jVKxsWKoQCmK7kDr00fPq89F4zIR
bdNljzmTW8InLg8hdHopsWE2rR+gtmX1ga3VZBfte3IpE+VTX5w/Y4dUG/3T/erkGlWmZs7/+pEnrHRyEltHiWnJHidJ2N8KZmRb
JBMKdEDHjrJpsXWI/1KTPaen6LCEqeTw0tYLzEavdZMFMCsHqeTe1DefM5kfPiUSVEM3wqSWxt+sZyypsCEw8T3I+1O6QuFjh+bm
JwTv7hdsFL09xSwXHSdFwH7J5Yswx6RxaVWBUp0UlmIT8TrCqkHNQyJ8HhHhe6dDk2jxUl8hg1PZwWeVTFL+Rjb/+A5VlrOfXtDs
ySVqrRBauX7TyvlW6+/aqox+JigVliQ1+ZOiTZyzvjxUPvOt9OWQ/C/z1aoJFMIbpvJprrenGC7nPGG1PHkn4Qu1UpG6E5brFReD
VIWmGXFZH+LprxLSSwJPAx7RLTBYJdtC8bP27fNSlCReBQcxRCs6yFjmRSGD6kjZ4JxVMd9L/XJpetLWKWyp95lj7qv3H2YiqqQv
rzpSW9jfH0Tll33HYnyu9J1B0wQWzSFSm4mMW6H+elgTlpSDifsryq8YVpJw3l+ULp8liKjT9RqOC09tVA79hRvJlQmzldetLTbK
/6YaY62TRv87uJlhxNF64KE3qjpUhiEvcrOTq0cOkSZ1qFwgkr6nlY88rJzGFcuTTuHShUyJLz+98rngde6DYSIatcDYotGhzwmZ
N76XnSKN2UA1V0mjNZwD1LJ2TErfnPrn+zJ5Kh+NxawXFQNaTmhRrY/MeQHfI8iian558+0wTbLjn+8/4AH3w7G6YLPwWxnY+rnz
Q2/sPMLQKxm5vPcZ0AVbtNHYDd2o+apzctrBzxVbDWaTEnWMVtCvfD4nUFDKt1ymDEjlzckQKdDNtln/qdAYuBPw6IezZkcboiW2
+z/fQ3quNlkmhQT6m9C8yyqn7YI48x8O1lcM364T5yYxKIXMvFh5m8xWmbJ8O7+hhhYZnW/a0/JSQqSJJrEpVjdQqXAeyWunoU0x
SKt3bvXmU7Wn+ksH7l8ErOJ8qJmQRL+VvWgPyB0oKL54acT2Vtvgy1U6euxendlRpgLqM7yAjgHGlyoiedLViuORmZnSlRfm+rV/
xwzlt/HjFMKJpvlcf8qymNUlDVwSKlV7dmm7h4qSItRiOHb53pvTyMC7yQwCX431BYHt6wDy/d6mpxwvHxqhCbl+nH974SEx8L0J
c9kHJ0eTnqNzOH/OOi78fKHX1cIYhfmJbdSQ8bUVXNqv7mJ7H+07o1a8LPFYpqTwfWnZTRf28XYoX/97xQ+SLuT13RKbe5VOqg0B
jo1kqLaBaaD9XOcgYOtXh61cxL3qVVdy709TAJ8EtPuuRxLJjLNKZEhAcVdzVGNCgfDzwQA2TOp5xyvKRPJFBqcSgi7Kuat60Tog
b3h3dfkr9d3g9nuhksiyFJ7GtF93mDUx4SAN5cevOX6f5U7wB74PEwJoP0AHAdob0LRAvuRQgAcAOhzQEYCOBLQvoL0A7QPoMEDz
AOsXDPBAQN85IBd1+le+9tuCwj+yGUdpKomh+AUm+sHRQrigUDi0Pw+P36foiktFPWVvzUP5irj/5HP/DXAvbXszo9QRmtSjP1x/
fvPNzCA0PeUfPa4fFhcOvZ+mUfzR4UA+eP9NhaFzLAvoBPcvr1FF0arq3nVIXBSDalZTnhSj8KX0g0SeqI9eJgpeAtmynAVKZKma
SdmnHIIRdYrZ3Dd/mBt/lLwsRP/gJq74zr6YSaEm6l6XpCej+2Nk4mK67vt++achZznWrVSNkUWOXCb9dQ+KUrTWYzHE3xBtM3wf
1TwWcr8lT32g63+PqeF8v+LfNYY97Hz05ov5Q+WqyE6ck+Kzy1JiBhSG1nXIlm5jL08zje4i07fY6R8UaG/tDeHgZ3X2/urb8YNP
fynnf5+psTp/ambCKyJS4/wcOlBZq8SBNijFr0df/rDrjUrpnp/+zZiEptSfVOmSfvgKzc1LEnk/pWW78/B49i4m4MpEI5eZsmWs
6gsTP185W4hrO8XrOaxDPChcF0DCFFGuHHhNSs1aOqbNU47snMnbdbV2Fh7su+XVqyRS6TGBmtxKJfScAod3J+O5llD6OfunsX59
NSHXj95LWHVy6mx8k1ZLHLDDkVrohkrdtFc19XVVLLHa/s4kuqteaIi9gzi6icli4ugepok5JaDdsKtHehnbOKCxwhGzldk7sjqd
ErOiGn51/I08LYH7qij5b+6IdMXwhyt2OY9ZolKnzz1A8l1ERmzRvYw/z9hkMtpF6DozI5ezwXqebX3pRKUw+tNjC3dMWwth2421
M1qPfJzeTj6ZwERYrPXnjOO9V+bK+6Wy+htV+2xdctxhDTeMuqX2U28Wm2NrImxMg/xMzPyMlZfsETZx/tRQFVljiLJ78/UQn5vY
dM6LX+jF1qmEptZCuyjIkG0LEffo+E9a/CQhxQQ/VFL2ZRozX6KBPhVTGvTDslcKnWLCE/COJqhbIHUlM+7iL1TyA60MURvlIbHL
321qPmorJLaszbSoMAaN39jmTVPQw+ZFqd8+W1pe+yJtyql9DIUJfFhjcKdg0JyqRnI1LyIVnUW7TKWncSRx66bvQKcCGpH2iC6R
LvvKhw9mGdq/RWpRtesGfNJevZ8N5VAuYqE4dErtIgex3e+3Z2OGkZuLnNg07/mudXFWzvSphZ875QrKPguHMUUX9RhuWFu4jBz6
YlNddMVe3W02wFIkcRO1USs9Vf6Ve7aVL54oaLcwdMoZkd/jZpxdKvqikEOdgumctFLbZcPVpOafnBqVF0T6BKYUEt3HqvPzZTkq
3fNXgnS1kUnvajh/3dxqOfWW9lpKaLKy/8GL/oJMtgkFw/ang4b1Ss2qgQOBzaN33t7IirHkP4do59XAHQorW54jnNVwuLKCCqal
IP1E2+Wpgno7xHlHGlkQImY0OnHqyreZPDbpf+V/wJ9RmORcuqtc7jv9fl8LTy3pQ1vm9I60ak3QgfnMj8/bC5TXp3KyoPsBwZ/7
QZzY2wtqVhyIytu8L0T62AueA8+zis+F6hv/ep+vBPSrZIJYs+Q1lYrv+Wj0RN093zmVuIbIYYWW+m7n0qq9RGxMw1LI4SVlL9Fh
l1LUkvGWAkLhts0uJm+v9tuwz1s2eTOP9daCeIXUsmt8cVa9dEYsTClbGYFKeXrvZoOMJj7xM4hLP/tCoNBwK+a2Dme0DKOfvKKt
R7FqOm/9itOwwGvN84g4VnpnbHF4kf2geJxbKZllZAOenlwea8Id84mrIddIVl+WISzRJfosEUbm965kkg9qxYuXo5vCHfZ0orbn
Mpd0LMoHRFVjP7W02zzBsM5VFoVEkw4iQkmiXk/Q32HS0k364M2JQD1N6zl5QZdwp67iRS2Dj7NyYj4Tuf86vg7/CwEuyaFTiJI3
Lo82ru7wbjFcdh+V11VOKtoUSI10WZjPOJP68vEhLmXzZW/rexHRKGMh6uLlOmTli+LKmPR46oghwY4IAXVMyIokN81Z3VU1xN3A
1mwBheBuWfxxXykSL6Y+t59fqtSg/Lj+bT8+zavLSQ26n/ykHF+WFcnDovn1Ic+mjA8dElH6OihXP0EzcZxb83vWyDQmSSIFj0pg
/V0mbijjvVeDks89/TWS5gu/RXteM96n71cuk97AanEseyt8Xlh9aT6qmrkn8PoDOQsp4kyqcNHJX8hqx44vNuoyo24F3m5qjU7o
6FCzvrH9pKWP9920ZGm6lfxPzagcKD44+6vRKFzm1YpyfRCCXMZUW+k6MveI+AkNJsXOllB0szOOJaagK1l5U76l4DajrWa3qHR1
gga5lA8mfj56e8Nkjms354V9UOIpdMOqyle8HUabk0A+JkZAswGaCdCnAH0a0OcAjQ9oCkBTAZoA0OyAJgI0JaCJAc0KaBJA0wKa
GtCcgCYD9HlAkwP6LKBpAE0HaBZA0wOaA9AnAM0MaAZAnwE0IaBJAX1USnT9kHRNKaHlkmxutXKhOqf/ff1eI9UG3UXvit2g23e+
smX5SdHJBz25F9HJdqXp+VR8lzb2jlKWwy+Rq3fVNHsfL9N2vg1Ct45fNrxzkMDoFFRs5iXzFPG0ZePtrkfbginwIfFkpPvzD/Ox
8pXzs3qKP3X34LgZDDeH4fdguAXAtflwma6ZV7BFI/MTQvOT26QwnBiGk8BwMhhOAMOJYDghwJ8eXVBfVUpTaDRZnraPdMYH99+9
jvahJ+LTyPLHYWQcWvy94PGZ88/c2lezoH4K5XMT5K1+cxrgUUTypqE4qD3D68/3Ik/AcPL/N277hxPBzA/un68XfZYZwu6o+MhE
pB22njUE139kyZWbnsYP0ZqSqva45oOxKczyiWE4CQwng+GkMPsX3P4bmxuHVz5t44pXvnD6csQ12MNwO4Dr58rwl5CNqVR6sS8o
2IdogtuPif7avrBYiCm681wv6IzhGsjD0wxEi732VcvoIxyt88/agpxRiHdn8FUlour+FRo7t8JWkOuXGUzGSLkhCzA9pfolX6pB
fiJBjkxI1xPl1zUbm1OFkwG5nA/O8YeKlcLTDHzVn1HnFkG+b1JQYpYUoVDjh9/iuZh4HeR5Bof2+1w0iEzZZ2NuB9OMIO+aKqQI
19FDPo12YY7+abcEcortq9WaP/wUYq0GYpeGcjJBLhXyAw/7AoELSEg8r+f1ZR7k0exhjAgZMWTGi+kKafuiHJBPJGwbVBnbKLZ+
vli9JXn2IciHb7698fxOt4L37CPqlo3XP0AOft8EvP4JJocm04RZqGMTofPrwn4ZAcz5B57fON25xaB6feVmDk99+f7S9+D5XYrw
knPODsElmuzs3ub0TAHXT4T6RoRJoyKqjMq8JSXgZxzIn0gU+H60Qag1pXUHaCJGv4PcT62rH8mJL193opVj3anM86/9i6RYo3hq
jouq67n7eLb5Kcjr8pgCVDL55cNONSa81Fu8BPKrZu5e0RkbqMhEmldEXzlegLzHnrntbEq9YvlKeXnYBiYZ5M7yjgWXOw2Uspy0
tuWT+AVMYfb/KYCD368hhjm+4P2VsSKUgptXHhvT5CpeVvV+hQCGE8Jw8P4z0zSZUvjKVj7rWoOqRmNcBrh9aReohxDaQcoFO6Yf
k1jDRkGuwhWb8qxwTy01WeEr7nnKDshleqwZgniCVb1RuUpep7g/XwT4+7pTDo+HH8hlybbSW/V/5QLnT/hRV+gy1YGtuEVAOPYk
JNsZhjvBcBcY/giGO8LwxzDcDYZ7wHB3GO4Kw71huCcM94HhXjD8CcAl9AQR+mtd6Nhl/0/3hWJVweN/xqGhYudwVS38dz5VQbkO
K8hf2am27DNMots+E5z99kWLDOQZWRPzuq9HcXVrEkW1hbJeIPd0sZHvph5AFnSrEKK06RJBfkpx9H378xsKYR+pUTJRkRUg1+ux
2zJ+wq7UxO3pXBWwJwny7Z2NaF7hl3Kx1x8nZ7aJUoCcg0xUJ5qLCZP86ssMycGvKpBnLdHdZyN/jWsOG9us6Odv+ev5NnqjfQ7j
qeZ/T9/nbMgLOZB/sX4Xyd8oiGyKuuLG7Wh2BHKiRPuJzYgNVBSX4Lg3o+ckyL0/BvsjTK4pVdp5FqXxkq6DXM2z/gpR9l10dbxQ
1bNI9w6QN7B99+ouJ5UruTW4wHzH3vuv44Prq+XVq1XMHYyVOVfvZwny4vrMbCyBHaqoXYW/6+PnfpD7dpokXD0kVc5K+Dpe0m39
1/OXxCHzMPI3RiWzTvbIkEzjr/rPWz6EZPz0ETLfT0SQpZ78Ecg/tFioJ075q4TdYGd9W8FwF+S6XRVpbumVijXm73o2c99cA7lD
Einhp4hoZKvJOLt9fdRfxz/X82BPcNRfKUTVkjluN3cF5HfVE6T61i3k/KLr7UXth/lBXnNZxbR6/hm2IvnJY6KE+y9Bfnl72u9s
UrV8Al2vnnUTw1/1Ky41m0FfkwlsoNY9FapPbg0gL1TO2SxM20EEryXO7v/+NANyeZfEM5gHz5QLz+RpSO8QmYBcI8r4br56DrZx
RnVEp9c+4a/99zVM5tvEPq5eR9WIS959CI6D74+y3J1GNMYflNOOoqlG2K7/VX/V8t1PcrvdoOhvYsBi2s4eDPd8sYDh5jDcEobf
g+FmMNwahj+A4Q9huBUMvw/D7WG4LQx3gOF2MNwGpv6BBHi2fgFp//f3qPQPudcinjzz/yt+cTfTXZb8NDa4VfmdRj9jOchtOw5D
FENuYDO+RjWt0LHd+ev99HxKn7VHg2rghPN9n4nYv94/TDZnyWVnSFEp50jOu9Mf/FW/TD/Zr6OYfhcTZCPM+qYgbgPkU0QnzZ96
O2OyMn1ERWmf8sDVv84APKQ1fMpR3BubbH+9i8Rn5q/7F9X36e0B9Rz5REbEQDQTxgjkcZLuwRlHyygvc55TetDgHAIYTgjDwfrp
9LUdvFZOI+UmCcOKxtYBQhcYbg7D78NwSxhuAcPvwXAzGO4Kw61guB0Mt4XhD2G4NQx/AMPdYbgDDHeG4Y9guBMMd4Th9jDXF/h+
HfysIhHzYRDjq2pO5vjLyQC8fvDsJSNtOx8rVE7MPTYYivorPnefo/T5Ex91xfgy54Vmx8N+uOtbCYafh+HKMBx8Pz247a0uLTqJ
8s3uKB22uHMB7vkaAMP9YHggDPeH4b4wPBSGB8PwMBgeAsODYHgUDI+A4dEwPBKGhwP8PL/FQ3dPSrXcy8Mv+c0D28Hjb+FEH1lG
zomKeGOiXV+xmARy5Bee0EjiHVTZIOKSBetnZ5B36PTEtwugkRnjGT0Ei/V/1Q+nnKvtbJduyWXbemWWOSz99f5IxpPwe6o+GRMg
FM9IpZnyBeQPxKdouqX6Vf2mVqVGKtX/er7jq4pM/dhTUAulG+Eq4L8XDHf9KYD1izG5kScxtYh8woczEwIaT+DmxwL8W9yXvsVi
S0wxNu1O8Q2uub/qB67XlmRPPVSs+u14V1mmPg/kvdvGs/OKqujk5DsvRHzj/no/455oZvy1tqFYd9pd2URiPQvkR9YMm1J2CMVQ
XNllo15y67/eXw0677YlRKIDg56nIdymT8NtnwgMZwLbP8ot7D+yPlTLY6/7uEH9sfiv+B8pV/o9UUE5n4ofvvWFw4twv48B45sP
Nku0BZcVMq2Rxo0Y6g9/zY/RerHb0YEotNoIIzmD91f8GYyfnoZ5fjyG4R4w8cOzMO0DfjDxSRYYzgyzfPD+GQO071AA/CHRl04Z
wmjVVoOJuIsP2jAEMBysH+7lerOdylWSa/x6ltCiWM4QnB/8Hjg1wH8UNV1gn36pVOm2N80pgi8KHr/613so+bxAtVhfTV7W1Oi/
2pe86w/s35YuoSq1q1Bq/ssupjC/D8Z/we+layr93+c/CcangO+ng+1rtfZ+suVzVSpedi9kV+6vvALXj7jkVu+vhBVMWk2mCbXP
5A2QL1Pl2LCOpqtka5mKPuLrEILbvtMwnArm/KUEzy+PDUrTg1GaHOjA77GvfwWPvwz55sdljBHCJyhHeuJriRXc+tGB7R/6w0j9
XRJ0a6Be7xuuiEZTmPMb5OD36cH3k6nG/aruo0mVuNfBN9FhXu4EMNtHBLN/wOrhbNyHe4WUNir1McRXr6sRDoPrp7TyRUEgogwR
1v5S82kBnQDc/Qnc/8K/tN6lM9qhS/BJO3+4KbfA7R8zmP3PBNO+Ae4fxKfrbIItVko+lwWGmH1TOUlg2q8YAX6obJOj6JAs16a0
yrxMS/tX+53774eNLy9dUg44wb+Yj1P86/lvQ8/NJadjik6+mPQraSuu66/2xVjpsPUmX+YUMWrhRdqdVZD3y1p4aI8WKTSzB4+m
Drhe/Kv91cja2ognSDFTlf29+MqgL8hJA6nzPpA5o9IPrZOTrPXvmcJsHw0MB+9/2+vhm57iz+UyCF/NBZIW/bV95y06DtebuNRS
xbKSzjHsHoCczYtFsON5ICbjhf1BsLdSIMhjsIVFLJIpqvWcj5UdRHL/ev5jZgsdaQ6uqWSRzDwhvadH/1d88KTm28/fryiV+hDM
FRtGiYC8ouvWkokgh1x0RBVb6KbJX/MTcot1v3TpwaQMFkQI/HJ/8Ff/hpNOr/N61tC11xvcNZdHHOCuD/D55ZgV/sBQugUVZEN+
4d0chQ1c/wlimOcrK8zzkwOs30yuk+FXv0AlR40QEmz8UjSFmZ8Khp+E4YwwnAmGn4bhzDCcBYbD7T/w+UtlihVmUp9WDPLWRuJe
vPyrfss/iJy1s4ySq7H/kSl8UfSv/k0KLLnDRppJmGZ5WQ9vrYt5pjD9Wwhh1o8LhnPDcPD3IwFOCTM/NQyngeH0MPwcDOeB4bww
nA+Gs8FwMxguAD4fL+fqpL0ao8k8+ScfJ7j+bmWrKfIJHujiC2ZO/utOzHDX50UYLgLDRWG4GAw/D8P5YTgnDGeA2X/g/fFxO0q0
yEsLHeS18BE/uHUE7v5MB8MJYDghDCeC4eD6t3pFvmMrD5bzr7t2yIK5EmMKw81gln8GhtMCfCVDqOjey9OoBGPOB6+K1M/D7T8q
GA4+HxyH2dMShZqQNWUDwpK3Cz6C/duCnqemWKtlKCYzrRAjORD7f7XfTWQMvSKNRBae3D/d25xmCMbHiQtSmR9H0Kg888gnf8vY
xAIeP5ntpCiPlCJ0+JLwad4C1Whw+St98xTeTI8Uy878eh1JXPBX++kBax4V1xijctlFvdu6M9ircPvnFAwH75+Z9/3Z8SyblOOJ
hW6xqJgP/BU/CBls2Qhbkktl7YlyvRLaC/f7NDDXD3j8ymt+bYbtWik2E+t8FqpoWLsHM78pDAfP/0PPVdrgNUVUZfpgz6aL3Hkz
mPnB41crtDqbQDKHizvKYnfOu1VrDjM/3P0JPP9zOVrw0K3+iMALReHOP8ieWMIsnwuGg8+vy45H94dSezFeR8qGZge6jmD7zw3+
079iD3ZVY7qI+hWrdvvg9i8FDAfvrwOTmO68DDK0z6fydL3ZqVG45VPCcF4YDlf/YAfbJ6Q5HwjTFytXZxJPuRxaO8Ot3wmY5dPB
cDKY+jcLDAfPz2hg+eQwv38GZn5SGH4BhhPBcBIYTgjDBWC4KQy/A8PvwnAyGA53fChguCAMF4bhQjDxC/D4WFKknRG6cIj2ihxn
fB2mKEkAMz94flFH0DapL7xWDqAfZnaboF5RO5JCs+5qqGYM+okUluKsrrS6Te15Gyt7a9ovsvWf/upik7NwomxONffUK60f+nFD
mgGjnkeUY4iKbAqS+4FOGRyDpDcRHt+xNSWC+OLh+Dzvharzr3i2KDfERJ1E1WY0ez4wTr4x5YZpdJHMpeRvx+/r1CzCMUvLhV3Y
pvKJZQ5qcN5Ge1m440LfSeE/6jFTETxByejZ2YtK5ty5dCfvruDHD2gV2VZ2TAEaI2TD8SLoFmqT/UyIu1IVT9bTBddEo/PxWSzS
wgWYLD09CwEZ9K8Pl6of8rPyIisvzH7+RecpyD4v2jcjn6ycaDEQmRhqL+pK6+EyG0EhH7JGs9seJVL99VWqB5uHKybWR8PrO8MF
ib1r4SZ83oXKeXw/jDE89tHrtvSEH2TG0Am0tJFC0wUWutwjw+7a93B++wJkhx9PYPJfCotMosPV6uyYwzkKXcQGArw4N32uKAcS
v3t36nfMD22td6xvwmJwuXZXruQcXf8aLWXtLN3rJV+9c+I+fbb+TubZc0MD80tqhY9jKIJUyAwEmR/iqzLfUwo4LR6wY3lprY4T
p9T5202xsvazbo2Zg8jWraiBUXdiXHXfcidSUsU2Zyhll+rMslrwGQ6/R2I+ljIn0htFXxsgom6/MY704/ermJwoOkc+Ipf/XEM1
SU3B3dgqDvWcXA5Ry32ieWbesxD1UfY08zk6xXjebv0nsXZurtdY3xoenpSrTk6nE9fKcDKQFTT0ic6VC18LI+r4eldF692oOJvp
I5WCStptZMdeQlIyBiGapiCXRxgodlLvy05AZhinVVezUmZdvi/28EZeiG3+uwcdb3ANwW2V970wRDOYGekLR77y1fNLnufiED3a
1Afc7bMOqMIMdmYm0vFu7rv72deuymMj2JUV3/ghmM4kizK57l/CZheMPyFGSThUjQ+4qFiYoMtjR/cNKzh/BVJVMPZX3ldqb71F
MRNjc/dmd6c38soJZLITbaLJ7nP7JCN2WsoX6einS2WcpEkvdj3ePX70vIwa+UxMZH2CECN8sJqR2+QZjKuZaMwQWhk1URcjekgv
b4iuRC0LPKLKXEIcPjtwrrfElng7Exp/W/7kdXTamsYVyucp8Wd8Zs2TjgIzIWj8eeSfeKo4wbbXh3roe+bSf/J/GpZkNKpL4cm3
iF9YkiAK3csH8iMbxaYEsSWexjZScn3on1/6JDgncFZbclCx7iqfXhCd9MuAViw91dk5lRTpN/YJSp0NpgUyjqtUUD4z7j/5xr83
GdNrWEO//+zP73M8T1tvJIX4+T/cUVfryh07Y8V6X4HsQLUN77UI3rCn10dpwir+TE9dFBsnBX2Pt0URWh+rhR9g/vLbJUJnHmjQ
KtWk/Uwy3uNPQrQl4AyjofwX49D0yp8u49XOYyQVx2kSd6HpFUaqc575rf7Gi8H4cq0bzt0e4PerHbhZ87lMKZuj+4P4pdmF797e
r4PPf1QqNjFp6VyPpehoJeTcZPZBhInwXclESuEaJTawAYVOiKYgSsH04OLILv8W6xNG9rhCZ881lxMXSCimfaZLVtYxAfXL87tn
ho58Ojey5kxOKsY6fgnSkDn0ShS32q0uf62Qn6mP+UyMelJiequZ6FutaoQKjxOTuQTu2+4A0arBvEpLVJSvQrfXzuJ2zzrSjwz5
bNuKNat+VkkSu/3WTF0RU3UxRu/Wcydm4pFoBcIiQ5WayXA+vH2SwpMyHb3nVn8rlXbX5l46pRE9sdRpW3FIq1RcUh7z2/XjkJJG
TOgQXxmm9e53JOPYClNN3q3gdCd1XAQdoSKJPZ5Msm24VVEVGtO+K7NPHHr0k1P4/mzv9AuEb9PSjvekKGmSEn2wBR4dqiGF7fHP
lmuHY/SLkZonyRXT2NBbDhO2uTyPuSVqfQuQsWllfqy0dyTvfeEaTJPUVs3clXprqUXJn7mKabaGxmPXRqdx8DQoSka9dR/2FdrD
BFCmLcYNB9eMCvnInOhuUol+7zpRNlLWU1zkSeZqW44MTSOTmBYxNvw509vYpiqmUPIdL2xH6bzMLV/OzVtDH1D16Vi/jAwTjlXV
ntTeQD5sXLNKZt7luo2HBpJ5bGl3saE3OuXOjn76mX/tNca3D08h6FrkcHi5VRsRpuNlDf0NbIQSrvIDj3s9p3xZ5dHdFfn8/EKp
Pv7KlE/1i+bnprlVAm+jjC6EcsvmdFqXCJ6UUkmYlPho28B4A6U8fouNpE+uNjh9cBfbfTV39V7gXYEK5dLwEvWFa59dZMbx6DOl
LVFxoiX8shK4zbOPbgn67xHJJ8qmnk1atI7EdopXXJL+gqsjeyTpc2BOIYUdNKmUuY2skeup5+lw4Wb/RmP7ShkfU3M7htyGtUBd
CseU29JPpBibUCabqeDpPqJB2UswpYAtb6mxE0x4LejxkWBZieULNnBYmoLCkK7ut++wWNFmmHKA7oR7oSpHUz+XwX22dH9shjz0
gQvLSgoWD+MJB91bSvF5ROLzmxXkt10T9d5fp8FWSt97ICBgVZw1pPGdvMlbsaKCqrX2uu622/7G3RfZZ7F+q/VmW+tTYkd6KbGt
kU6qOXalCvFMGnfZzYa9BdEa8rnk81rG2moN2jzLzPZvTVSybyyVWAYttu+dZ+4Nc6ZC+OlKa13XtPS76O/zlkFKXM6nnIA3w37Q
+VLFadZRYm21jIgzwdu/takKgjqJ3btD0XU3xBPdtFlCjbTsxq66FSr5OXqPpXBp9KvdvX+BJeahatVD0sMK10icEPuQlJv4GDZ/
8VmN5SLFeK6OW0KdIxsqfDm5m4aQVbcVRfshiJFfOZ+yUdh60dMm68ZetSPxNK7l9bre+ZtCiYKvN8vDEyrlavToKPjTC0xPHkg7
dxusqsSwzLqLkXBmRJyj6+bLYlMsiYmMMdyN1Qg0WHzT8PCOQklPUfEJTcmiLqc23yN+EWX/eYE7zr+oH9a/FHc6kt5AZvgv3A1r
o8/w7QgSV1sPxaWWSKpoTPt5Bv/ettzXd8LFIrZm+YUVokkJKU5zrjWopiUl3RvKrjR7Z59YJjpOptbG8cT64Js7eY6rH4bTIFy+
7qOpY1QASZLRN7qAJY9f8gWuF/JqTMSLfDgklH2/d6NLaYqwKGMBv+y3EdHVdmWYRKRrW8O47rZzEast9eKUSp286xO1shzadu2S
pAppM6zvQ+FcqhYGdpNEJMX3hd+osFtxN/sEdT5rvpOp6uS0wqWv/+jmVMqY1agnifSZT1INiuX007rq8WrDzpq3mKsOE5H4NqkG
v3nodyJW9p3wWYWWvPhcxnADwtGe98SXz1koJX1x+HHRTmL7xK/DEMvcWfmk0Iue3zMbiqI+3dzWKdRDpRUE2ArubXszZy58zflu
gC01ix+O5RMPdH7wVK7i1UvVBgGrg1vZh6T0gxccR5VPqCYcVXL2LFcJqvg4sYRyfFBrGdr8vuTIrpb/LqmZGTeBzNtZ7eAzRXqh
U09QY6RslEoT5IsN/RBvZmxquJ7obmLSlKc/h5pj3RuP+u8cRrqgc/MSKkREDRnTJG47Iceg7y+T1n6LblumkejuFAkmDcclGRXv
MopUFOM5P6F1+Fc+ybmRm3j/pfPZT/5bP8eLIv235irYiPg8aiAfV+/485VwNnNU1WroiOYITf33P/ktl7g3zebdqdFN6WN2fagL
i2vKSWv7WZ+VotjtkPrmEgZge6jIKbJV3EKyUiExFZf788t7Gc8OGJz7DJQaxZ3FeV3rLpsa3/qcyeOv3JSMiOn6wh9wnYH6h53w
Z4WCpTs76z7Bk2b+zMtvSl4rZtiqhvhxTHBwhqXKBUVTYgPlSiva/TvxZH/8NjW624GMpxzQ/9DGt8itKF0fpJeIreksOHro0tcj
Z391/s53FbWyjhtV4VZiUTEWqr8bL79U8xf7vey4drQ+7u+xcZnsDiYGWXdeYQuBvMQQxWvSG4d5RqPHtExSSb2H3Fy/d8Cp2rwb
p0rsYLyQx7Oupk2Uo1bF2v1WqPJ3GsnZT+MKsxfVEsRnMwh+mpXfiqpXNvl0XSGXfAfFZlQyqYRCXeXgU1LV5ucQFRcWEwbjxf/j
/+P/4//j/+P/3/D/3/9BDST4x40kc/j/sZ+gQgT5x1YUatyghPxj+wvqKHAG8o8tMxTU54P8Y3sJKmjIP7YYqFhAvjpkDaFiC/nH
1ggqjpBvAtkmKCDrAvnPIbsDlSDIx4OCyARQQ3Uc5FNDVhzq1JAG+QjIvoc6MNRA/hzTcfIVPLyW4+VDtg4q3cfLgSwPFEQehHwR
yD6CygTke0HWHOp88A7ybSErBcUb1o6XCdkqqBDNQ/NC1vUStAsg3wuy25JQ/1jIx7t8HAeH5oF8EciqQwUB+cf2NVTkIX8Osr+P
2fH0Unh4L6CiBfkjkF2Cignkf4Psmyt4eKbH00P2B1Qcj6e/ioc3CX05y+X4/5D9fg0PL+z4/9fx8DShUgT5JpCtgkrN8XpCtl0W
ipcc+5AlQUDjlCCfGrK2UJmA/GMrCQ2WmoZ8BGR35KBjebxMFB4eFirfj9cfsklQh9o9yM+CLBkO2vYFaDmQ7YcKB+SPQDZDBcqb
D/lZkB2BitTx/yGLpwrtB8g/tiJQQUP+sTWBijrkH1tNNagN8diHrJo6xCBfHbJpGnhQeARaJmTzoeII+RWQ5dKE9sPxciA7BxU/
yD+21VAu9yDIfw5Zv5vQuQH5UZD1ugX1AYb8Y7sDlb7j9TGB8lZAZeR4WyCrAwW1J47XAbLkUIB87fj/kD0ejPn9+Lcge9yxYO/4
/5BVhxq5qBfx/2NPQwNiOCCfA7I9UJGC/BHI2kMDeeQh3wuyG1BRh/xvkG2FBtiYQP5zyFJDg3EsIP/YXoKKLeQjIFsCFRfIr4Ds
c2hAj9/x9JD9Bg1uSTteDmTloYE2FcfrAFlWqFNx3/E6QFYUGoA9d7wcyL6Eytrx+kA2yQvaFsjPguxDaJA46UfoHICsN1SoIT8K
sjTQ4O8zkM8BWT6osEK+CGTVoMIB+eqQdYA6IHNBvtdxR2RoMIYM5B/br1DBQf43yB5Bg0BMj/8PDeYghQY8uEA+NWSJocEXYcc+
ZM2hgRR5x+sA2Qho0EHL8TpA1jAGujYh3wSyHLF4eB+P1wey2DiorfJ4HSDLnwjdZ5agdYNsBFT4ID8KstKpUH9OyEdANi8N2keQ
XwHZJahoQf43yHKnQ/v/eF7I3s2AzjHIt4Xs90xoPSEfLwsaMwB9iyjq+P+QtcyBrq9jH7I+edB45+PfgixtPrTPId8Esn5QmYP8
Y/sKKp8g/9h+hMr349+F7DZU9o6XXwDtV6gcQv6xdYQK0TL+f6wzVKgh3wuy+oXQsYB8E8jehQof5NtCdgIqFyD/2LIUQ9sL+cc2
4Cm0vZAfBdlRqOhC/rF9DxUTyJ+DLN8z6LhAvghkw6FiC/nHdg8qjyH/2Fr/P+19DXwU1bn32Y98gChBpWJtay5tfxfR2ojelvrT
GvlQeQ2616BYe+/NbpIN2bLZ3e5uMNi+1xAut6h9Lb3VymtpDBEDopdSQLBefzQVvLW+NKZKlL63TREFqe/7hlQLiYDO+zxnzmRn
Jzuz83H2I7tz+B2eOc/OmTn//znzzJzJnOfZBtcRbKOc9TO4jnB/kEsgb4BtlD+E3AXbKB3bgWvYRnkN5F2wjfIeyC/CNsqfQd4P
2yjfgHwAtlGe/3PAA9sovwP5D7DdC3L+DuAOtlEe3A1jGNsPsmwPjKf3HFQ++gsYA7Bd8QLYUsgzYLv6P2CcQP4CbHtAfhPyLNj2
glwO+QrYjoBsg1wF2yhXQ74GtteBfBryXNg+3AvH/xX6HoLrBeRTkKtBbydCw2k7IEi4ex6T8AdDx3nl5Lw5k6smecsjZZ7SXne/
8/Akts/2/2B14F5+IWQchyiVv38OdF9mv6McO4d0zvISUv6Su8rldUYccH9wlLpI6TxnlcMra8e0SWSa40KS3BLQlzhJyb85qqic
oyEnl5DJjgeJq8rpdUSwzZPJBY5vkClV53gnRyZ5yntL+92HncOOMjcpmyPuRdt1RNYuWueN8XXkeCa5ySTHYgKtjyTKDyXK55SS
cxwPEOmoVHduGTnX0UhKq0q87ojL44Qx6rjknDWXuC5w/K10tt6y/pLDrmHajnIXKXdA+POIYpse+9bkY4+d8+aEnrbp1kSbKK7/
Go9rcimZ/G+JViVxI9+Wj5lUEvvgdegDrLNDVuclOWfTsD3ecWXa797x/X7JFHJJcz20+9fj2y31+Ri2aan7TDp/xSRS0a3cA/R0
zNyUGDPgJvNi1zTHEqk1vSX9rsPAJ47XemSTjd16NnZx/MyTjR9s1w5ol/Iak3M5ffKd011jrRnrdXod7khmQcR2kWMcNqpvGY9Z
zquEf0oZmfJSeVWZtzRS4nH3Ovtl7ZTswUuyaxW5qk/BlRLrBZO+eIFrzHIwpqSxflPyWJ9aTqY6FhF5K0QMj5LU2H44Xo/nr5ed
/+LJ5GLHGce0qgrv1Mh5nnN7z+mfNFb/5vH1ldfOxeeQi5unw9i7YvzYk/cXXiM7ZNcIPc7fJo4jt2XybTzGHewYtE3/qIK1Lj1W
ZRukcUXH7/mJ8SuNO3k7lHZf+dtF5eSitWVkWlspmdJcQspg/FA9jpEo2lWFjZhWvnCaa0oH68teVz9wgMfuZsdTcpDKnsj3kV/L
JMU4S2d75DZoDrv24EMtx99MIX+zdhKZ0VZOKprLoM+mJ9vNyW4yudklYpzkIpNg290h40ueZW2cyOkVmQeITRc5ybpSJ6lwJHQv
gu4Q6GbJdH8A3TDoPDJdcIaTzChzEq8zofNcDPXK4XjuhK4RdIcmgV6mWwe6YdBF5Pt92knmTnaS8tKEbjvo+s9xpsRx9xRR38Tk
Cib/lclHmNzE5A4m909JPt5BVj6u0EtxDc9ncjaT156bvN9/Y+W7mfwWk//M5PeZ3MDkLiZfYvJ/M/lXJqecJ8oZTM5m8loma5hs
ZPI+Jh9kchOTu5k8yOS7TJKp7PhMfoHJa5m8jckgk3EmO5h8hMlNTL4wNZmPflY+zuQok+4KxieTX2ByLpPzmPQweQ+TjUxGmLyP
yX9hch2TnUxuYXI7ky8w+RKTB5h8k8nDTB5n8gMmTzPpnMb6hckLmfwck7OYnMPktUwuYPI2Ju9hspHJEJPfZXItk48w2cXks0zu
ZrKXyQNMvsnkESb/L5OnmCTns/Yz+anzk/urkpWvUegXsPI9TIaYbGfyESZ3MLmfyYOK47zPyqNMnneBKD/D5JVMVjN5B5P1TMaZ
XMvkI0xuYnIXky8y2c/kIJMfMElYHL4pTFYyeQ2TC5j8ByZDTLYz+TCTjzO5hckXmHyFyUNMSnGupfiqFSxO7GeYvJLJBUwuYbKe
yRCT9zH5L0yuY3ITk7uY/E8mDzJ5jMlRJqd8KrlfPsPKVUzewqSXyQiTa5l8hMntTPYy2c/kcen4FzF+mZzLpIfJyEVO247bdty2
47Ydt+14AdnxBaV3+JfND4Zj/lv9K4mHlqJ+XxyLS8ndWF7gD/pZuRHLC0OtLbTUJJXu8gVb/UtJG5Zvj/hD9NfVWPr7Vn90JfuZ
/Ag1tf64VL6TLGrxLfPXBGLxOvGkhHxbprvDHwn6GvyLGsIQRNp5sz9eGw83LL+9/lv+BnAn9jvULPG3xRe2xf2huCccCMWvngOt
ctVCgxvi0n6PQpnuNz8cDIObsf9BKNxbfKHGoJ90kvnhlogv6r8pEPQvCbT4yT4itmVBIAr1w1GAQg4yHe60lJxmpSXNIOBvVBc7
RIrmRwPxQIMvWAv1AtDmzzG9WOt6x8JQ3B9V7kTudUinXhKuCcMvYy1pk/1SuzIW97dQNVkN+lAjRUEepts3BaKxuHga8jjV3AaA
RcUxB/AEIFsAcE0gBJq7kDn88cZ4PBqob437YwvboOY3xutBG0dtjS8WXxiNIn/foeXwMgSxIBpY4a+FnUPLYNejYh/5ovHWyKJQ
U/hG8iHV0KYv8Df5WoNxitB/mw9xfNaFPRhoWD4/3BqCnrrPtSgE5PiCgfvGcfmmq8bvWzFOTUrdi8MrGMOT3YvhDIF5K6FrwksD
jf75zb4o+Zn7Dn8L7CPvz3AJjIk7Q810DDQubGvwR/BwcBjoIXJ/SW3Q74+Q7pIlwdjNbLyS35XcFQBkvqAnGo7TkfWGpKGjHObb
JUt9gfhN4Wgt8BH0swFYXio1ZUl4rH3wp+i6uvl1sYi/IdAUaKgTWwLs3gH6Zf54iy8Q8kWXxUgtlAPAij+0gizB7XB9XVNrCP5i
6oNSzB+v80UidfGVEeCzQdS0xvzRFl+82R+N4vVU52toaQyGSBtstcSW1fnbAtD2B0hdg7j1Q9hqjgHl5FHYgnESboRjvUjqoH4I
3H7+F6lrEnWfddCmAEUt5KuwHWuprw/SK+AyZ104RA/3PZevPhyNk/Uu6KVgGNr5lEs8z9OupgY6ZMkzria/OJaedTU1BVtjsPhv
t6spDJaD/MLVFIHhFG8iL8JWazxGel1NUT/U+q2r6V7ofdj6yBUML7uqinzsamHnKHG3+FsaIitxPMAWdjf5lPvbMWzJp91wldLd
vuiOBZaFfPDX4LnuWDwK+9eBW8TrcDsIpyY34FaooSVCbnPH7hWbgXt80x0P3xsM34v98w+43RqJ4LbXvUJqLIm6722INfjiuH+c
bsNhSCvdCgeD5F66JZ7xPtymZ7wft0KiugO3ow3NUbIGt6Ap8Idc3IqHl6M/0jrYDNCjvkW3G1sj5PySuiYY+tBNl4IdE63SolAs
7gs1AE+rQLfEF1u+2N9yE1J4DpGZgSXhG6PLVsC1sJfU3oLXDxjuqA+vAtC9DjpmC/BCBs0fmCYcbPRHPTC6QPexqKvFQQxmi/6E
17d4ZdY6apv9weDCNn8DWBI0MEuSNEvJN8VyHRxjzOjHyBRyI9AbalzsD7UuJYExa+yDTvf4or4WOHOEaXEfHONiyROOtEaoKs40
S8EShu/Fcz9FwACJRbh+G+AYPwcNkBxeKWrJHiKeY164jZ3mBdDEIr54Q/NifywGDYRaJ8jCUKO4I6miljUYgLvPHXilf52WW6Mw
7Dxh6OcbsLxgPplHpT+2PB6OsJORm6kuuGwRmEa8B0AJW45Fxni7qGMn/h6WoF1wLrLbIVpVekObF6XXz1uoEw9eEw4t88SjS8lg
Qkfb926ijPfDGn9oGe3HEieMGX90rAFgSUGzAuxwI3BIq5JqZ03Y1yiCW0rm0RLemJeSBeJ2i8iP17nYx0DSO3KMBJ0MBBC7lPzA
CdQkYJF1tPz3rQFJR15wwlMCjAS4VQZ9MfHOdAh0YGli/vm+SLw1CmP795IG+H3HWdsA4zu0JCx2BiF/dtbCCGL0jp3sA6pNnPsU
lONjR3Tic4IIkJyH2zeFG1qhFy/BbTqqqumTBNyC4cpcjNsKvj0JHe3/OxNl5BvO6HPVNofvlcbAfa4lUV/D8sVhsNgLV2DDvyNq
EgOZrEJNKBakg10kiDzuujPSODa64e/zYLcbA+G6ID401QN5cPWdJ9eFwHzXQQ0ffkam1IPdBsauIFTdKF4SEN9ILMOtqO5bYWA1
Xhf0r/AHyZOintrqXnEbH4Lo0eHmgzfYmPi+mv5Gb1BRWDz/GUcgFv7aV75SVSfeBL44VkYDRltDzfwVCX2MHrkxEBUDqEn6APww
rlnk9qTfExWXJPQxbI5/Of2R3DWmD8GzSF1cIrmOsgHvE8Z+R6iS1qmZb1xw142eRVfPubIxSN0JXwg6zPNvXzx/SU1CPwt08nzz
gkSl66Cc63zrwjtuWyhrrwd0hZZbYisaonERYSOUMYeD/jHQbVDWyrW3LKyRKPo+lAsh31m78A6JgC4oW8nBQD0aAGkI2YlTgu99
q1P9LdOhoodv3UR9T+rf7WQnO0205KbxHmCNRDv6zTrsJO3oX8rjIu3Uz2ApaU/efzr9FuI47O8UPyZsx/ozQKLfDfg4gh7nFpDo
BwU+9GpHfzJtINHvyjqQ6F9kC0j0s9ELEv2FHAKJfnGGQaL/pHLWjkqQ6O9pLkhcsuABif6XmkGiH0NoRDv6G1oPEv2+bAeJ/mle
cSrb7YDvFaF9peO/hkR9tYreo6L3qugjKvp2Ff06FX2Xin67ir5XRd+voj+soh9W0ZOy1PoKFX2lir5KRV+toveo6L0q+sg4vYug
Pyv4fLId44pUgsT4GnNdqcdHu8px16nou8bppxP0v1XuJu3o56sSJPqjmgsS/V55QOJcohkkTm7gomnH6cB6kBj3YjtIjI/xCkiM
o3EYJMZTGQWJcUcqSkg7xqebBfI3+LcWkK/iHAPk/8J38iAP4Lt+kL/Fvz2B7AP5PMjX8B0/SHRgfLwkNf7tKjh7VfT9KvrDKvph
FT0pVxlfKvpKFX2Vir5aRe9R0XtV9BEVfbuKfp2KvktFv11F36ui71fRH1bRD6fQoz2fUZp6PBAw1hXgEX6LzKne899w4vhN/N3x
n5LLa+uTy8NNyeW7lyeXe8PJ5Vnx5PK6tuTy6HeTy95VyeVX1iSXqx5MLq9/GObK82Tn708uHz/flVSuuDO5PPex5LL398nltZe4
k8rb/zG5fOgJN94vE/x0ufF+mvh9oxveeSRSV7ebyH2aPa8o9yvKxxVl8mRyeYaiXKUo36IoexXlNkV5naK8RVHuVZQPKcrDinL5
puRypaI8V1H2KMrNinK7orweyhtl/KO/2kq0pXTUV6o+Kf22nQjFnIU9N9g5j/LRTV8bl7X0vPOfryVJWToP+fOBpFyo5xfu+TzN
yvN/XniH5oI/f5GP/7LGT5JyYvx9NikX6vlv+J5As/L8nxe+TvO48//8Spo/6S4zlfPt/Lqz4rzCO7vErJK4339zdX7FeX/z7/9M
844dO1Lmgjm/Qb6585+h8xu9XtLxbZT/XJ8/7fMxpzRRz1/oWe8b9d+uIjU0F+n5M9WOiXZ+q0kYZvmsmGeJrpvoGwqt9xRqadWq
VTXt7e0CZtw2Wl+qa/YYyvpGjyFvfz4fQ+13PdlKXV7Zavsz2Qe5qstj/Fq9fvRev5/cD76JwGfYWQgE8gn88VSAv7kIq/ErUFlb
HKIOf8N9cF+sg3XN2pmOjo450Lb1IA9I7WTbqJuThpv1a9asOaY2rthv61Xq7jAwRncoz6v8Xd5Whkl5/PXSb4o2p8Qp8SLHkuLc
O7Q4UraD6eQ8z7Fiz83cn6zW19P+NH2Zlj8tW6a3/1avXh1JVd/C+EnizOD4Tcm53utHzofZ61c6xuil4t95e+EDkNXgX+t7b8OS
1L8Qcqkgy/BXxam98Nth2Adkr/g3bTL6Of12plCfWyB3YN/D+KL9xuSOVMc2ck+W+szKMeR2TsFFh3yfnp4e4cMPP6TzRpRYlrdD
iUU+1jdt2iT86U9/EkZGRsYyllGvZq8lrjAfOnRIGBoaGpdRL+2D+6v15bFjx1Sz2nUmP/+rr74q/PGPfxyXUa9x/jH8jz/+uLB/
/35hYGBgLGMZ9Wr4kU/59fnYY48JL7/8snDgwAEqsazFv4rN0t3/8mPI26Fn/KmMx7Tj/wnogamQyyDjx2Bob9CFLM1kfIZvyGge
dYnPNradse2MbWdsO5MvdqYQkxW7qbxezBxDaXPy5RjZrG+l/VaxW+XN6viZSEkQEvkjyKMCxvAFGwLvX4RLxYzbqBtl+8jr5Nt7
YLu+MZ7V6iv3V3sWTFVf7zOX2nEz9R7YzDGUY9LIMdTGs55jpLsWtI6h9zrS6teMvQdW5A0Qk2IKLPhxV4rvgelzDrzHGYZnmFEO
74E3btwo6M1q9fUkeX3lcaXf1XKq+vLjmjm//Jz2+ccn5dzHyPml/dXGj9766dqvtz5ud3d315ipr6ybqr5WVtZVu2bSndPINatV
V5oHtevJLnGNFc6v2sHOtN+f3XnT//nRZz/91g+nH3hz3XQBJZaN7CPppYxlZX2tfSSdcluetPaxen7EIv/t9z+e/k/K+qiT76Pk
6K2HL6pJOj6U9fyW7hh668rTvz/xqID5x6tbaZbKesfDUw93dMjr4TbqjNTteeyhsfq4recYyrrPdj9ag1nPMVLVlX7Tcwy1umrH
UOM8VV3lMYz0hZ5506/fEf/W9KPfiBLL7/yakL/8QHx2wYzPMW9D3KJ9+8TfX/vQ2Lyp4dHdNY0/3iOkynqeaXC/B145Ljw0MDIu
p7u3SvVx39CrJ8dlrXu7kfr5dn75M4HR8yufDYyeX14f73Pp6qe7R2rVV2bcD/eXj798qv/M91eqZq360vjH/Ubef3tcRj3+jvsp
6yuvP+l8mKRt+e+4fzrbIW932vk9SRM8ycXWwysyPtOMCtl/D3wROVgznbwmoDS6j6T/6i1/EdSOobWPpL/7PiHl7/K68n3S/Y56
rd/U2iffT09drWPorat2DCN1rda30n4r/FntP57jx8z4tXr9WH2eOTGSeKb51erk9zDSswzq8DfpeQfrCBmwM/Jn71TzEj31B3sW
0Kyo/2mtLD/nOzu9NMt1ns2vtS/a8pqglnGf47/6bsqMv+E+G949oZpxn//Xtz5l1ltfyh/8YRfNcl26+vLjjPy5n2apHpJnpL7y
vEbqK3O+1+/7YEQza9WXftfKOO6k+qmOjbnm2bfS2gO18aunLhc7s4/llIEgU2cH7Owy8fcmPfMjLTuj592jhp3RrJ/Ozuipr2Vn
9NTXsjNG2p/KzhjhT25nzPBvpf/U3sFmo77WO+h09dO9g9Zb32z7072DNlJf6z2ynpyqLn236xLnT0nZpZGld8GXinammtXJt+9n
PvpPj2d0v2dwZN/tAmbcRl0xfNuDOCXcylwMHMj7XZnxt0LHr4ZdyjZ+G7+N38afT0n4ZVXFyJ7ZnSN7Lhs8tfsy4dTu2dtG9lxR
nS/4z7y1uvrMQMe20wdXCacHVg2eHujoFP70gwpe2AFvn4g7OY/sudyba/xnBzq8FLcyD6zq48EB9nsq7GY54IlfFfsYBx2d1vFL
Y54PB7zwp8XOrgWr+NNhN8oBD/y6sLNsHf/sbTw5sIrfCHa0idbH/xXVevHr4cAKfiPYKX64L3C5ZwMmXhyYnf8YxY77c31u4cSB
mflvrrGb42D2ED47WH3/gffwMwdXDeUauxkOPvrFZZbfZ5x9c7UnX7Ab5WB09+URq+c6/WZHJJ+wG+Hg9AuXV1l+/h5YU5Vv2PVw
AM+Ne3mdB5/l8w17MgezhxS2r0/N9pkaA2ADlRygTcw1dvkcEW0dXu88xrzmtQD2AG0ir/mtnexkp+JOJ591eU4+7Rr869MuwUjG
Olg3Z3b32G7Px8d2DZ49ulMwkrEO1pWwG8U9jocccIDtN4pbmfEYZvo91TjINn4z/Z5qHFjFLuVs47eKXcrFjr/Yx3+x279iv//Z
yU52spOVdOKJiopjG1yeYz8tibz/REnm3n+cfrdKOPV2RDh5xCMIJ/Li/cd7Py3xHt3gGjr6E5cg5WMb3HuRE35rW05UCCff7vvk
5NuClKE8JIwc8eYcuwx3cnb3ccOvwJ7EQ4440MYuZh7XAo55Ney54kAPdnodgD2wjB+u93T4s8mBXuyiHbD+bIi2Tg/+bHBgBDva
RDUb+PoDLs/v1joHIQssD6JOw/YN5ZoDQ9gh4/4a2IVUWZUDwKQXfyY44IUdk6LflVl1Hp0rDt77ibuaF3aGX9DKmrbAMAfvVFvF
D88y23hht4rfKAfCqSOWv3/iiZ0HfqMcWO9/1yAv7Lzw6+UAnh0sv5eD+1gnL+w88evhAJ4dOjnN7QZ5YOeNX4sDnDPwmiMiBzgO
JB7QJuJ9wcyxeOMXOXinGm2dNOax3/NlfpwN/BMp2fht/Db+osZvav5TKMnM/LdAOdD1/oNk3H++cPYG0aXB6KWiHJ5qRO5DuU8Q
VqFcBS5OUKKrk/uHp36C8obhqWdRXjo8dRRk+9ThqcMOQegtG5562CUIh12jl/ZCXO1hx9kb2uGIo/BbO7TkLEpo2Sco74cTocQT
rhaEX+n3adFLQzkTVzuBY3yC3ljgmGcReWop7SfV038mqV2snVK7JRwSLgmnhFviQeJF4mmMN4lHxqvEs8S70f5K9DPt93z2E0G/
/cf1nLL1bKgrBhuhte6hGDhI6vcMrGvMe/wZXtdo47fx2/ht/FyfJV/zVHy039MprW0c3efZNrLPU50v+IX3dlafPbZzm/QN3MdH
d3UKJ35ZwQs74O5Lubb1ZY831/jPvvecN+W3gEd39fHgAPtdc223QQ544lfDLuOgM5N+rcxwwAt/OuzStUAy7NfGKAc88OvBLmXL
/U9tHT8OrOI3gh1tovX+91Trxq+DAyv4DWHH78DhvsDjHoCYeHFgdv5jFDvuz/MZgBcHZua/ucZuhgOwG0P47GD1/Qfewz8+unMo
19jNcMDD76Wh9SAZxm6UA3h2iHBYDxTJJ+xGODj9ssf6d7LvP1eVb9j1cAB9z81PBD7L5xt2OQdo6xTY+9Rsn6kxQG1gMgfUJuYY
e9L8WPT9E+Ex5rWuBbQHaBN5zW/tZCc7FXdCHzd6/GGm8IU0yMMXmJU1FPhdnJFvp2Xf0nkk7EZxZ8IfWibXj2h8R2qq31ONg6zj
N9HvqcaBVexSzjZ+q9ilXOz4i338F7v9K/b7n53sZCc7WbJDP6uoQH85p54pifx1a+b8RAw8WFL1uwecEfymFtxk5sX7D8Dr/etW
11CSD6Gt7r3ICa9zIFbA3Zf0XfUDzqHXH3R5c45dzYfSVn5+IsZhl39bniMOtLAnxoH1a4GO+TRrK7LNgS7skNEecOj7SDr82eRA
L3Ze/tO01lVkmwMj2NEmqtlA6lNItvYUt9V8ajDbN5RrDgxhF699rxp2o35FEJNe/JnggBf2dOvO8TfV6yBHHIw8467mhZ3o8Dug
aQsMcvDGQ+bWMsvTyafd23hht4rfKAdgOy1//8QTOw/8Rjmw3v86/Gdu1e8vgAd+AxxYfi93cqurkxd2nvj1cPD6Wlcnl7md2hjY
atxPBE/8mhzAnIHXHJFyAONA4gFtIt4XSAb8zpg5Jtp5tHVja06h3/NlfpwN/BMp2fht/Db+4sVvdv5TQPg9mfSrOVE40Pv+g9h+
Imw/EUXqJ0IZB6GY4htorXsoBg604l/wWNeY7ynT6xpt/DZ+G7+Nn+s9i8Zz7eiU1jZinHqzsdozgT+T/lRTxbK1EsuXN/5M+9Ol
/c4xljNP/Nnwp6y5rtsEB7zwZ8ufNu9Y7jzwZ9OfOto6nhxYxZ9tf/po5/Xi18OBFfy5iKdA2wyYeHFgdv6T65givDgwM//NNXYz
HGC8e7WY70bef+RLPB0zHPDwe5lP8ZQMc/BmR8HF0zLCgTCwpiDjqenh4MzBjr2FHE9PzgHaOoW/oz4121dI8RTlc0Tq+weudx5j
fiLF07STnew0sRPzcTNoyA+c6A9okIcvMMIvLoPePBa/AdtvFHcm/KFlcv2IVvwOM/2eahyQ/IrLonscWMUu5XyLy6M3Fzv+Yh//
xW7/iv3+Zyc72clOlt5L/LKqAv3ljO6+PHL6hcsz9v7j/SdKqo79tCSC39SqxarPdhrZc7n31O7ZQwr/QXuRE17noPFsf+LuS/qu
eoNryEw8X/7Y1fwoze7jt7ZAgd1iTOPMYxczj2sBxzzPeN7Zwo4Z7YHVc+H1zjOee7aw8/KfprWuItscGMGONlHNBqL/DPnaU9xW
86nBYnkP5ZoDY9jxHnC5Vw27Ub8iiEkv/kxwwAt7unXn+JtavVxxMLLnimpe2IkOvwNadQ1z8BPrfiLgOt7GC7tV/EY5OLbBvc06
fn7YeeA3yoH18Z/ef6Ze7Lzw6+WAx7rLkT2zO3lh54lfFwcbOPiJgHu42hgwip03fm0O3H285ogiB7M7EzzM3ob3BZIBvzNmjol2
Hm2dNOax3/NlfpwN/BMp2fht/Db+4sVvdv5TMPhNzH8LkQO97z+I7SfC9hNRrH4iFHEQiim+gda6h2LgQCv+BY91jfmeMr2u0cZv
47fx2/i52mwxnmvn2NpGiFNvNlZ7JvBn0p9qqli2VmL58safaX+62O88YznzxJ8Nf8pa67rNcMALf7b8afOO5c4Dfzb9qaOt48mB
VfzZ9qePdl43fh0cWMGfi3gKdAwAJl4cmJ3/5DqmCC8OzMx/c43dDAcY714t5ruR9x/5Ek/HDAc8/F7mUzwloxzAs0PBxdMywoHw
/nMFGU9NFwfHdu0t5Hh6cg7Q1iXbvl19araPFFA8Rfkckfn+ifAY8xMpnqad7GSniZ2ojxsd/jDHZajDwxcY4RSXQf/3w4n4DRS7
UdwZ8IeWyfUjWvE7TPV7inGQT3FZjIwDy9hZJnkWl0dvLnr8RT7+i93+Ffv9z052spOdLL3/eM1TwXztRE6/7KnKYDz7qlPPlETw
m1q1WPXZTiMve7yj+zxDCv9Be5ETbvzSeLbuvuRYvq4hM/F8eWPX8KHEzU/EOOwWYxpnGruUeVwLOOZ5xvPOFnY2Biz//QOvd57x
3LOFnZf/NK11FdnmwAh2tIlqNhD9Z8jXnuK2mk8NtH3U1uWYAyPYaYb91bAb9SuCmHTjzwAHvLCnW3eOv2nYwZxwMLLPU80Lux6/
A2nuBYY4MBvzXp7gOt7GC7tV/EY5OPm0dT8RPLHzwG+UA8v9r8d/pk7svPDr5YDHusuP9ns6eWHniV8PBye3cvATAfdw1TFgEDtv
/Foc4JyB1xyRzm9hHEg8iDbRU50JvzOmbBTYebR1Y2tOod/zZX6cDfwTKdn4bfw2/uLFb3b+UyjJzPy3EDnQ+/6D2H4ibD8RReon
IkUchKKJb6C17qEYOEgT/2KwCPBndF2jjd/Gb+O38fN9lsR4rkc6pbWNGKfebKz2TODPpD/VVLFsrcTy5Y0/0/50sd95xnLmiT8r
/pQ11nWb4YAX/mz50+Ydy50H/mz6U0dbx5MDq/iz7U8f7bxe/Ho4sII/F/EURA6OeHlxYHb+k+uYIrw4MDP/zTV2MxzQePcqMd+N
vP/Il3g65jg4UlDxlIxyAM8OBRdPywgHwul3CzKemh4O4LlhbyHH05NzgLZOYfv61GwfKaB4ior5Mfr+ifAY8xMpnqad7GSniZ2Y
j5tBQ37gRD9Ygzx8gRFOcRn0fz+ciN+A7TeKOxP+0DK6fkQjfoeZfk81DvIpLouRcWAVu5RJnsXl0ZuLHX+xj/9it3/Ffv+zk53s
ZCdL8wdwWkl97bzZEREG1mTs/cfpFy6vGt19eQS/qVWLVZ/tdHagw3vm4Kohuf+gMwc79iIn3PgFrBDDti/5u+rZQ2bi+fLGruFD
qY/f2gIldmsxjTOOnWUe1wKOeZ7xvLOFnWawB1bPhdc7z3juWcPOyX+a1rqKbHNgBDvaRDUbyHwKDcr8iQyq+dRgtm8o1xwYwU77
HvZXw27Urwhi0os/Exzwwp5u3Tn+RlTXV+WGgzNvra7mhV2P3wHtNWZGOTAX8z4J/0DHNl7YreI3zsFsy98/8cTOA79RDizj1+E/
Uy92Xvj1csBj3eXpgY5OXth54tfDwcie2Z085nZqY8Aodt74tTmY3cdrjihyAOOA8YA2Ee8LJAN+Z8ytPb6iGm2dNOax3/NlfpwN
/BMp2fht/Db+4sVvdv5TKMnM/LcQOdD7/oPYfiJsPxFF6idCGQehmOIbaK17KAYOtOJf8FjXmO8p0+sabfw2fhu/jZ9nwtilr691
dUprGzFOvdlY7ZnAn0l/qilj2VqI5csbf6b96bJ+5xbLmSf+bPhTTrOu2zAHvPBny58271juPPBn05862jqeHFjFn21/+mjn9eLX
w4EV/LmIp0DHAGDixYHZ+U+uY4rw4sDM/DfX2E1xAPHu1WK+G3n/kS/xdMxwwMPvZT7FUzLMwQPOgounZYSDgQdLCjKemh4O4Ll5
byHH00viAGydYtz3qdm+QoqnmDQ/Rt8/cL3zGPMTKZ6mnexkp4mdmI+bQSN+4JgfrEEevsAIp7gM+r+fTsRvwPYbxZ0Jf2iZXD+i
Fb/DTL+nGgckj+KyGBkHVrFLmeRZXB69udjxF/v4L3b7V+z3PzvZyU52sjR/OPHLCuZrJyK8/1zm/ES87KmCb2oj+E2tWqz6bKez
7z3n/fjozqEkH0LHdu1FTrjxK8b07Uv6pnyfZ8hMPF/e2FV9KB3d1cfx2/o+XvGcs4F9zH8Wh2sBxzzPeN7Zws78aEU49H2EZzz3
bGHn5T9Na11Ftjkwgh1topoNpD6F5GtPYVvNpwa1fWjrcsyBEew0w/6q2A36FUFMuvFngANe2NOuO4ffVOe7OeJAeG9nNS/sevwO
aM75jXJgMuZ9Ut8f27mNF3ar+I1yAHbD8vdPPLHzwG+UA6v4dfnP1ImdF369HPBYdwnPsZ28sPPEr4eDj/Z7OnnM7VTHgEHsvPFr
cYBzBl5zRMoBjIMxHsAm4n0hE35nzK299lSjrRtbcwr9ni/z42zgn0jJxm/jt/EXMX6T859CSWbmvwXJgc73H8T2E2H7iShSPxHK
OAjFFN9Aa91DMXCgFf+Cx7rGfE+ZXtdo47fx2/ht/DwTi2ndKa1txDj1ZmO1ZwJ/Jv2ppoxlayGWL2/8mfani/3OM5YzT/zZ8Kes
ta7bDAe88GfLnzbvWO488GfTnzraOp4cWMWfbX/6aOf14tfDgRX8uYinQDkATLw4MDv/yXVMEV4cmJn/5hq7KQ4g3r1azHcj7z/y
JZ6OGQ54+L3Mp3hKRjk49tOSgounZYSD958oKch4ano4gOeGvYUcTy+JA7B1yfjdfWq2r5DiKcrniNT3D1zvPMb8RIqnaSc72Wli
J+rjRoc/zBR5kIcvMF5xGXR/PyyL38CwC1ZyLjgwtH5EI36HyX4fNw5IHsVlMTIOOGCnmeRZXB692cZf3OO/2O1fsd//7GQnO9nJ
2remJyqYr52IcPrdjL3/EAbWVJ1+syOC39SqxarPOvaRI17h5NtDyf6DjuxFTridQ4zp2yf/pvrMwVVDZuL58sau7jvq7T6O39b3
8YrnnA3sYxxwuBbomOcYzztb2JkfLct//8DrnWc892xh5+U/TWtdRbY5MIb97SE1G8h8Cg3K/IkMqvnUQNuHti7XHBjBTvHD/mrY
jfoVQUx68WeCA17YSZp15/ib6nWQIw6EkXeqeWHX43dAs65BDszGvE/Cf+rINl7YreI3ysGZgQ7L3z/xxM4Dv1EOrPd/ev+ZerHz
wq+bAw7rLuEe3skLO0/8ujgY6OjkMrdTGQNGsfPGr8kBzBl4zRHZ/LZT4gFtIt4XMuF3xswx0c6jrZPGPPZ7vsyPs4F/IiUbv43f
xl+8+M3OfwrmXbGJ+W8hcqD3/YftJ8L2E1GsfiKUcRCKKb6B1rqHYuBAK/4Fj3WN+Z4yva7Rxm/jt/Hb+Lk+S9J4rq5OaW0jxqk3
G6s9E/gz6U81ZSxbC7F8eePPtD9d7HeesZx54s+GP2Wtdd1mOOCFP1v+tHnHcueBP5v+1NHW8eTAKv5s+9NHO68bvw4OrODPRTwF
Fsfby4sDs/OfXMcU4cWBmflvrrGb4gDi3avFfDfy/iNf4umY4YCH38t8iqdklINTz5QUXDwtQxxsLSnIeGq6ONjKz09EPsbTS+IA
bF3SdQ/zJTXbV0jxFJPmiGDr8HrnMeYnUjxNO9nJThM7UR83OvxhpvADNsjDFxjhFZdBb5bFb8D2G8WdCX9omVw/ohW/w0y/pxoH
JJ/ishgYB1axSznf4vLozcWOv9jHf7Hbv2K//9nJTnayk5UES1IqqK+dB5yRgQcz9/5DeP+5KvimNoLf1KrFqs92ev1BlxdwDyX5
TVrr2ouccMMtxrPtS/qm/OjOITPxfLljV/Oh9ICTm58IJXarMY0zjp1lHtcCjnme8byzhZ2NgQiHdRURnvHcs4adk/80rXUV2ebA
CHa0iWo2kPkUGpT5ExlU86kh2j6wdTnmwBB27HvYXw27Ub8iiEk3/gxwwAt7unXn+JvqXCdHHLzxkLuaF3aiw++A5nzPIAdmY94r
fAhv44XdKn7DHBzbafn7J57YeeA3ygEH/IO8sPPCr5cDHusu4Vm+kxd2nvj1cADPzZ085nZqY8Aodt74tTjAOQOvOSKd34rjYJA9
123D+wLJgN8ZU8+IYOfR1kljHvs9X+bH2cA/kZKN38Zv4y9e/GbnPwWD38T8txA50Pv+w/YTYfuJyKSfCAcemqVXyCvtJXTrf5Kb
qFxAAsRHgiRMlkFpElnnII7FpBb8SdSSZuKHX4KwvQD+XyYbUy5CPP+dnCeNL0gdIP2Kkef0lJEyEidTSAvdr4PUwLnq6VGvSrHv
BbDvJBIat++cFPteSqKwb3jcvlcn7ekgLs/VUH8OtNVB920nt5Nb2W/JvLjp1glyvQVeYCfg5bKU55Pt5dnN9nGyfebDuUKkgR5X
ibWUlJIjwOHycViTUztZBftOp/sG6b6rUuJ00a0uco/F/r+OiCPp26xdgvAbBfdOsHdfhTNNTtt25OSrMCK1OXGgn5NK0dvJlgpC
GZb0FRWivhm60amid6noS1X0bhV9iYq+TEVfrqKfpKKfrKI/R0U/RUV/rkxfXS3qZ80j7Lodr5+qoq9Q0U9T0Z+vor9ARX+hin46
1V53Q1tLsHKFPxoLhEPXz7zqyqqZlf5QQ7gxEFp2/czWeNOX5s6sjMV9oUZfMBzyXz9zpT8284avnzv5Ol8s5m+pD66shAOEYrBv
NHRtrKHZ3+KLfakl0BANx8JN8S81hFuu9cVarlxx1czKFl8o0OSPxe+Snw0OVQnpukZ/xB9qhFOvZJokbfxGdjbZj3QHqRWLcKdA
fGVlfGUEWrk0ELp6zszKkK8FCoul1lwJ6sbwvbEr54dbWsKhL80Ph+LRcDA2M0HAV66swn8zKyPRcIM/FgtHb4w2NAfi/oZ4axSO
NRt+aa0PBhpu9a9cEl7uxyp/97W/q//KNVddc01DQ9NVjU0zK4O+0LJW3zK6+5flcL6shifxC8V/3ZclXF8ndiqI1Ctakuc3wn/9
om+pGV1zu+7uauta3/V816Gu0a4ZG+duvHtj28b1G/s3Dm+s6K7q9nRHutd1b+8e7iZPVjxZ+eSsJ6ueFK/lZvj/8EbSXd5d0T2j
e/tTvU/1P3X4qeGnSE9FT2VPVU91j6fH2xPpae9Z19PVs72nt6e/53DPcA/ZXLG5cnPV5urNns3ezZHN7ZvXbe7avH1z7+b+zYc3
D28G07+lckvVluotcIJKJ7VO5V2V0NLqLrsTzaf/DyRRWyk=
"""


def _unpack(text):
    import base64, zlib
    return zlib.decompress(base64.b64decode("".join(text.split())))


def patch_windesk(root):
    main = os.path.join(root, "app", "src", "main")
    java = os.path.join(main, "java", "com", "winlator", "cmod")
    assets = os.path.join(main, "assets", "windroid")
    os.makedirs(assets, exist_ok=True)
    with open(os.path.join(assets, "windesk.exe"), "wb") as f:
        f.write(_unpack(WINDESK_EXE))
    with open(os.path.join(assets, "wfm.exe"), "wb") as f:
        f.write(_unpack(WFM11_EXE))
    write(os.path.join(java, "WindroidDesktop.java"), DESKTOP_JAVA)
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("        WineStartMenuCreator.create(this, container);\n",
         "        WineStartMenuCreator.create(this, container);\n"
         "        WindroidDesktop.setup(this, container);   // Windroid: the Windroid 1 desktop + Winlator's file manager\n"),
        ('                args += "\\"wfm.exe\\"";\n',
         '                args += WindroidDesktop.startProgram(container);   // Windroid desktop\n'),
    ])
    log("desktop: Windroid 1 desktop (windesk.exe: icons, drag, right click, Recycle Bin) + Winlator 11 file manager")



def main():
    if len(sys.argv) != 2:
        fail("usage: python3 rebrandx.py <ludashi-source-dir>")
    root = os.path.abspath(sys.argv[1])
    if not os.path.isfile(os.path.join(root, "app", "build.gradle")):
        fail(f"{root} is not the Winlator Ludashi source")
    patch_gradle(root)
    patch_name(root)
    patch_icon(root)
    patch_controls(root)
    patch_sidebar(root)
    patch_menus(root)
    patch_drawer(root)
    patch_game_settings(root)
    patch_look(root)
    patch_logs(root)
    patch_safe_profiles(root)
    patch_controls_show(root)
    patch_boot(root)
    patch_desktop(root)
    patch_windesk(root)
    log("phase 1 done - Windroid X is ready to build")


if __name__ == "__main__":
    main()
