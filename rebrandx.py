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

APP_NAME = "Windroid PX"   # the name on the phone and at the top of the app (P = Proton)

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


TAB_ICON_PNG = """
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
"""


def patch_controls(root):
    import base64, json, zlib
    main = os.path.join(root, "app", "src", "main")
    profiles = json.loads(zlib.decompress(base64.b64decode(WINDROID_PROFILES.replace("\n", ""))))
    for profile in profiles.values():
        profile["elements"] = _without_radial_menus(profile["elements"])
    for e in profiles["91"]["elements"]:   # GTA Vice City (Ahmed)
        if e.get("bindings", [""])[0] == "MOUSE_RIGHT_BUTTON" and e.get("text") != "AIM":   # right click: right side, beside left click
            aim = dict(e)                     # its old place (left): AIM - sniping, one tap on, one tap off
            aim["bindings"] = list(e["bindings"])
            aim["text"] = "AIM"
            aim["toggleSwitch"] = True
            e["x"], e["y"] = 0.745, 0.585
            profiles["91"]["elements"].append(aim)
            break
    for e in profiles["91"]["elements"]:
        if e.get("bindings", [""])[0] == "KEY_ALT_L":           # L ALT -> HOLD: W (gas) stays pressed
            e["bindings"] = ["KEY_W", "NONE", "NONE", "NONE"]
            e["toggleSwitch"] = True
            e["text"] = "HOLD"
    # GTA: letters that are never used go (I Z X M G T, F1..F12); F C V Q stay
    useless = {"KEY_I", "KEY_Z", "KEY_X", "KEY_M", "KEY_G", "KEY_T", "KEY_TAB"}
    gta = []
    for e in profiles["91"]["elements"]:
        if e.get("type") == "RANGE_BUTTON" and e.get("range") == "FROM_F1_TO_F12":
            continue
        if e.get("type") == "BUTTON" and e.get("bindings", [""])[0] in useless:
            continue
        gta.append(e)
    right = [e for e in gta if e.get("type") == "BUTTON" and e.get("bindings", [""])[0] in ("KEY_F", "KEY_C", "KEY_V")]
    for n, e in enumerate(right):
        e["y"] = round(0.17 + n * 0.075, 3)
    # TAB (change weapon): round button with turning arrows, between AIM, the up arrow and Q
    gta.append({"type": "BUTTON", "shape": "CIRCLE", "bindings": ["KEY_TAB", "NONE", "NONE", "NONE"],
                "scale": 0.8, "x": 0.124, "y": 0.49, "toggleSwitch": False, "text": "TAB", "iconId": 40})
    # "+" (numpad plus: the vehicle's special - hydraulics / bike) on the right, under V
    gta.append({"type": "BUTTON", "shape": "ROUND_RECT", "bindings": ["KEY_KP_ADD", "NONE", "NONE", "NONE"],
                "scale": 0.7, "x": 0.94, "y": 0.395, "toggleSwitch": False, "text": "+", "iconId": 0})
    # looking around: L (Q, look left) where Q was, R (E, look right) above it
    for e in gta:
        if e.get("type") == "BUTTON" and e.get("bindings", [""])[0] == "KEY_Q":
            e["text"] = "L"
    gta.append({"type": "BUTTON", "shape": "ROUND_RECT", "bindings": ["KEY_E", "NONE", "NONE", "NONE"],
                "scale": 0.7, "x": 0.06, "y": 0.395, "toggleSwitch": False, "text": "R", "iconId": 0})
    profiles["91"]["elements"] = gta
    with open(os.path.join(main, "assets", "inputcontrols", "icons", "40.png"), "wb") as f:
        f.write(base64.b64decode("".join(TAB_ICON_PNG.split())))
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
        ("        versionCode 67\n", "        versionCode 6745\n"),
    ])
    log("controls: Windroid's 'PC', 'GTA Vice City', 'Road Rash', 'Tarzan' and 'Feeding Frenzy' gamepads added")
    log("controls: GTA - right click on the right beside left click, HOLD (gas) instead of L ALT")
    log("controls: GTA - TAB (change weapon) button with turning arrows, unused letters removed")
    log("controls: GTA - + (hydraulics / bike), L / R (look left / right) buttons")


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
            android:text="PX  \u00B7  build @BUILD@" android:textColor="#B0B8C0" android:textSize="13sp" />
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
    // "Full screen (Ludashi)": the game runs exactly as in Ludashi (Fullscreen Stretched, none of Windroid's changes)
    public static final String KEY_LUDASHI = "windroidLudashi";

    public static boolean ludashiMode(Shortcut shortcut) {
        return shortcut != null && "1".equals(shortcut.getExtra(KEY_LUDASHI));
    }

    public static void setLudashiMode(Shortcut shortcut, boolean on) {
        if (on == ludashiMode(shortcut)) return;
        Container container = shortcut.container;
        String config = shortcut.getExtra("dxwrapperConfig", container != null ? container.getDXWrapperConfig() : "");
        if (on) {
            shortcut.putExtra("windroidFullscreenBefore", shortcut.getExtra("fullscreenStretched", "none"));
            shortcut.putExtra("fullscreenStretched", "1");
            // old DirectDraw games fill the screen through cnc-ddraw (that is how Saladin fills it);
            // games that don't use DirectDraw never load it, so nothing changes for them
            shortcut.putExtra("windroidDdrawBefore", configValue(config, "ddrawrapper", "none"));
            // only for DirectDraw games: in a Direct3D game (GTA) cnc-ddraw took the mouse and the speed
            if (WindroidSmart.ddrawOnly(shortcut) && !isGta(shortcut) && !isPes(shortcut))
                shortcut.putExtra("dxwrapperConfig", setConfig(config, "ddrawrapper", "cnc-ddraw"));
            shortcut.putExtra(KEY_LUDASHI, "1");
        }
        else {
            String before = shortcut.getExtra("windroidFullscreenBefore", "none");
            shortcut.putExtra("fullscreenStretched", before.equals("none") ? null : before);
            shortcut.putExtra("windroidFullscreenBefore", null);
            String ddraw = shortcut.getExtra("windroidDdrawBefore", "");
            if (!ddraw.isEmpty()) shortcut.putExtra("dxwrapperConfig", setConfig(config, "ddrawrapper", ddraw));
            shortcut.putExtra("windroidDdrawBefore", null);
            shortcut.putExtra(KEY_LUDASHI, null);
        }
        shortcut.saveData();
    }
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

    // The computer opened by itself (its desktop): games started from the desktop get its settings.
    // On Mali: DXVK (WineD3D's OpenGL gives no picture), DXVK 1.10.3 in arm64ec (DXVK 2 is refused there)
    public static void desktopDefaults(Container container) {
        if (container == null || !WindroidSmart.maliPhone()) return;
        try {
            boolean arm64ec = container.getWineVersion() != null && container.getWineVersion().toLowerCase(java.util.Locale.ENGLISH).contains("arm64ec");
            String wrapper = container.getDXWrapper() != null ? container.getDXWrapper() : "";
            String config = container.getDXWrapperConfig() != null ? container.getDXWrapperConfig() : "";
            boolean changed = false;
            if (!wrapper.contains("dxvk")) {
                container.setDXWrapper("dxvk+vkd3d");
                config = setConfig(config, "version", arm64ec ? "1.10.3" : "2.3.1");
                changed = true;
            }
            else if (arm64ec && !configValue(config, "version", "").startsWith("1.")) {
                config = setConfig(config, "version", "1.10.3");
                changed = true;
            }
            if (changed) {
                container.setDXWrapperConfig(config);
                container.saveData();
                android.util.Log.i("Windroid", "windroid: computer desktop - DirectX by DXVK [" + config + "]");
            }
        }
        catch (Throwable e) {}
    }

    private static void desktopSession(Container container, EnvVars envVars) {
        if (container == null) return;
        // anything that still opens WineD3D (a game's DirectDraw check) draws with Vulkan, not OpenGL
        if (envVars.get("WINE_D3D_CONFIG") == null || envVars.get("WINE_D3D_CONFIG").isEmpty())
            envVars.put("WINE_D3D_CONFIG", "renderer=vulkan,csmt=0x3");
        String wrapper = container.getDXWrapper() != null ? container.getDXWrapper() : "";
        String config = container.getDXWrapperConfig() != null ? container.getDXWrapperConfig() : "";
        if (wrapper.contains("dxvk") && configValue(config, "version", "").startsWith("1.")) {
            String old = envVars.get("WINEDLLOVERRIDES");
            String add = "d3d8,d3d9,dxgi,d3d11,d3d10core=n,b";
            envVars.put("WINEDLLOVERRIDES", old == null || old.isEmpty() ? add : old + ";" + add);
        }
        android.util.Log.i("Windroid", "windroid: computer desktop - games started here use DXVK " + configValue(config, "version", "?"));
    }

    public static void freeze(Shortcut shortcut) {
        // Tarzan: its picture (640x480) fills the screen when the computer's screen is 640x480 too
        if (shortcut != null && isTarzan(shortcut) && !"1".equals(shortcut.getExtra("windroidTarzan"))) {
            tarzanPreset(shortcut);
            shortcut.putExtra("windroidTarzan", "1");
            shortcut.saveData();
        }
        // build 36 put cnc-ddraw on Direct3D games in Full screen mode: back to what they had
        if (shortcut != null && ludashiMode(shortcut)) {
            String config = shortcut.getExtra("dxwrapperConfig", shortcut.container != null ? shortcut.container.getDXWrapperConfig() : "");
            String before = shortcut.getExtra("windroidDdrawBefore", "none");
            if (configValue(config, "ddrawrapper", "").equals("cnc-ddraw") && !before.equals("cnc-ddraw")
                    && (isGta(shortcut) || isPes(shortcut) || !WindroidSmart.ddrawOnly(shortcut))) {
                shortcut.putExtra("dxwrapperConfig", setConfig(config, "ddrawrapper", before));
                shortcut.saveData();
            }
        }
        // GTA: in full screen the camera (mouse left / right) stopped - the pointer stuck at the stretched
        // screen's edge. Relative mouse sends the finger's moves straight to the game, any screen size.
        if (shortcut != null && isGta(shortcut) && !"1".equals(shortcut.getExtra("windroidRelMouse"))) {
            shortcut.putExtra("enableRelativeMouse", "1");
            shortcut.putExtra("windroidRelMouse", "1");
            shortcut.saveData();
        }
        if (shortcut != null && on(shortcut, KEY_SPECIAL) && !ludashiMode(shortcut) && (isGta(shortcut) || isPes(shortcut))) {
            // OpenGL can't draw on this Mali: these games always keep DXVK and the Vulkan screen
            if (isPes2013(shortcut) && !"1".equals(shortcut.getExtra("windroidPesWined3d"))) {
                // DXVK 1 and 2 both lost the GPU on PES 2013's first frame (Mali): Wine's own Direct3D on Vulkan
                shortcut.putExtra("dxwrapper", "wined3d");
                String c0 = shortcut.getExtra("dxwrapperConfig", shortcut.container != null ? shortcut.container.getDXWrapperConfig() : "");
                c0 = setConfig(setConfig(setConfig(c0, "renderer", "vulkan"), "csmt", "3"), "ddrawrapper", "wined3d");
                shortcut.putExtra("dxwrapperConfig", c0);
                shortcut.putExtra("windroidPesWined3d", "1");
            }
            if (!shortcut.getExtra("dxwrapper").contains("dxvk") && !(isPes2013(shortcut) && shortcut.getExtra("dxwrapper").contains("wined3d")))
                shortcut.putExtra("dxwrapper", "dxvk+vkd3d");
            vulkanScreen(shortcut);
            if (isPes(shortcut)) shortcut.putExtra("displayServer", "java");   // X11: X++ crashed in Mali's OpenGL
            if (isPes2013(shortcut) && shortcut.getExtra("dxwrapper").contains("dxvk")) {   // DXVK 1.10.3 (DXVK 2 crashed it: vkQueueSubmit2)
                String config = shortcut.getExtra("dxwrapperConfig", shortcut.container != null ? shortcut.container.getDXWrapperConfig() : "");
                // arm64ec refuses DXVK 2 (vkQueueSubmit2) -> 1.10.3; on the x86_64 computer GTA's recipe: DXVK 2.3.1
                boolean arm = isArm64(shortcut.container);
                String version = configValue(config, "version", "");
                if (arm && !version.startsWith("1.")) config = setConfig(config, "version", "1.10.3");
                if (!arm && version.startsWith("1.")) config = setConfig(config, "version", "2.3.1");
                if (!configValue(config, "ddrawrapper", "").equals("dd7to9")) config = setConfig(config, "ddrawrapper", "dd7to9");   // DirectDraw via DXVK
                shortcut.putExtra("dxwrapperConfig", config);
            }
            shortcut.saveData();
        }
        if (shortcut != null && shortcut.getExtra("fullscreenStretched").isEmpty()) {
            shortcut.putExtra("fullscreenStretched", "1");   // Windroid: every game fills the screen (can be turned off)
            shortcut.saveData();
        }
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
        shortcut.putExtra("enableRelativeMouse", "1");  // camera: raw mouse moves (full screen lost them)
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
    public static boolean isTarzan(Shortcut shortcut) {
        return norm(shortcut.name + " " + shortcut.path).contains("tarzan");
    }

    public static void tarzanPreset(Shortcut shortcut) {
        shortcut.putExtra("screenSize", "640x480");
        shortcut.putExtra("fullscreenStretched", "1");
    }

    public static String presetName(Shortcut shortcut) {
        if (isTarzan(shortcut)) return "Tarzan";
        if (isRoadRash(shortcut)) return "Road Rash";
        if (isGta(shortcut)) return "GTA Vice City";
        if (isPes2013(shortcut)) return "PES 2013";
        if (isPes(shortcut)) return "PES 2021";
        return null;
    }

    public static void applyPreset(Shortcut shortcut) {
        if (isTarzan(shortcut)) tarzanPreset(shortcut);
        else if (isRoadRash(shortcut)) oldGamePreset(shortcut);
        else if (isGta(shortcut)) gtaPreset(shortcut);
        else if (isPes2013(shortcut)) pes2013Preset(shortcut);
        else if (isPes(shortcut)) pesPreset(shortcut);
        shortcut.putExtra("fullscreenStretched", "1");   // the picture fills the phone's screen
        shortcut.saveData();
    }

    // PES 2013 (32-bit, DirectX 9): GTA's recipe that works on this Mali. Its log: the app crashed in
    // the phone's OpenGL driver (screen on EGL) and WineD3D had no OpenGL -> Vulkan screen + DXVK 2.3.1
    public static boolean isPes2013(Shortcut shortcut) {
        String text = norm(shortcut.name + " " + shortcut.path);
        return text.contains("pes2013") || text.contains("pes13") || (isPes(shortcut) && text.contains("2013"));
    }

    public static void pes2013Preset(Shortcut shortcut) {
        Container container = shortcut.container;
        shortcut.putExtra(KEY_SPECIAL, "1");
        shortcut.putExtra(KEY_OLD_GAME, null);
        shortcut.putExtra(KEY_WIN_VERSION, "win7");
        shortcut.putExtra("screenSize", "1024x576");
        shortcut.putExtra("displayServer", "java");   // X11 (X++ crashed in libGLES_mali after 2 minutes)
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
        config = setConfig(config, "version", isArm64(container) ? "1.10.3" : "2.3.1");   // DXVK 2 asks for vkQueueSubmit2: refused in arm64ec
        config = setConfig(config, "vkd3dVersion", "2.14.1");
        config = setConfig(config, "vkd3dLevel", "12_2");
        // DXVK 1.10.3 (arm64ec) hung and DXVK 2.3.1 (x86_64) lost the GPU on the first frame ("vkQueueSubmit2"):
        // Mali's driver fails on PES's DXVK frames -> Wine's own Direct3D 9 + DirectDraw, drawing with Vulkan
        shortcut.putExtra("dxwrapper", "wined3d");
        config = setConfig(config, "renderer", "vulkan");
        config = setConfig(config, "csmt", "3");
        config = setConfig(config, "ddrawrapper", "wined3d");
        shortcut.putExtra("dxwrapperConfig", config);
        shortcut.putExtra("windroidPesWined3d", "1");
        if (isArm64(container)) shortcut.putExtra("fexcorePreset", "INTERMEDIATE");
        else shortcut.putExtra("box64Preset", "INTERMEDIATE");
        shortcut.putExtra(KEY_FAST_LOAD, "1");
        shortcut.saveData();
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
        shortcut.putExtra("displayServer", "java");   // X11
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
    // our ddraw.ini (Windroid's mark, or the first one, which had no mark)
    private static boolean isOurCncIni(File ini) {
        if (!ini.isFile() || ini.length() > 400) return false;
        try {
            String text = new String(java.nio.file.Files.readAllBytes(ini.toPath()), "UTF-8");
            return text.contains("; Windroid") || (text.startsWith("[ddraw]") && text.contains("renderer=direct3d9") && text.contains("adjmouse=true"));
        }
        catch (Throwable e) { return false; }
    }

    public static void writeCncDdrawIni(File ini) {
        String text = "[ddraw]\r\n"
            + "; Windroid\r\n"
            + "renderer=direct3d9\r\n"
            + "singlecpu=false\r\n"
            + "vsync=true\r\n"
            + "maintas=false\r\n"
            + "adjmouse=true\r\n";
        try (java.io.FileOutputStream out = new java.io.FileOutputStream(ini)) {
            out.write(text.getBytes("UTF-8"));
        }
        catch (Throwable ignored) {}
    }

    // called when the game starts, after the game's own variables: these win over the presets
    public static void apply(Shortcut shortcut, Container container, EnvVars envVars) {
        if (shortcut == null) { desktopSession(container, envVars); return; }
        if (ludashiMode(shortcut) && !special(shortcut)) {
            // Full screen (Ludashi): nothing of Windroid's - Ludashi's own settings, as in Ludashi
            // (a game with ⚡ keeps Windroid's settings and only fills the screen - heavy games lagged without them)
            registry(shortcut, container, false);
            if (container != null) {
                File ini = new File(container.getRootDir(), ".wine/drive_c/windows/syswow64/ddraw.ini");
                if (isOurCncIni(ini)) ini.delete();
            }
            android.util.Log.i("Windroid", "windroid: Full screen (Ludashi) - the game runs with Ludashi's settings");
            return;
        }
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
        // cnc-ddraw: Windroid's settings (Direct3D 9 on Vulkan) only for games with Special Settings (Road Rash);
        // the others get cnc-ddraw's own settings, as in Ludashi (Saladin: big, full screen)
        if (container != null && configValue(config, "ddrawrapper", "").equals("cnc-ddraw")) {
            File ini = new File(container.getRootDir(), ".wine/drive_c/windows/syswow64/ddraw.ini");
            if (special) writeCncDdrawIni(ini);
            else if (isOurCncIni(ini)) ini.delete();
        }
        if (special && wrapper.contains("wined3d") && isPes2013(shortcut)) {
            envVars.put("WINE_D3D_CONFIG", "renderer=vulkan,csmt=0x3");
            String debug = envVars.get("WINEDEBUG");
            if (debug != null && !debug.isEmpty() && !debug.equals("-all") && !debug.contains("loaddll"))
                envVars.put("WINEDEBUG", debug + ",+loaddll");
            android.util.Log.i("Windroid", "windroid: PES 2013 - WineD3D (Direct3D 9 + DirectDraw) on Vulkan");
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
import com.winlator.cmod.WindroidSmart
import com.winlator.cmod.container.Shortcut
import com.winlator.cmod.ui.settings.SettingChoice
import com.winlator.cmod.ui.settings.SettingToggle
import com.winlator.cmod.ui.settings.SettingsDivider

// Windroid X - the "Windroid" card at the top of a game's settings
@Composable
internal fun WindroidGameSettings(shortcut: Shortcut, onApplied: () -> Unit = {}) {
    val context = LocalContext.current
    val ar = WindroidSmart.arabic(context)
    fun tr(en: String, arText: String) = if (ar) arText else en
    fun isOn(key: String) = shortcut.getExtra(key) == "1"
    fun save(key: String, value: String?) { shortcut.putExtra(key, value); shortcut.saveData() }
    var special by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_SPECIAL)) }
    var oldGame by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_OLD_GAME)) }
    var noVideos by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_NO_VIDEOS)) }
    var fastLoad by remember(shortcut) { mutableStateOf(isOn(WindroidGame.KEY_FAST_LOAD)) }
    var win by remember(shortcut) { mutableStateOf(WindroidGame.winName(shortcut)) }
    var ludashi by remember(shortcut) { mutableStateOf(WindroidGame.ludashiMode(shortcut)) }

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
            Text(if (special) tr("\uD83D\uDD35  Special Settings: ON", "\uD83D\uDD35  الإعدادات الخاصة: شغالة")
                 else tr("\u26AA  Special Settings: OFF", "\u26AA  الإعدادات الخاصة: مقفولة"),
                fontWeight = FontWeight.SemiBold)
        }
        // ⚡ every game: looks at this phone and this game's .exe, picks the settings and saves them
        val presetName = WindroidGame.presetName(shortcut)
        Spacer(Modifier.height(8.dp))
        OutlinedButton(
            onClick = {
                val report = WindroidSmart.best(context, shortcut)
                special = WindroidGame.special(shortcut)
                oldGame = shortcut.getExtra(WindroidGame.KEY_OLD_GAME) == "1"
                fastLoad = shortcut.getExtra(WindroidGame.KEY_FAST_LOAD) == "1"
                noVideos = shortcut.getExtra(WindroidGame.KEY_NO_VIDEOS) == "1"
                win = WindroidGame.winName(shortcut)
                onApplied()
                android.app.AlertDialog.Builder(context)
                    .setTitle(tr("\u26A1 Best settings - saved \u2713", "\u26A1 أنسب إعدادات - اتحفظت \u2713"))
                    .setMessage(report)
                    .setPositiveButton(tr("OK", "تمام"), null)
                    .show()
            },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(if (presetName != null) tr("\u26A1  Best settings for $presetName", "\u26A1  أنسب إعدادات لـ $presetName")
                 else tr("\u26A1  Best settings for this game on this phone", "\u26A1  أنسب إعدادات للعبة على الجهاز ده"))
        }
        // Windroid: keep this game's settings, and bring them back any time
        var savedAt by remember(shortcut) { mutableStateOf(WindroidGame.savedTime(context, shortcut)) }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = {
                if (WindroidGame.saveSettings(context, shortcut)) {
                    savedAt = WindroidGame.savedTime(context, shortcut)
                    android.widget.Toast.makeText(context, tr("Settings of this game saved \u2713", "إعدادات اللعبة اتحفظت \u2713"), android.widget.Toast.LENGTH_SHORT).show()
                }
                else android.widget.Toast.makeText(context, tr("Could not save", "ما قدرتش أحفظ"), android.widget.Toast.LENGTH_SHORT).show()
            },
            modifier = Modifier.fillMaxWidth(),
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF2E7D32), contentColor = Color.White)
        ) {
            Text(tr("\uD83D\uDCBE  Save this game's settings", "\uD83D\uDCBE  احفظ إعدادات اللعبة دي"), fontWeight = FontWeight.SemiBold)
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
                        android.widget.Toast.makeText(context, tr("Saved settings are back \u2713", "الإعدادات المحفوظة رجعت \u2713"), android.widget.Toast.LENGTH_LONG).show()
                        onApplied()
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(tr("\u21A9  Restore saved settings ($savedAt)", "\u21A9  رجّع الإعدادات المحفوظة ($savedAt)"))
            }
        }
    }
    if (special) {
        SettingsDivider()
        SettingToggle(tr("Old game fixes (games from 1995-2005)", "إصلاحات الألعاب القديمة (1995-2005)"), oldGame) {
            oldGame = it; save(WindroidGame.KEY_OLD_GAME, if (it) "1" else null)
        }
        SettingsDivider()
        SettingToggle(tr("\uD83D\uDE80 Faster loading (keeps the translation)", "\uD83D\uDE80 تحميل أسرع (يحتفظ بالترجمة)"), fastLoad) {
            fastLoad = it; save(WindroidGame.KEY_FAST_LOAD, if (it) "1" else null)
        }
        SettingsDivider()
        SettingToggle(tr("Game videos off", "إيقاف فيديوهات اللعبة"), noVideos) {
            noVideos = it; save(WindroidGame.KEY_NO_VIDEOS, if (it) "1" else null)
        }
        SettingsDivider()
        SettingChoice(tr("Windows version (this game)", "نسخة ويندوز (للعبة دي)"), win, WindroidGame.WIN_NAMES.toList()) {
            win = it; save(WindroidGame.KEY_WIN_VERSION, WindroidGame.winValue(it))
        }
    }
    // ON: the game fills the screen as in Ludashi; OFF: Windroid's settings
    SettingsDivider()
    SettingToggle(tr("\uD83D\uDDA5  Full screen (Ludashi settings)", "\uD83D\uDDA5  شاشة كاملة (إعدادات Ludashi)"), ludashi) {
        ludashi = it
        WindroidGame.setLudashiMode(shortcut, it)
        android.widget.Toast.makeText(context,
            if (it) tr("Full screen: Ludashi's settings for this game", "شاشة كاملة: إعدادات Ludashi للعبة دي")
            else tr("Windroid's settings for this game", "إعدادات ويندرويد للعبة دي"),
            android.widget.Toast.LENGTH_SHORT).show()
        onApplied()
    }
}
"""


WINDROID_SMART_JAVA = r"""package com.winlator.cmod;

import android.content.Context;

import com.winlator.cmod.container.Container;
import com.winlator.cmod.container.Shortcut;

import java.io.File;
import java.io.RandomAccessFile;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Set;

//  Windroid PX - "⚡ Best settings for this game on this device"
//  Looks at the phone (GPU, memory, cores) and the game (its .exe: 32/64-bit, which DirectX it uses)
//  and picks the settings that run best together. Games Windroid already knows keep their tested settings.
public final class WindroidSmart {
    private WindroidSmart() {}

    // Mali (MediaTek, Unisoc, Exynos, Tensor) or Adreno (Qualcomm) - without a Context
    public static boolean maliPhone() {
        String soc = "";
        try { if (android.os.Build.VERSION.SDK_INT >= 31) soc = android.os.Build.SOC_MANUFACTURER; } catch (Throwable ignored) {}
        String all = (soc + " " + android.os.Build.HARDWARE + " " + android.os.Build.BOARD).toLowerCase(Locale.ENGLISH);
        return !(all.contains("qti") || all.contains("qualcomm") || all.contains("qcom") || all.contains("msm") || all.contains("sdm") || all.contains("sm8") || all.contains("sm7") || all.contains("sm6"));
    }

    public static boolean arabic(Context context) {
        try {
            return context.getResources().getConfiguration().getLocales().get(0).getLanguage().equals("ar");
        }
        catch (Throwable e) { return false; }
    }

    private static String t(boolean ar, String en, String arText) { return ar ? arText : en; }

    // ------------------------------------------------------------------ the phone
    public static final class Device {
        public String gpu = "";
        public boolean adreno, mali;
        public int adrenoModel;      // 610, 730 ...
        public int ramGb;
        public int cores;
        public int level;            // 0 weak, 1 middle, 2 strong
    }

    public static Device device(Context context) {
        Device d = new Device();
        try { d.gpu = com.winlator.cmod.core.GPUInformation.getRenderer(null, context); } catch (Throwable ignored) {}
        if (d.gpu == null) d.gpu = "";
        String soc = "";
        try { if (android.os.Build.VERSION.SDK_INT >= 31) soc = android.os.Build.SOC_MANUFACTURER + " " + android.os.Build.SOC_MODEL; } catch (Throwable ignored) {}
        String all = (d.gpu + " " + soc + " " + android.os.Build.HARDWARE).toLowerCase(Locale.ENGLISH);
        d.adreno = all.contains("adreno") || all.contains("qti") || all.contains("qualcomm") || all.contains("qcom");
        d.mali = !d.adreno;   // Mali / PowerVR / Xclipse: the same care (no OpenGL, DXVK 1 on arm64ec)
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("adreno[^0-9]*([0-9]{3})").matcher(all);
        if (m.find()) d.adrenoModel = Integer.parseInt(m.group(1));
        try {
            android.app.ActivityManager am = (android.app.ActivityManager)context.getSystemService(Context.ACTIVITY_SERVICE);
            android.app.ActivityManager.MemoryInfo info = new android.app.ActivityManager.MemoryInfo();
            am.getMemoryInfo(info);
            d.ramGb = (int)Math.round(info.totalMem / (1024.0 * 1024 * 1024));
        }
        catch (Throwable ignored) {}
        d.cores = Runtime.getRuntime().availableProcessors();
        String g = d.gpu.toLowerCase(Locale.ENGLISH);
        if (d.adreno) d.level = d.adrenoModel >= 640 && d.ramGb >= 6 ? 2 : d.adrenoModel >= 610 ? 1 : 0;
        else if (g.contains("immortalis") || g.contains("mali-g7") || g.contains("mali-g6") || g.contains("xclipse")) d.level = d.ramGb >= 6 ? 1 : 0;
        else d.level = 0;   // Mali-G52 / G57 and the like
        if (d.gpu.isEmpty()) d.gpu = d.adreno ? "Adreno" : "Mali";
        return d;
    }

    // ------------------------------------------------------------------ the game
    public static final class Game {
        public boolean found;
        public boolean is64;
        public String api = "unknown";   // ddraw, d3d8, d3d9, d3d11, d3d12, opengl, unknown
        public Set<String> dlls = new LinkedHashSet<>();
    }

    public static Game game(Shortcut shortcut) {
        Game g = new Game();
        File exe = null;
        try { exe = WindroidIcons.exeFile(shortcut); } catch (Throwable ignored) {}
        if (exe == null || !exe.isFile()) return g;
        g.found = true;
        try (RandomAccessFile f = new RandomAccessFile(exe, "r")) {
            readImports(f, g);
        }
        catch (Throwable ignored) {}
        if (!hasGraphics(g.dlls)) scanNames(exe, g.dlls);   // DirectX loaded later by name (LoadLibrary)
        Set<String> d = g.dlls;
        if (d.contains("d3d12.dll")) g.api = "d3d12";
        else if (d.contains("d3d11.dll") || d.contains("dxgi.dll") || startsWith(d, "d3d10") || startsWith(d, "d3dx10") || startsWith(d, "d3dx11")) g.api = "d3d11";
        else if (d.contains("d3d9.dll") || startsWith(d, "d3dx9")) g.api = "d3d9";
        else if (d.contains("d3d8.dll") || startsWith(d, "d3dx8")) g.api = "d3d8";
        else if (d.contains("opengl32.dll")) g.api = "opengl";
        else if (d.contains("ddraw.dll") || d.contains("d3dim.dll") || d.contains("d3drm.dll")) g.api = "ddraw";
        return g;
    }

    // a DirectDraw game with no Direct3D 8+ (Saladin, Road Rash): cnc-ddraw draws it and fills the screen
    public static boolean ddrawOnly(Shortcut shortcut) {
        Game g = game(shortcut);
        return !g.found || g.api.equals("ddraw") || g.api.equals("unknown");
    }

    private static boolean startsWith(Set<String> dlls, String prefix) {
        for (String s : dlls) if (s.startsWith(prefix)) return true;
        return false;
    }

    private static boolean hasGraphics(Set<String> d) {
        return d.contains("d3d8.dll") || d.contains("d3d9.dll") || d.contains("d3d11.dll") || d.contains("d3d12.dll")
            || d.contains("dxgi.dll") || d.contains("opengl32.dll") || startsWith(d, "d3dx") || startsWith(d, "d3d10");
    }

    private static int u16(RandomAccessFile f, long pos) throws java.io.IOException {
        f.seek(pos); return f.readUnsignedByte() | (f.readUnsignedByte() << 8);
    }

    private static long u32(RandomAccessFile f, long pos) throws java.io.IOException {
        f.seek(pos);
        long a = f.readUnsignedByte(), b = f.readUnsignedByte(), c = f.readUnsignedByte(), e = f.readUnsignedByte();
        return a | (b << 8) | (c << 16) | (e << 24);
    }

    private static void readImports(RandomAccessFile f, Game g) throws java.io.IOException {
        if (u16(f, 0) != 0x5A4D) return;                       // MZ
        long pe = u32(f, 0x3C);
        if (u32(f, pe) != 0x4550) return;                      // PE\0\0
        int machine = u16(f, pe + 4);
        g.is64 = machine == 0x8664 || machine == 0xAA64;
        int sections = u16(f, pe + 6);
        int optSize = u16(f, pe + 20);
        long opt = pe + 24;
        int magic = u16(f, opt);
        long importRva = u32(f, opt + (magic == 0x20B ? 120 : 104));
        long secTable = opt + optSize;
        long[][] secs = new long[Math.min(sections, 96)][3];
        for (int i = 0; i < secs.length; i++) {
            long s = secTable + i * 40L;
            secs[i][0] = u32(f, s + 12);                           // virtual address
            secs[i][1] = Math.max(u32(f, s + 8), u32(f, s + 16));  // size
            secs[i][2] = u32(f, s + 20);                           // file offset
        }
        long desc = rvaToOffset(secs, importRva);
        if (desc < 0) return;
        for (int i = 0; i < 512; i++, desc += 20) {
            long nameRva = u32(f, desc + 12);
            if (nameRva == 0) break;
            long nameOff = rvaToOffset(secs, nameRva);
            if (nameOff < 0) continue;
            StringBuilder sb = new StringBuilder();
            f.seek(nameOff);
            for (int c; sb.length() < 64 && (c = f.read()) > 0; ) sb.append((char)c);
            g.dlls.add(sb.toString().toLowerCase(Locale.ENGLISH));
        }
    }

    private static long rvaToOffset(long[][] secs, long rva) {
        if (rva == 0) return -1;
        for (long[] s : secs) if (rva >= s[0] && rva < s[0] + s[1]) return rva - s[0] + s[2];
        return -1;
    }

    private static void scanNames(File exe, Set<String> dlls) {
        String[] names = {"d3d12.dll", "d3d11.dll", "dxgi.dll", "d3d9.dll", "d3d8.dll", "opengl32.dll"};
        try (java.io.FileInputStream in = new java.io.FileInputStream(exe)) {
            byte[] buf = new byte[1 << 16];
            String tail = "";
            long total = 0;
            int n;
            while ((n = in.read(buf)) > 0 && total < 48L * 1024 * 1024) {
                total += n;
                String text = tail + new String(buf, 0, n, "ISO-8859-1").toLowerCase(Locale.ENGLISH);
                for (String name : names) if (text.contains(name)) dlls.add(name);
                tail = text.substring(Math.max(0, text.length() - 16));
            }
        }
        catch (Throwable ignored) {}
    }

    // ------------------------------------------------------------------ choose and save
    public static String best(Context context, Shortcut shortcut) {
        boolean ar = arabic(context);
        Device d = device(context);
        Container c = shortcut.container;
        boolean arm64ec = c != null && c.getWineVersion() != null && c.getWineVersion().toLowerCase(Locale.ENGLISH).contains("arm64ec");
        StringBuilder out = new StringBuilder();
        String[] levels = ar ? new String[]{"ضعيف", "متوسط", "قوي"} : new String[]{"basic", "middle", "strong"};
        out.append(t(ar, "Phone: ", "الموبايل: ")).append(d.gpu).append(", ").append(d.ramGb).append(" GB RAM, ")
           .append(d.cores).append(t(ar, " cores", " أنوية")).append(" (").append(levels[d.level]).append(")\n");
        out.append(t(ar, "Computer: ", "الكمبيوتر: ")).append(arm64ec ? "arm64ec (FEX)" : "x86_64 (Box64)").append("\n");

        String known = WindroidGame.presetName(shortcut);
        if (known != null) {
            WindroidGame.applyPreset(shortcut);
            out.append(t(ar, "Game: " + known + " - Windroid's tested settings \u2713",
                             "اللعبة: " + known + " - إعدادات ويندرويد المجربة \u2713"));
            return out.toString();
        }

        Game g = game(shortcut);
        String apiName = g.api.equals("ddraw") ? "DirectDraw (2D)" : g.api.equals("d3d8") ? "DirectX 8" : g.api.equals("d3d9") ? "DirectX 9"
            : g.api.equals("d3d11") ? "DirectX 10/11" : g.api.equals("d3d12") ? "DirectX 12" : g.api.equals("opengl") ? "OpenGL" : t(ar, "unknown", "غير معروف");
        out.append(t(ar, "Game: ", "اللعبة: ")).append(g.found ? (g.is64 ? "64-bit, " : "32-bit, ") + apiName : t(ar, "the .exe was not found", "ملف الـ exe مش موجود")).append("\n\n");

        boolean twoD = g.api.equals("ddraw") || g.api.equals("unknown");
        boolean heavy = g.api.equals("d3d11") || g.api.equals("d3d12") || g.is64;

        shortcut.putExtra(WindroidGame.KEY_SPECIAL, "1");
        shortcut.putExtra(WindroidGame.KEY_OLD_GAME, null);
        shortcut.putExtra(WindroidGame.KEY_FAST_LOAD, "1");
        shortcut.putExtra("fullscreenStretched", "1");
        shortcut.setRendererNative(false);   // the screen draws with Vulkan (EGL crashed on Mali)

        // Windows version
        shortcut.putExtra(WindroidGame.KEY_WIN_VERSION, twoD || g.api.equals("d3d8") ? "winxp" : heavy ? "win10" : "win7");

        // the picture size the game sees (the phone stretches it to the full screen)
        String screen;
        if (twoD) screen = "640x480";
        else if (g.api.equals("d3d8")) screen = "800x600";
        else if (heavy) screen = d.level == 2 ? "1280x720" : d.level == 1 ? "960x540" : "854x480";
        else screen = d.level == 2 ? "1280x720" : d.level == 1 ? "1024x576" : "960x540";
        shortcut.putExtra("screenSize", screen);

        // X++ is fine for 2D; 3D games on Mali crashed inside X++'s OpenGL (libGLES_mali) -> X11
        if (twoD) shortcut.putExtra("displayServer", "native");
        else if (d.mali) shortcut.putExtra("displayServer", "java");

        // DirectX -> Vulkan
        shortcut.putExtra("dxwrapper", "dxvk+vkd3d");
        String config = shortcut.getExtra("dxwrapperConfig", c != null ? c.getDXWrapperConfig() : "");
        String dxvk = d.mali && arm64ec ? "1.10.3" : "2.3.1";   // DXVK 2 needs vkQueueSubmit2: refused by Mali in arm64ec
        config = set(config, ",", "version", dxvk);
        config = set(config, ",", "vkd3dVersion", "2.14.1");
        config = set(config, ",", "vkd3dLevel", "12_2");
        config = set(config, ",", "ddrawrapper", twoD ? "cnc-ddraw" : g.api.equals("d3d8") || g.dlls.contains("ddraw.dll") ? "dd7to9" : "none");
        shortcut.putExtra("dxwrapperConfig", config);

        String graphics = shortcut.getExtra("graphicsDriverConfig", c != null ? c.getGraphicsDriverConfig() : "");
        graphics = set(graphics, ";", "presentMode", "mailbox");
        if (twoD) {
            graphics = set(graphics, ";", "syncFrame", "0");
            graphics = set(graphics, ";", "disablePresentWait", "0");
            shortcut.setSurfaceFormat("rgba8");
            shortcut.setRendererPresentMode("mailbox");
        }
        else {
            graphics = set(graphics, ";", "syncFrame", d.mali ? "1" : "0");
            graphics = set(graphics, ";", "disablePresentWait", d.mali ? "1" : "0");
            shortcut.setSurfaceFormat("bgra8");
            shortcut.setRendererPresentMode("fifo");
        }
        shortcut.putExtra("graphicsDriverConfig", graphics);

        // the x86 translator: fast but safe
        if (arm64ec) {
            if (!g.is64) shortcut.putExtra("emulator", "FEXCore");
            shortcut.putExtra("fexcorePreset", "INTERMEDIATE");
        }
        else shortcut.putExtra("box64Preset", "INTERMEDIATE");
        shortcut.saveData();

        out.append(t(ar, "Chosen: ", "اتختار: ")).append("DXVK ").append(dxvk)
           .append(twoD ? " + cnc-ddraw" : "").append(", ").append(screen).append(", ")
           .append(twoD ? "X++" : d.mali ? "X11" : t(ar, "display unchanged", "الشاشة زي ما هي")).append(", ")
           .append(arm64ec ? "FEX" : "Box64").append(" Intermediate").append(t(ar, ", full screen", "، شاشة كاملة")).append("\n");

        // honest warnings
        if (g.api.equals("d3d12") && d.mali)
            out.append("\n\u26A0 ").append(t(ar, "DirectX 12 games rarely run on Mali.", "ألعاب DirectX 12 نادرًا ما تشتغل على Mali."));
        else if (g.api.equals("opengl") && d.mali)
            out.append("\n\u26A0 ").append(t(ar, "OpenGL game: Mali's OpenGL often crashes here - it may not run.", "لعبة OpenGL: الـ OpenGL بتاع Mali بيقفل كتير هنا - ممكن ما تشتغلش."));
        else if (heavy && d.level == 0)
            out.append("\n\u26A0 ").append(t(ar, "A heavy game for this phone: it may be slow. Lower the game's own graphics settings.",
                                                 "لعبة تقيلة على الموبايل ده: ممكن تبقى بطيئة. وطّي إعدادات الجرافيك من جوه اللعبة."));
        if (g.is64 && d.ramGb > 0 && d.ramGb < 6)
            out.append("\n\u26A0 ").append(t(ar, "64-bit game with little memory: close other apps first.", "لعبة 64-bit والرامات قليلة: اقفل التطبيقات التانية الأول."));
        if (!g.found)
            out.append("\n").append(t(ar, "(General settings: the game's .exe could not be read.)", "(إعدادات عامة: ما قدرتش أقرا ملف اللعبة.)"));
        return out.toString();
    }

    private static String set(String config, String sep, String key, String value) {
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
    write(os.path.join(java, "WindroidSmart.java"), WINDROID_SMART_JAVA)
    write(os.path.join(java, "ui", "shortcut", "WindroidGameSettings.kt"), WINDROID_GAME_KT)
    edit(os.path.join(java, "ui", "shortcut", "ShortcutEditorV2.kt"), [
        ("            SettingsCard { SettingText(uiStr(R.string.name), s.name) { s.name = it } }\n",
         "            SettingsCard { SettingText(uiStr(R.string.name), s.name) { s.name = it } }\n"
         "            SettingsCard { WindroidGameSettings(s.shortcut) {\n"
         "                s.screen = s.shortcut.getExtra(\"screenSize\", s.screen)\n"
         "                s.wrapper = StringUtils.parseIdentifier(s.shortcut.getExtra(\"dxwrapper\", s.wrapper))\n"
         "                s.wrapperConfig = s.shortcut.getExtra(\"dxwrapperConfig\", s.wrapperConfig)\n"
         "                s.ddrawWrapper = com.winlator.cmod.WindroidGame.configValue(s.wrapperConfig, \"ddrawrapper\", s.ddrawWrapper)\n"
         "                s.fullscreen = s.shortcut.getExtra(\"fullscreenStretched\", if (s.shortcut.container.isFullscreenStretched()) \"1\" else \"0\") == \"1\"\n"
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
        ("        dxwrapper = container.getDXWrapper();\n        String dxwrapperConfig = container.getDXWrapperConfig();\n",
         "        if (shortcut == null) WindroidGame.desktopDefaults(container);   // Windroid: the desktop's games get DXVK\n"
         "        dxwrapper = container.getDXWrapper();\n        String dxwrapperConfig = container.getDXWrapperConfig();\n"),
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
         "                // Windroid: ddraw.ini is written per game when it starts (WindroidGame.apply)\n"),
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
WINDROID_X_BUILD = 45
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
    public static final String BUILD = "build " + 45;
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

            byte[] computerIcon = asset(context, "windroid/windroid_computer.ico");
            byte[] binIcon = asset(context, "windroid/windroid_bin.ico");
            if (computerIcon != null) writeIfChanged(new File(windowsDir, "windroid_computer.ico"), computerIcon);
            if (binIcon != null) writeIfChanged(new File(windowsDir, "windroid_bin.ico"), binIcon);
            // the drives in the file manager: BrunoSX's look (dark grey top, light grey front, like a receiver)
            byte[] driveIcon = asset(context, "windroid/windroid_drive.ico");
            if (driveIcon != null) {
                writeIfChanged(new File(windowsDir, "windroid_drive.ico"), driveIcon);
                File systemReg = new File(container.getRootDir(), ".wine/system.reg");
                String want = "C:\\windows\\windroid_drive.ico,0";
                if (systemReg.isFile()) {
                    try (WineRegistryEditor registry = new WineRegistryEditor(systemReg)) {
                        if (!want.equals(registry.getStringValue("Software\\Classes\\Drive\\DefaultIcon", null)))
                            registry.setStringValue("Software\\Classes\\Drive\\DefaultIcon", null, want);
                    }
                    catch (Throwable e) {}
                }
            }

            writeIfChanged(new File(desktopDir, "Computer.lnk"), computerIcon != null
                ? link("C:\\windows\\wfm.exe", "C:\\windows", "", "C:\\windows\\windroid_computer.ico", 0)
                : link("C:\\windows\\wfm.exe", "C:\\windows", "", SHELL32, ICON_COMPUTER));
            writeIfChanged(new File(desktopDir, "Recycle Bin.lnk"), binIcon != null
                ? link("C:\\windows\\windesk.exe", "C:\\windows", "/recyclebin", "C:\\windows\\windroid_bin.ico", 0)
                : link("C:\\windows\\windesk.exe", "C:\\windows", "/recyclebin", SHELL32, ICON_RECYCLE_BIN));
            removeOwnEntries(desktopDir);
            gamesOnDesktop(container, desktopDir);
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

    // ---- "Games" list: Computer and Recycle Bin are desktop items, not games
    private static boolean isOwnName(String fileName) {
        String base = fileName.contains(".") ? fileName.substring(0, fileName.lastIndexOf('.')) : fileName;
        return base.equals("Computer") || base.equals("Recycle Bin");
    }

    private static void removeOwnEntries(File desktopDir) {
        for (String name : new String[]{"Computer.desktop", "Recycle Bin.desktop"}) {
            File file = new File(desktopDir, name);
            if (file.isFile()) file.delete();
        }
    }

    // A game put on the Windows desktop (a shortcut .lnk, or the .exe itself) shows in "Games" by itself,
    // with its own icon - as in the old Windroid. true = done here (added, or not a game).
    public static boolean desktopGame(Context context, Container container, File file,
                                      java.util.List<com.winlator.cmod.container.Shortcut> shortcuts) {
        String name = file.getName();
        String lower = name.toLowerCase(java.util.Locale.ENGLISH);
        boolean lnk = lower.endsWith(".lnk");
        boolean exe = lower.endsWith(".exe");
        if (!file.isFile() || (!lnk && !exe)) return false;
        String base = name.substring(0, name.length() - 4);
        File desktopFile = new File(file.getParentFile(), base + ".desktop");
        if (desktopFile.isFile()) return true;   // already a game: its .desktop is in the list
        String target;
        if (exe) target = "C:\\users\\" + com.winlator.cmod.xenvironment.ImageFs.USER + "\\Desktop\\" + name;
        else target = lnkTarget(file);
        if (target == null || target.isEmpty() || !target.toLowerCase(java.util.Locale.ENGLISH).endsWith(".exe")) return true;   // not a game
        try {
            com.winlator.cmod.xenvironment.ImageFs imageFs = com.winlator.cmod.xenvironment.ImageFs.find(context);
            String text = "[Desktop Entry]\n"
                + "Name=" + base + "\n"
                + "Exec=env WINEPREFIX=\"" + imageFs.wineprefix + "\" wine " + com.winlator.cmod.core.StringUtils.escapeFileDOSPath(target) + "\n"
                + "Type=Application\n"
                + "StartupNotify=True\n";
            try (FileOutputStream out = new FileOutputStream(desktopFile)) {
                out.write(text.getBytes(StandardCharsets.UTF_8));
            }
            shortcuts.add(new com.winlator.cmod.container.Shortcut(container, desktopFile));
            android.util.Log.i("Windroid", "windroid: game from the desktop: " + name + " -> " + target);
        }
        catch (Throwable e) {
            android.util.Log.w("Windroid", "windroid: desktop game " + name + " failed: " + e);
        }
        return true;
    }

    // where a Windows shortcut points (C:\..\game.exe); Unicode names too, and shortcuts with no drive info
    public static String lnkTarget(File lnk) {
        try {
            byte[] b = java.nio.file.Files.readAllBytes(lnk.toPath());
            java.nio.ByteBuffer d = java.nio.ByteBuffer.wrap(b).order(java.nio.ByteOrder.LITTLE_ENDIAN);
            if (b.length < 0x4C || d.getInt(0) != 0x4C) return null;
            int flags = d.getInt(0x14);
            boolean unicode = (flags & 0x80) != 0;
            int pos = 0x4C;
            if ((flags & 1) != 0) pos += 2 + (d.getShort(pos) & 0xFFFF);
            String path = null;
            if ((flags & 2) != 0) {
                int size = d.getInt(pos), header = d.getInt(pos + 4), liFlags = d.getInt(pos + 8);
                if ((liFlags & 1) != 0) {
                    if (header >= 0x24 && d.getInt(pos + 28) > 0) path = wide(b, pos + d.getInt(pos + 28));
                    if ((path == null || path.isEmpty()) && d.getInt(pos + 16) > 0) path = ansi(b, pos + d.getInt(pos + 16));
                    if (path != null && header >= 0x24 && d.getInt(pos + 32) > 0) path += wide(b, pos + d.getInt(pos + 32));
                    else if (path != null && d.getInt(pos + 24) > 0) path += ansi(b, pos + d.getInt(pos + 24));
                }
                pos += size;
            }
            if (path != null && path.length() > 2) return path;
            // StringData: name, relative path, working dir
            String relative = null, workDir = null;
            int[] bits = {0x4, 0x8, 0x10};
            for (int bit : bits) {
                if ((flags & bit) == 0) continue;
                int count = d.getShort(pos) & 0xFFFF;
                pos += 2;
                String s = unicode ? new String(b, pos, count * 2, StandardCharsets.UTF_16LE) : new String(b, pos, count, StandardCharsets.ISO_8859_1);
                pos += unicode ? count * 2 : count;
                if (bit == 0x8) relative = s;
                if (bit == 0x10) workDir = s;
            }
            if (relative != null && workDir != null && workDir.length() > 1 && workDir.charAt(1) == ':') {
                String exeName = relative.replace('/', '\\');
                exeName = exeName.substring(exeName.lastIndexOf('\\') + 1);
                return workDir.endsWith("\\") ? workDir + exeName : workDir + "\\" + exeName;
            }
        }
        catch (Throwable e) {}
        return null;
    }

    private static String ansi(byte[] b, int at) {
        int end = at;
        while (end < b.length && b[end] != 0) end++;
        return new String(b, at, end - at, StandardCharsets.ISO_8859_1);
    }

    private static String wide(byte[] b, int at) {
        int end = at;
        while (end + 1 < b.length && (b[end] != 0 || b[end + 1] != 0)) end += 2;
        return new String(b, at, end - at, StandardCharsets.UTF_16LE);
    }

    // ContainerManager.loadShortcuts asks here: true = this desktop file is not a game
    public static boolean skipInGames(Container container, File file) {
        String name = file.getName();
        if (isOwnName(name)) {
            if (name.endsWith(".desktop")) file.delete();
            return true;
        }
        if (name.endsWith(".lnk") && ourLinks(container).contains(name)) {
            // a game's desktop icon we made: if the game was removed, remove its icon too
            String base = name.substring(0, name.length() - 4);
            if (!new File(file.getParentFile(), base + ".desktop").isFile()) file.delete();
            return true;
        }
        return false;
    }

    private static File linksFile(Container container) {
        return new File(container.getRootDir(), ".windroid_desktop_links");
    }

    private static java.util.Set<String> ourLinks(Container container) {
        java.util.Set<String> names = new java.util.HashSet<>();
        File list = linksFile(container);
        if (!list.isFile()) return names;
        try {
            for (String line : new String(java.nio.file.Files.readAllBytes(list.toPath()), StandardCharsets.UTF_8).split("\n"))
                if (!line.trim().isEmpty()) names.add(line.trim());
        }
        catch (Exception e) {}
        return names;
    }

    // every game of this computer also on the Windows desktop, with the game's own icon (like Windroid 1)
    private static void gamesOnDesktop(Container container, File desktopDir) {
        java.util.Set<String> ours = ourLinks(container);
        java.util.Set<String> keep = new java.util.HashSet<>();
        File[] files = desktopDir.listFiles();
        if (files == null) return;
        for (File file : files) {
            String name = file.getName();
            if (!name.endsWith(".desktop") || isOwnName(name)) continue;
            String base = name.substring(0, name.length() - 8);
            String linkName = base + ".lnk";
            File linkFile = new File(desktopDir, linkName);
            if (linkFile.isFile() && !ours.contains(linkName)) continue;   // the user's own shortcut
            if (new File(desktopDir, base + ".exe").isFile() || new File(desktopDir, base + ".EXE").isFile()) continue;   // the .exe itself is there
            try {
                com.winlator.cmod.container.Shortcut game = new com.winlator.cmod.container.Shortcut(container, file);
                String path = game.path != null ? game.path.trim() : "";
                if (path.startsWith("\"") && path.endsWith("\"") && path.length() > 1) path = path.substring(1, path.length() - 1);
                if (path.startsWith("/")) {   // a Linux path -> the drive it is on (D: = Download ...)
                    String dos = WindroidIcons.dosPath(container, path);
                    path = dos != null ? dos : "Z:" + path.replace('/', '\\');
                }
                if (path.isEmpty() || !path.matches("\\A[A-Za-z]:\\\\\\p{ASCII}*\\.(?i:exe)\\z")) continue;
                String dir = path.substring(0, path.lastIndexOf('\\'));
                if (dir.length() == 2) dir += "\\";
                // the icon: the game's own picture (the one in "Games") as a Windows .ico
                String iconPath = path;   // no good picture: Windows takes the icon from the .exe itself
                if (game.icon != null && !WindroidIcons.looksEmpty(game.icon)) {
                    File ico = new File(container.getRootDir(), ".wine/drive_c/windows/windroid_icons/" + base.replaceAll("[^A-Za-z0-9 _.-]", "_") + ".ico");
                    if (WindroidIcons.writeIco(game.icon, ico)) iconPath = "C:\\windows\\windroid_icons\\" + ico.getName();
                }
                writeIfChanged(linkFile, link(path, dir, "", iconPath, 0));
                keep.add(linkName);
            }
            catch (Throwable e) {}
        }
        // games removed from the list: their desktop icons go too
        for (String old : ours) {
            if (!keep.contains(old)) {
                File stale = new File(desktopDir, old);
                if (stale.isFile() && !new File(desktopDir, old.substring(0, old.length() - 4) + ".desktop").isFile()) stale.delete();
                else if (stale.isFile()) keep.add(old);
            }
        }
        try (FileOutputStream out = new FileOutputStream(linksFile(container))) {
            out.write(String.join("\n", keep).getBytes(StandardCharsets.UTF_8));
        }
        catch (IOException e) {}
    }

    // Winlator's (BrunoSX) look, once per computer: light windows (the file manager as in Winlator)
    // and Winlator's drives: D: = Download, E: = phone storage (was F:), X: = CD drive
    public static void winlatorLook(Container container) {
        if (container == null) return;
        try {
            winlatorDrives(container);   // every time: Winlator's drives, whatever the computer had
        }
        catch (Throwable e) {
            android.util.Log.w("Windroid", "windroid: Winlator drives failed: " + e);
        }
        // the dark look (the file manager as in BrunoSX's Winlator: black, grey 3D drives) - computers
        // that Windroid turned light before (build 28-33) go back to dark once
        if (!"1".equals(container.getExtra("windroidDark"))) {
            String theme = container.getDesktopTheme();
            if (theme != null && theme.startsWith("LIGHT") && "1".equals(container.getExtra("windroidWinlatorLook")))
                container.setDesktopTheme("DARK" + theme.substring(5));
            container.putExtra("windroidDark", "1");
            container.saveData();
        }
        if ("1".equals(container.getExtra("windroidWinlatorLook"))) return;
        try {
            File systemReg = new File(container.getRootDir(), ".wine/system.reg");
            if (systemReg.isFile()) {
                try (WineRegistryEditor registry = new WineRegistryEditor(systemReg)) {
                    registry.setStringValue("Software\\Wine\\Drives", "x:", "cdrom");
                }
            }
            container.putExtra("windroidWinlatorLook", "1");
            container.saveData();
        }
        catch (Throwable e) {
            android.util.Log.w("Windroid", "windroid: Winlator look failed: " + e);
        }
    }

    // Winlator's drives: D: = Download, E: = the phone's storage (Ludashi called it F:), X: = CD, Z: = system.
    // Games that were on F: are moved to E: too (their shortcuts point to E: from now on).
    private static void winlatorDrives(Container container) {
        String storage = android.os.Environment.getExternalStorageDirectory().getAbsolutePath();
        String download = android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS).getAbsolutePath();
        String drives = container.getDrives();
        if (drives == null) drives = "";
        java.util.LinkedHashMap<String, String> map = new java.util.LinkedHashMap<>();
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("([A-Za-z]):([^:]*?)(?=[A-Za-z]:|$)").matcher(drives);
        while (m.find()) map.put(m.group(1).toUpperCase(java.util.Locale.ENGLISH), m.group(2));
        String moved = null;   // the letter the phone storage had before (F: in Ludashi)
        for (java.util.Map.Entry<String, String> e : new java.util.ArrayList<>(map.entrySet())) {
            if (!e.getKey().equals("E") && e.getValue().equals(storage)) { moved = e.getKey(); map.remove(e.getKey()); }
        }
        if (map.containsKey("E") && !map.get("E").equals(storage)) {
            // E: was something else: give it the letter the storage had, so nothing is lost
            String other = map.remove("E");
            map.put(moved != null ? moved : "F", other);
            moved = null;
        }
        if (!map.containsKey("D")) map.put("D", download);
        map.put("E", storage);
        map.remove("X");   // X: is the CD drive (made by Windroid), not a folder
        java.util.TreeMap<String, String> sorted = new java.util.TreeMap<>(map);
        StringBuilder out = new StringBuilder();
        for (java.util.Map.Entry<String, String> e : sorted.entrySet()) out.append(e.getKey()).append(':').append(e.getValue());
        if (out.toString().equals(drives)) return;
        container.setDrives(out.toString());
        container.saveData();
        if (moved != null) moveGamesToDrive(container, moved.charAt(0), 'E');
        android.util.Log.i("Windroid", "windroid: drives " + drives + " -> " + out + (moved != null ? " (games on " + moved + ": now on E:)" : ""));
    }

    private static void moveGamesToDrive(Container container, char from, char to) {
        File[] files = container.getDesktopDir().listFiles();
        if (files == null) return;
        java.util.regex.Pattern drive = java.util.regex.Pattern.compile("(?<=[\\s\"=])" + from + ":(?=\\\\|/)");
        for (File file : files) {
            try {
                if (file.getName().endsWith(".desktop")) {
                    String text = new String(java.nio.file.Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
                    String fixed = drive.matcher(text).replaceAll(to + ":");
                    if (!fixed.equals(text)) java.nio.file.Files.write(file.toPath(), fixed.getBytes(StandardCharsets.UTF_8));
                }
                else if (file.getName().endsWith(".lnk")) {
                    byte[] data = java.nio.file.Files.readAllBytes(file.toPath());
                    boolean changed = false;
                    for (int i = 0; i + 2 < data.length; i++) {
                        if (data[i] == from && data[i + 1] == ':' && data[i + 2] == '\\') { data[i] = (byte)to; changed = true; }
                        if (i + 4 < data.length && data[i] == from && data[i + 1] == 0 && data[i + 2] == ':' && data[i + 3] == 0 && data[i + 4] == '\\') { data[i] = (byte)to; changed = true; }
                    }
                    if (changed) java.nio.file.Files.write(file.toPath(), data);
                }
            }
            catch (Exception e) {}
        }
    }

    private static boolean gamesUseDrive(Container container, char letter) {
        File[] files = container.getDesktopDir().listFiles();
        if (files == null) return false;
        for (File file : files) {
            if (!file.getName().endsWith(".desktop")) continue;
            try {
                String text = new String(java.nio.file.Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
                if (text.contains(" " + letter + ":") || text.contains("\"" + letter + ":") || text.contains("=" + letter + ":")) return true;
            }
            catch (Exception e) {}
        }
        return false;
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
2Zx1P/I+6L2x++uujectNirfa+G6cn7V7sNDUvZmmZn0DJ7Pk6Xddj06w4o7cpb1Gb8rI9Y577TiaR2u75glEx/hfQwUu68Ye2W1
kjctc1X8os3X/yp3PbDua0JUyuiXk2OHzx23Rd91f4TSdu7GfqXjb5zamN3cTZCcM71PA4PI2fc7Z34L6uMpXrWyZ8ikhGWx3Wxb
nDFoc1i4ZZxJF0m9+xxVormP3q1+0qVjT9lmNlnrtWxKE0ebgraStFOvBiYtn9xm7TzeU9e0hh5nOvoe0roFNm354tnEiryzskSP
cWmaNXc/NrNOON3w217Brlspw1dZTCxgGXbNanTazGnnFNtBI6yXv97xo6PNXJWtc/KtN74Wa3oMb/Zxf9qnxZNkq2JlqjPjBmq3
X0xPbf9+nEj+5q69qUxzZUuDg6nvMubKVqp6SlhvOtW3Mvy2xrNTe8mBv3InxC6JsZ+9NKf/qK+JztsunfMKnfbge6fCRfZjvuZz
lw+A/dXUfneTX8Tqt7PY4pScdXCl2fCvSwZeD/l0JOqX+8W9+wI+7Fmqas9434YBd2DAHRnwy+Q2zvdKwl0Stji/nddM7HDwRHFL
s/mbJMnNVt1oeuWmvL5/93m85a6ylG3+649m9kjZ4fzy7ojvvSQn9UURMY3abziuuTSvcuBT8Rl+5ppUZ+2OwJez/9pxrbds//05
pQ1NZy9PNK+7v17JgNcw4FUMeDUDHiYdt26WcpRHzJmR0u7JpyZEJA9qYd7BTZDapPmdG0MGP9Ab/XDB4g3Z3O37AV+DHK+wGXBn
flDfEw8vSc+Hvul+Oef8JbOFJa4983K4Zx1h/6rf+EUOo7x8Bty4/vZx29bmcHclw/vGHfrmMp7nMWDPpXtWN1+by10TQt1Y/bhP
oKbNLfe0s9tfZs7lz/XreJ4VNS2Hu7sPjMf9nMmCPSOnzHyWw5W3gPqOdZL7M55/6puuv2RHDnexK/W8QZ+yU2LDY+I9H+Ivsk7u
fuvc6g5/0ckk16SE/OKsQ8l6rKUGkdYfc7gb4lmT1j87VG5L77B19bvm1WFQWPh02Qkz73uNV0jyrPbme+y789BtZcPC4eXrj2a8
PTWkY0q8k/jSx8KsVk4HXj98OTF64gZjycryD1blPy3MFzQ+J9pnVuSccGZkUeLsNYMyTRqPmTfruOP2c8IPzhalmTPMplqd+pwt
VDTihtzcdufTqZCEtcefHJUd+Lkwxetw84H6Duol06WfPfaeNDQKGNh9atuMtCWltgUu220m5ba8P67Tuqc2ggEF+oIVoQVjFsQM
3OLL6I/znz1tT8H4nkd5ysU7DdjDXzZYueIOd+tLlK+kDjNMKP7xIc1RGOPhsDVIZKE9yXh/kfUp36lZOdyNWyC/e94vWIzvTzDe
12M8ZzXJ+chpmsc9350VM/H7xxu8u0rzgzvvcI9Zw/MRhvqdGXDyY3HVx0lsxwNLvcyGfBzj0Tu/c+HE46bO8hzDRWbha69fquAH
R23MdVQ1uhHtc3jpG9aRS9l7mkH9bmL9hOsdXPsNenUum3tpAeQX6PyBx3vXpmhAoNnOpyBfsrXd2tZ4xQ8/dguz2PcAd89s0osx
3nER+6d5+Va6Jy57tVc2+XpQA2lsxpLBb53jzg0PWuXw+YfBPGeNz7sEt1PP/r4/uLjor37mFpWbDGJddrp+uvKo1GTpqy5DVmb/
LJTtLmnv9Un2xViacXri02s9HdcYeH65e9mm27wzVxeVNXnqfpiXleg199r4dEm3ztmumU7Lps137bhU2rG1qmhZStQSyYmzPUwb
HZm91H14p+b3fia7Hlkhj07tMK/fPX3rVS39nrvEdTt53mfEEe6w7ZXiQ98+iZWjB3Y65Px9hvGyhQ69vXs67RK0u9U/KnaI2cyh
hZsatXc66jKtq6nz57F7rJyaaUcfl5z3vVGaBVKw2yFLEpeL3URHjV4btAi4HOQnv/K+mQFXsMbTKXbi/rLEyT+jh3Tb9bfzvkHD
Z8dvuu71uvUyx9QoT2HCqbA2W9ocfJR5tUNQgV2l85afrxf3MyrsxBuU4RN4ZLl0TbZnPdW3/qVXhGscrK4kCVLUy3LSdyx3DJxR
bP2mx3XXZaNbLVz9ds/unDOt4j98l0r35DmvP3QtWPNutJDTy62FZFvcxfAv0iGnf2a5HP7oe8t187Ap67foBxmdaW4jKG5Q5rx1
7xjt0FuvnzW88qZo2uRu7pdu2puxDxbqTWONCPIUbhQcGHu46chfdyZc1n95dln6SplyXn//6VeW8TrcuGxSOMBEtu3C+/7+d4e2
tTpZZPT+maVDTN6QVi7Nnx3Pfnh83IJe20VJdxzSjxtP/x64+uhW5/6NpMkeppPm2O2+77Mr+pqvZaCH4nHg+CGbxk435CYs6jXn
i/DAEuMj83p0Xd3a8ch7r1n9XLemzjykTjuhvmxZNtZpwk3x6Z5L5Ovu7fi7v2B2yqyBV92ODeTsPKznv/3I6S7Zm+Lvu57j7/wZ
3nX7dcWVTT9Uh98LNm487+uSa/a9FQM/O+55Nich6ZDT8q+BrLP8lR0SL/Xm952Xxz3eCPB/w5BJKxlwUuat7MU7c7mJi1mTjA1X
Lz5+26it2grktQVIH/bx0xb3vtZ7To54U1bcD+e0Hk9b3HJfNdk/zn3JqNyoVcPbnjbrmZ3RyFktO5uT0NJ0y5WLJaafok4NDpCc
4p25KsufcO80t9DLs2+kTG5X0WfthhdXl/Sas/FW1Ci3dY8H9pGFbD8Fz+1qPx+uHRXa4iKUbwXlZ2T1vRzeO15xKZeb1oeSbyZ0
HOXcQpDHlW+C5w8tc0bM67OGf2O2m/yI5leESRNZ9ud9Kb2dDrrFh7e82fJwslI91a7b3r6nnQ61zy/p8XDS3PknH3Ntdjdw2Baz
29kiKTG90xqPVxcuLpUkbXR4siLP+22cb/nMe0/zxUnqI0aaFO8f9fuvz51TP0ua1Pt9fNceO9y2/NXySYLmmXT3jkllnXlHvkd6
5wwYFQ/8VBQ3dezj5SafC0+mtzkX7qI613vCdedi5eeeH65Mdcnjpo2D9W7f4B0Or1emvJRnc/c2YfGO3l8/eSfn068JfYw8Vi/a
3P7+91vxHcSZIzYe7C09lNyz2ddW/eJz71TU76TJ5a5ceqrXJ+2o8e1uHuNNDTzrcebvPTNYOfM/7Krf+O4556vCxd1uxKxSV4at
jpp06lD7TOHiQnmzDgeCzqw7e9Pm/apo0fFlLhHGbncnuzHwZaJ/atXZRXdkqVs2Td87o8lbg3NRz1YN4kp37Hbs03lEwUv9bq8P
3X7Nc1tc9bYFN+1Iq5TCLg/8RuVw9wcjfhjubMGqm19m6Jm57RrNlSbstLp02GUDv6VJ7+CyPAeXUxO6c3Nd5nZtXKC3Sd+3tcfZ
Hb6cGJtVV1syvo8Z0XJpkiPQ4yKKHscEzml9dUsud99QKO/6Vh/287r8wb5p+YebR84R7Qy4FzJc79Z5h4GlP0peAv2OB/o+ZGSZ
bWaJdOvzl64rRxyYvlg75y892af2LeflcuUrQDZo4JPdk9EfKQz8T7Vb0WzxzjzukqsALy/aOClt5DbO1Wzupq4wnvUT73Q4Ih1b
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
9zDo0vUpzTfuYPB7SQx44elZ4wdvPi88fcTmkcw3YUr3frtGbrmTx93eCPiXa0u+2THyT2wZKGkW3dxsf0vcb9zev2eab6fBa/O4
p+5R8g/bTzZnPro0N9v9SW/Ssm3Fh/owvo/x6li6+PtKx4trPvVdPWzAu2NJy1gnvUe6p+6Tvjq+MT9t5kOfZxcm6Ml27Q9arJgw
ziD0k0dYt+SPsu0dTjeKDTkn2zj73tyjAeecVo6cdtjxzdV1M3+lv3+wwVV2lpf1pMmgY/5zCq8efzp3u9PxZVesX5z/BvvdF/MW
Wh8SXiqRv5jYo3LHhY8/5ls/OyBKddrteGhE0PVdDlu9+yZVOBz1ib3pVF9qt/GO4a6OX7tIlM2jZ1VsuPdq0dKVu0pfJ4pPPNz7
2qlXr2Uqz6WtMxQljgnRfn9xPG+MNjs4fFvDsueSQ6lOtl+nzvaelzrxYOF8uWzleG9j5+sj5kU+53V51NreIWZ9/zmLO949cygg
7HnEqingNmzgPZ9nS7st8Oifc/ncepcV5jd38k+sOpVTeE793MzOKe3p3J0N2s7d6vG3PfvXtFLJksTBR2+8qUq1GsVN7n6vleTA
/LduypcpU7YvdUhOWrpAdoalV+9sgJVrn6Ldi28/vOqyjv9ifI+ZHsFv+zmePTTKxWnlsJRlQb1yv8+Xp9cvO99ZFNdwTs7ygPl7
RT9+uS2wM3LYnXbINGXkzFVdHpqGrO+eK4qvSsldkvrsqZd49sib17o4LwqMf+l5KHVxsevexSePjAM8yln/wW6G7/hZnC7a9JmC
xOXGe7ipsm+8BicH23ZOk66MjmqV1ypn44Bbl052fezumMJfqN209JpgeYHm8QjbC27H5J3ndbFqPeaJunPL0U5Bbut7H21j4T+r
RLv71bjiV1tdUrc3MdWL9/HO2ZT/c0W7o86HTwbFifUDMxccazgvb8tq1/W9nW8p9LrPTyyU9hva2F+00s/+yqoJzvN8vkc1Ozw1
Qbr0ou2ZMRW9n55Z1vYn98hL1yXuTT+vrJ/6y+eIzPCBdKlLzGkTPd6VM6zmXa/eGHzqiceq+9O7J6jX2A1MePIw9kx3p72L/uLa
7h3jOz1h+PCXZ5+6nm44elm3c7Hddp2O2PyzIVe2bfbE2azSt2EhNqcufJvzwf2MzRO7V3o/nTWL2vdJ6z3M8VzcpHo33mdvjZi9
XWrqYSBZN88hJc90iNuT3UNaLD21xOXkx4utLvc6cqTg7tlL+6+5Oxw/fmTG6aOSqXEdT3w6F5It2+o9b/lCi9CVyTt4u2OafZNd
tGwa7nT1aNP8wu5ftifWk8TPdG9b2eD7yM0f5AuEbUM9jn0dsdqg86dXGzddS8pqM9N5qf4cu6Y9slv9X3y9ZUCUzfvHC0j3gkhL
d0hJSMgmuyzsgiINAiKCKI2AiHR3t3R3d0uJtCCCIKWgNCqNnvXn/5znee4X5+Vnr5nZO2bmnrnmmu+Y4C9SPamegUdo/EymD0Qo
WD8WvKmnlANuq6GudH7/JNFUDk9Yg3sJ1TwJozreU/7oODOHZn46jexMhnBzklJDycvouB4P/cLmWVN9tVPDF7/bVdbvvcIFDsUL
srDvHXZ+vUsxVWxMhKpU7OK7np1+l2+xW1IhgQ7bBfb+sZMXzI1oFSlY+XofWvdBcL4Q2X1U2i0rSqcfjO6a0Jj4VJOuEDM+ZSN9
0YRNo9yq3r+oV5LwXZW+jnmG8DdMUTBW7GvLqowpUcz2wSS0p9K91wITDvbELXn722Dz2oK+SHKq80R2uMRNjveB60xrbt8r0v8h
hrl4VjHLDC98INehS+wbGB34xJSb2kwt7dc3acZGR2c/kzKLnss+zZJFEip2lEly4wPTmK4eDKo242GT1PQUC9HOwfHTrFy10kqh
acaBfauimYcPqGg+w4OPqApsH2O9eDWTlwY+qGh2xf6Aa3O2MLrF+zzdf4yGherlud0m4KTeUzV8cZ59gQ5W7z5cbjmLcjPxLhIR
74MV5pYV4hOpa+c++/RJeOiBZsxjXVg53DmQSqb0Nc3hA2TV3snLwy+tfFW8yJ31j8Vw39ULj4eksjLpGpbKzRwS2HT4kQPPfY9u
Wb6upeIVA43GXDA8SO3xN4qTeeT4Fwy2GY/aZg6zFtBwdlVKLzkF0mYeV7JUCvsddL7VSGKjBE47xvaW7b/oNyu791mRgVEzi7Dg
V+oFw/aTKj/CA1IZjYiYlZfD4dcZbzHh8Qaan6Ny59QVhM1E8rj28++4epYgs2zRwbm07dG+3VqVU1th0KB7YWTiMinPe1XDb+z4
7yLr/HMO9Lbt03IX7FnEfuhDi1KaNF0M+PsRqnebRlSYNDoxlqMaTbPlkpSTYQvCSZDi43UHOqlhp1cD7+gqeHlQncySUmzQokdo
QoehVz/4wSV9DcIcP0CbBTPFpbMHBpDWYveNPTN/04XARpXTh0ca2bfW9h46ZSkbXrTjJewgMUk5ty0YD5ljEOtSu28kW9V9sQVb
U5dPTZmot1NSOGGaQTCr5HiGXF/rAa1ar58rmEIlIeqNyVIOVaKY1x48rhoBaMsvZyeOtnU2bxh2JXpQ5Su2pn1OVQ0JFa8CA8Ur
kEUsZDYjuoWjv6WMNTLbqqEN9WJOnzGl+X7yzIoV02WYJEMbv0yOhiw6faPVkM4P6IRqIR4Zt8Y+wlvsXm1LDODE8RtC80Kc875L
nU0Jn/wQRXN6BfyczfaNyhpUeVduILK/kMZpgBveTcpdYX7TzAUuVHiqJnYtWfiX7YOXJZ9MNet139elaM+VPLniH9otgFaNJqUV
o/146aJjp+DZ/woP2knO67dVycIvLmtSdKHVhC0XLe4slYTFA9sfyPrlsxGUMyS4l/P7vRVSI95Xc7zMN2TgmUuPrRzPm3+9gh/2
zfp8hHftcTzLEtmQaGBOllaLSEAm9M4dP1+EFfbdNbJAlvVgWjly9sCIC+Y9ogeHSJsW1dp7vnBlssHANk6vlsc/kjVaaU1lSaGk
OifhVlBMTy0qedjFLeB9QBM0LU0Q1qmnms+q//zZ+41TeTAXzXRNjHpbicBId798mhumh2WDwATTBBOvqdROaaqWvDN7UKuHzB8r
3hj45iWwGS9ViLFaQGZ7fHJ9RUR2XJao8CqDgx7bLICsRT9xdHGasiAh769G5/nZeI06pfusVr43ZuZ+pN5s8iRjRddsRE+io934
DTeiXqxdd4H887UXNGPf8VFv1YOQM+/QhHvRJjoEeb+X0IiyTfMhy8j4dPb0FKaGVCN4AFvZC5f1xYsbcddRUN0f6kVbmOf0kb4u
hD/Cv0PZDyHxRI+WKAQveKJNhBe+EJOolhVWBXvdsSv8fF8t1la/FRPpOuki0zx65KfC5XPZjtUIYWwTMKN7VLLtILJ0nB6v3qHM
e9vd912cGTF2ifYsGp2fQBzOWctD8j1BjhLeUArNE+pzkeiPFOZ/j/LiUiLCppZe9g6rIXQnqkMbp5+1aQQf65tQUy47NAhijW1O
AjBRZgfsLS+MB9PKMPelrc2xoZmS44jkTNR1liVvyfACVHyz7YrGGQqa4u6jh42wgLU9cCTk8akhe7s4m2Ct7grOc+nQV9emcBfh
fcv3Ik0b67P8XEjwVydEKKkq2of5N8KHJ3OsLENlDe9Srm4m8yai8N289CWtyHN9aps686+KkMZgebuuOSmFgU5PUdgQuXrs2djR
z4zLnCSjG94uv+fBVXNs7gXfK3Ojc/XuFZr4Y0PIeofDQIVnhMsfZoNHRWCZeqbkW1h7JxJp2YkRQWJwFo+Q7trn5Y1dPoEUNftX
avVqviJnXuLRsDBNfxeyWUyQ3eGVOQp52rVcCor7qqbgwt03s3yc7ndZFVxmP9whwfhjHg0H0X7PHKkP3hs7DFQL0tcoHFCRH0gf
oBlddfyMSIoxGs3SK60ji/7wmtd8GZsK8bO8RipWQmJZct/tpRKyPN6GnSiQanPiNbVd8aqueuZGonRovKLCusvFQEtEBqRkJf11
uZyIBTZggGiJ+QSZeBZCZUQzy8Cp/H097d65WrHE6Qj2oIgcL/VygeWlPraR1eEBHY2b4m8tGNXeY2ls4qLnXpEwNNYgTcVk5ise
urDjt8xv7YfIoMNTyQCtX5AmThECy1S5B9damIMIl+c0063mN+19rFJQOZ/4Jk1k1RrKNvM8jXyD55vHShCj57CScIIqmyUET5ij
YocPcaZmWO3KVH25z1NmvosyUllhjYRvjKzUM4iyn4k1+Xx+c2o+dJlg2eSgVck4a5ZU5zRMdGoTR2pm3ZnqIc+4jvAcsubqEgPT
byLxG9kvH4y0MahGieYMtnQ3IEbEXOYeqyih637JIXhGx4nlW9kgUSy+yPLQtVvhhNvr9PxqPj7JpvA6UqdpPKXDk6wXbSZf5adU
k1HYMOosSxrtD0vtnkxEmu1vjz8zm/Xqv96f8m76lafpy7h2vvP6od+4krnz2YIHxF8XdfOoy+L7+zkr3KfsFNOQayj1JDffJq3V
35f26zwy2OZq5dMeRvLcF9kkVRXvVavd7t6q2GE9K5yp0l/snVLL6tpzeGts8BDsU1FkWF+pEZy3O1JvXbISSXhrQ6CLDpssGc75
bDOUgxKqZUXTyUIb3oabj0lQluEDWDfxi726Q7ZaNG9vZLz9vBqfQ26TzedeRAGhSNKbKb4clqZS7Oc4frUGSW64wSMxZj/TnQqy
FmZEKurne/ZyipHVy/MDs5KH4KwQLSsP0FgS3YOfd7sacftt/vhnrp+HkwJ4eXI5KNQH509dJ8VTkeBwJgHYQQAWDKP1lk5RRDf5
iNreL+i2oAXYyQGcaeYP6dXshLbVYxk+jYmau3+V1eRbGwN19eDmdytXmPyUK+y2+doRTZc9+5+iteS2h2MYZ9S+azZUpX1SOlRB
mv16KyzRMwWq9vtbHgWgfK4XMIG+dhLNbKM8BaP63Q1mK7C9UFYBpJZCbpX5DUE1FSA9JYD7wR7NC78HoY01nI1S+zVkK1KPFdJQ
taqxvCWPfzk8e0Q9sOaT0Dan3rZMJZm4N/Cgntq+L0TIQT1qlzTgQpRXujh9Tf9L8xEmZiK0UqpWf/b1qvyjgk2Ies3jZdUNG1c7
tV06PHCMCTrd7e791vCrEAvbW/75nyYRfifLr2QmhGbB7VaSKS+vYOow2zT3RbiiaAD1gRbAVACmBjAdgEEAZg+zcxeoh0HjSMg2
KD52ltAD7EJPyxPGnAvBPlkPHrRy1b8sZHDPXH/5EhUSom1ItM9jiQdI77v03/n+nKSxtsyx8rXsS1B2ROzmQamHyOtbpWhkSbTo
d+ESckEJkJm49t1MzShCPiGr1gmdR9LFxnC7LHiup5otO/6w7Abt79QaHhKNkkljKeL34HpNGpVWxuYE1dzJmQceX7K/L9h6UFPR
zqrlzhxPzRdwaJPSB+SAb5Zh232PGXQPKdTnvU0jujaT1NMCC1dvRTwwZqB1JqCF88NTv3zOednB8q29a8EQQ5Kj2Sq/EC5bO/Sd
AnA/xKd0u25TaNXG+c9nLHpPf9JrsmhVQYRgWZPFXBH8UZx5e8hnGYsqmAYrrVMheQsfcKAJL1SBG1bNR18UcOTRdPmOUHGQjQdb
xjYp7c78um0N7hkd30eODI44et434eDnaSNtlLkpr1mKeOV1/mLq9OAR6caNMwy2MkczjCJXkRPMSuCIGuTS7HTJppE20RcRuLFo
PZYPwgQEyyWs05ucMVJNftqaWYQHP0+TWZw09vMg7hxkFLTRzCTQTrv7cmIALHT103fOT5g09Qz/6feMkwGGi2KOhi+hscILFBHu
wVKSnMTfZKgPsOlPt2gNpFUF1Rr7KT/1yCFCWZb6jCUD/ZUIUukE28mxvtvTQoaRviZxUT1pSqUCmDoS/Eo5CUehxgilhHh7AUhF
8Ne8X9ukk3O9ZCH3at5B2uepZHS1axYknPGWQ3/uQPLxTRZoNwKniywOrbmObFRbCpAu19JXlarjhZ4gozmQ7QN4iwKQUmL993Fo
XkNtZL6Dr4l75Qrzm9xnJt2bN1RzpLn0UWL6Ff5Ibs+3dR6avln+LgyinS+IvkJTJdJ6MOmpsEXFZ8e5kmz6r8tCk+FRIhkZZTBq
W/syCV7OglxYEv7xoaK2TE0pnW4B79EAJB/qnDxh2Y11Lrx5bMXpg83uX9ylPOgyGbzpBIt83K0RxfuqyqHFTuSq/Me2r0wPYGH3
JpOlXsC75Z2kO/2oEOASM6wc6p3DIKy7HR44twoNItqlHvhqazC4d66aKc6nmRNIeRno0joAK8umE/xVgq3rQFv+QJkVpm/tzI0n
JmKLlKrNk2Xjh4paeb0CKGiQAZSsJNBumvtaHKYI2sZbamX6eJMkXq+ZqD+9Id6xDIOFCox5nlLXmcT90EjZUQyBFZ9CgoY9f5ZK
fuIm9c9gg2V7UK2P42V43sEX0TT2CkeFrMrI3I3L7deWuqvT6ceLTOpRa6RwocI7ltdqX+YxQyXNS5dVGdzcjtpVDt0TWQaHDjSY
kAklaRA6E+gdqROC48zWPtxBXsj6ANpz0HRu5k+nNYzvve3sR1GKxBLlZFAQ1TooFrdflZMyzYq6N0CEp+KTZvwC0e+OlxcFSDiN
0u1uTY2WQ56XS9YPnnXbpiZpVWyrxSnag4M1P2wtS436Srt/hwXLOfh+j+RwKM6K4Kkg3wH7/0ju5BWN5lzoORKaD+pHZi0cNnpy
wOZ9fhalHOOXIjNoYDdFhT53h15Pxnbs3oMVL70yIKR2VmMonE5ILe5XrxRZnzuSkfUmB7RnbgirfMLRPjgp8LdRrdkn8dPc154X
czawak/pLXfD8uy7VsRFTyKLVWOpc36iAwY/W5V+OL+bmKzaCtuxy3z4rfkT4YddSI0/uIbCEJSc527JnZkYkzPbgqqKb98MrJA2
Ehtf8Hs02q/a9TGLxXgU8aCg7nWUtXUvstMVKwHrDCkaWP0VjS/WiahoUQhb7K//nZ5byggNT0CX/rp5pFl6sMvVTaFUPESCKXG2
vToyIvLyfss112fHlrCIu8TXvFXfphID7ocAwKQAJgQwCYCvAJgMwEQA/pmnoj8RRIou3BbVefC7h8y4x2Ww24IZHv5RrVNPKWzm
DndspnfLW0wg7TdqacgLJ7ehmUOLfD1UboFoUt2V9gdsQn5wW0Q8JspfmZFhm9JUOJnHAj78AB4vdDnsUsV31/V70q9SmCy8/Lmw
63sWlYsRUXL+4ngYJr9H+XvyYbVIF1Gi8FZvI7ZO1w9eeddBha1Uq2Jo00WtknUx6BOF4keFy7BxxG08ZJJubRfdnVSiEbr2L1Ev
xlE11urxeSJb1WMjMUbn7lcRfo33NF0cox45QUiFqkol1IOTlOiORGzbAnXvkbqRDcKLCsuqdAPoWFSqO75wkfVjIse/bbpVQ2xF
CXTDqKoZNKP3jWz57UwJtPD/uz6vDWDO/1Pr/X8ZD8A+v2VgGntjoMqHf/zbdBZa+8rqHTxToPisP+ORnVYSwHocEYDNlkbafvf9
E++xNze1HyM/BeoKx/m/W2TNLe9XFr1/7a0ZT6LJu6vTDPYR7TtbH/knfSnj0E5z3CSo2vWPv/xWAZ7KNmm11jgoiRLPZ/DHbmD3
HX+Of/OyENjl87/yT5Bjhx98nwLlCfyJL9j2Jusr+rbdNoPyY7f8YDVi5V0tkeN2mYCLt4b9jbfOBuOrBWnj4p0bcf5+T4TGqo5A
rQt88v+LL49suuN+ydYDLmTIoAxMorhf4jAt4q2yiAkLPPk1efKZo22h+9kygyemkZVzF3eMyvKzDX67fUITlM+6tMRNcUmbZZ7F
XdqAMVBOH+55ikRGc39EhXwaS9RIjSS6yrx4+9mltBtDXMFnSEMCb4B1fzHrsmywubLSOMiXEle/5dMd58mbT2CiuBOgOu8fKmXM
uUrwElx5XTYB6ljF2VmY7/bH5iW+eyWoEYBf9orY8RXIGfQb9fHbU1hcIIPl3UIomxOA8bZifqjS/XN/y+Jad3y2J0ChZX/iV5LF
kID6ogZgGgDzATgGcngriXIMlD3+J76IvDlB5FvC26/LqO7fu5Zvoo1ioI9vd+c/ZEpJebncTDtVeOjz0vj0QQc+ItkPZtq1D7og
M9zPzRVogLRTl19T+ZGZLvYNwf3tDQyW9/rppsA6lN52LOChn1cv7mTCgXaC1gh5MChBPNlbV62VPXN7KVRdmZziLgb0xU0jrzxG
coJbkNUm5xlHwmm5avQQmcFmsBpt2q6yMPvaLCKQtL0/eeGm3k0vabqBhGxk+8bjDJt3s3hZWAMliawcteS04U1lZXLicnPVfYNr
t9VLdNwMC7y7/csiuOJKt29CfaV9vKdkeneFAfEwMUThyrFHU6Cokr/xYY1ZBAUySpOgjNQ/9T+lFEy34Bx43RcehS2+zk4ToQeM
v6namRRWnmtApn26srCSdbfDArA/oBvd/S1WDldfE//W1x/gSaXHSlOg9tI/609CCy+MSVqi3t1WLUudHXxOG1BeTfhTIwm3/yL8
Nq79gjY/J6Q9NlDBnwRFyvyND+xlHQJdp5vBtLyul+jQOeymBtxPDj7youRf63OjgOvtAfAppqh0I8oAEfLhpJ9w3vntCMDeDeDn
775LqFlOgqKU/jwf+ac5HGPhXGSstDW/8RbxKd8ih6CfaDvZp0HhMn+fp0Ghs/LEZ4hmVbc2VyvEOPLNR0fuC5ersOimflui8tX3
Erec2f6tjwElNb2MvZgAJb//U755GLNCLamYwhSoOf8vu74ZNHsaiuPGvywEuH/6ZcB+GQDjPWNzRNpOguqv4P6vRfggFF6T5xJb
jArNI86pFEkvIkMepVnq82sUcfYcR5DarWW/JqWlf4aLVz3AxRfYOf1QBbQffMD/R9cm1dS3stA2ZuDKl2EnUQakB8ZrtQlszyne
hqjWkKuPf+B9d5dQi2ATwoaLdxb9G+88Bsh/AFgPvZYoTZsgOAWKUfi/eDu+iqEEqV2w70NHRvQEm14c1REVk/Usok5/1txhcd3q
Xcgwzc3hZHSJM0JQPMd1iD2wmcpIfEstjnQqQsoQ/314XHC8a/kpOqxWJP51wZ2YIMD9BAC4G3B964Dr+wFcz12+aGfE9V+RtH/r
s8RXMhkFQ1w87NnfeNjOShBpMIWOxisnnYgjFL6tMKD8N+3/1U/ZA5R/AWBV6X1uLx1W2qg/30eRSeY7zHSuE8ufofE+7D7IW+NO
RAD9FWoAEwOYBsC+Mi+m2Axr4WGlvdRtm9yv4m/FPuhRZUH6Rqo6/Y5weKsj+ujym6qdZjpqvKZIy/O9bZH9WZMVCJ14EMQIYtq8
1oin1MCd6o6u+bH4y02zL13ifGABOrSGKoTrqdgrwB4bXueUCS7KAxfkdzwdFw7EnN6dL3B956OawxlLqe6c4hNw1ZiMki0EmvFU
i9q8K6AjUMqDvlDlUrWek+GHVz5HWyVzTwwTDSc85wAEtcqn2XRxJOe9O8uuXjj9LkHp/Jcy19PE2Ge473ccy9/22rUk9aAh2AER
022qV0+a/yos14KTJCIBHUXnIDfAXdmsZyaUC/mWqpqieDerUUuHX6M4pdhZPgReHb7VlRy5Dy4l/iC6SvcRlLWDB4Jm3zu9e0sG
zLKei4od5fJQbLP4nAiwFwO4jRPJ5qjHBC/wvbG+SD2gx6z+vd6f55lmwtG2jKxe38ew0Pc65tlFqp2D6w/bW0Wxlu3abOZLl4iU
1AcFc/sKWiZ6i2pE5YsaPqh0gtFrPzSe/zreZGN+iqhITNZ17yhJUbDTEjzaykG0qV0G6hq26AVyZFmLD0pjopkDXTGXhmNQFi7B
UC97NV9fMXODWs6KfMD1qXEzEGvZGyLi4KDwS0UzEotpurbd+TR0KfvVVlW2M44+7YVlN/tKdN3MuitZnb58n7LOjZ5xECQIO/6B
zV46kd+Zxw/k+wLb/qOhh/Ge5a8cQPmFAM4CcBGAfzgxVE6YuKmlhsd5qAl/UXTNwn+YG/kCVSf6KQ+D3PmimfLqV+LtF6oNCyMJ
7zZPXqQD8pcBuBfA7RtfJH8vIzQjLLOLX7MxTBcA7FO5rRY6ZU3gZif3l/jE+VxeQeyiMb1D4MqXMiXBBF8L3jvLIBGjmdjMW5J0
pT4MmeWA/LkATgBwLIDzAPwKwCUAzgSwlXARLdvXH9DU24s/mkUo1HuA9Q/AVBov00VliME5WVgBwqPQfWbc5qGbYU81A63Ec5+N
rpinApj0vCA8UXtVtVyfKiXjFj4BASA/CMD4mP/yEBtapCL/BOzP/SboQmXAlQyQngbA0QDGA3D4m2ptim1meDBV1MqIFuNgAvco
x9NPlZigOupYs/FqT81oS93wtzBYQUVD3nu72DprHmQVuXQBIs0Yf5DlUCOSaZhAxeNtIKqRWyyuwuEaD+8TK60bzTuYHCcju5eB
3MuhW+fGxCzLiFq/tdOuvMc6hGVyiVpS4mA/+oupk0ce0tRZVVwJmiWY5EDRJtsICpk+yjeCw71tqg3ej5rk6EQYB2ckHn4lcYTk
M22MoSfXfTyj1/GGpjZRxU8IxHbvQjk8GYq6nebY0T7Oe73l72ouPOICfFIHk9UipAlJsr1eEeO7gh1PI8kxRWF895N1W39vitIt
DE/GQWrleHeUN2tcP7K/wmSOOqkVy+ExUaSHXBI5hlZ+weuCt0UJss8uRLHCIlos/DgeabRPOI1Hc730Dem89mBUR1W1DMaJYB3i
sGakSGCF8HNolnG0pFdQKtynAD5vwPvDb7RG4WUuafgjorwf6TM30gLSUwM4zik7tyoUDu0U71fOarPLIgXWDwBTAriRk/rd8UkF
pIwTXRXN8KnU3w3ehygeU0vkHCs8snNRS3g8YLW4aIEufLw/L91bP+FVIdF/LT0RWuLRKj5+cmsxUemIVYvfRDW1R1a2gz07hwRQ
fjCADSFXSH/qzWomPCx2dfBXJyUA3P8VQHpCABMBmBzAt6sJhovMWlGpssK36p6/lB6duIlmuK4PyUhhpZc+WlQkzWOQ6PhYqlak
xswbNKmpXhrd6OolYwCOhmdb0uCPpnWeBb29N8+uGrixNrwk6PY1kEIPuTs5is3V2rpJwl0tV+o9WthUfUM9QTbIolAveaT1xc9F
aOI6IkfkkCT7l/fO5Gt07qtnx1Af+pTfuk+YVu2YjbAdvaaoDnyOpekolM05KsLOMc9BrV5ViNSMuwlccSqV/rajUDUvc2boYYAe
pzT3uIesKxKVKXsdEfdRz+xcxe9KdCQbJi33CF07cnkgPDyf9YypD1lVwdeCDShpXHhqv+BWHoLxu+ubedp2oCp0js7eI52F5meU
dHSMfAka+gxmqr6Wjmwfgo1XzyxVPinp6g5dPodFVfGfeJjHzJfai7adN/ipRtnKh0ecxayQ9vv9lKWhRKW6Se6O8UecJRlJyZ/v
cau2Eoh7GDkIGJubGUeFWURp+Fm2rRvXzSw2LkAfIll/Qsr8vr4chPIffcz0Xd/X4FPt4DfZFFYhaaJa9/v2UVsaG/9u4UUsX2XE
4rOGV25ZQZq+peFl99djVtVIumebgk0hzZqwSVJd8kvfsvp0lrJozQbiC0JOCruNwveMdApaEeBqSEYn3+NLu0fZC58iKR4ig43e
12s/6bH8/iDqo8jkHVS9pymc4HGQmPY3+3kN3WBYCu3+xGn9WsGy/XJ1nC8LpuaN7HuwGm3tmtz36xv6/tjCuAVuDtN3LwWMz0/q
Blyx+UPQtMM9XY3DUgZ70qlQTFo9MvHmNDbDLujllac/9aDFVZllnXZ81GQ/ywWNvY+QQaDv1/DJH/hYsksous+GQkKSuU/iwp2+
w9kOzamVXNQzvj2ipUqbWZ/n3y86KQiGFVgyrEH1Hl7XNspQMkmdRKZHnhlXLs0af2OJ7w0U5sQG0ZznXPLZMRlpbtMaJociWtYn
Svto1qS12eeFuOh1YD7onxdZQRw0d4g92e8zDYADxyiN1t5VPpFzsJAsu4sHiTEnOispg58eMt5BWN8bhza0HLHr3GXLuW+4Dfqo
DUeVydhFcElQF5gKIrNL+ATgHfGz4davITrX6DL9xdtEwE0/Sha2lqMm0+rssue1jCARkpjt2V6H72FU1415XpwiIwxKhPTHfoPC
K+Zr313p0kzckipDP5goW9kA8ZbTjWt0XE1O2byr2W0efUVIQZ4fEXtJau2Bz0JEXplDTn0WgA6CLd8/+VzecOa2reNG/wUWIRVy
eR82pEGTvOD2zKIV2SpIgg+tVxBlDMIjujzXVi2KuYoMqD8q8biiorx0qq/Z9oRpVijuoJClK/Nb1FAQLFA9pRRf/jvltpWj5yBX
JayWZbhSimXNxr2S3M3+sFWzWIhPyX+yLpjt1pCW0zJSI7haVuJMtnAilC4qs+79fYQvPx+1TNqJSfON3srvzxQQ6cuCW9DC5+IL
uwSVNwdjEJF3DCN7CehLi5dG8dLj/dF5qoWB3FZWb/vO2JjBeVRqtXbFlj8EJTPqb92/Io7UwtRzhHmHzyVReNAnSZAhwOqpUTq/
dF8u9zxpuHjT9zgU2aX2iqdtymw7TuKLusADVg2fyq4V8TyRoMWk/DLGxmaNYqt22PstjtxsWSrJjSlyjVLCx5k8zSGPj+HkHhCq
Z8iUW+T3xr/8KKUFzGd8NCZtonpw+1nGcOPvBB5Qzdv/7p+kxv//91fMHvEpC6OVoLEBL6Qrbk7gPxlVvlWm8hHavgR/xLaJN8QD
yM8L4Owmascd+D/x8/uW91No3xFgOrnnSQ4b+le8JpfAdbPmkFSvkAFqNLu+R2nMs4sTBkSegOzxZLRJrLfeO1W51QV0h43+fiiU
9bFP61yFCN4EKJrmr/8jgc1QSXu4SaPtqWL8d8qxeKcVmq1bLDj/Vd3/9n+Wrz+d9Ngt41KNzIy1qTWf1bvgW3c7HSGBtj5u0xNw
0TV3BqR/bWvZk3IYi80l3BKbdMhkKdEVabkXfhWTFoqf2tZ4qsjqHhxWpMChXlqXl54hU/SBHjA/vwpgBgDzkT6/G3zlDNN4w3GL
g9TwJbd7xPTIwQi0vqWc8tlzsPiIRWpzqLIIrE1fK+WMJutaa6bruYY9vkYwhnko24DktBl+e70eoqJacyigGK1NKlE//fN80OEB
OJ7b0N6Kyr79KxHt2TVlDWTXsEXjdd1tzLq2YE/KNT5ES82LvG2mBxRyDyg8Tix/YnNt6kR6qwSKLi0qq2U6NxAZpdPmZyMtb5UN
mwWzzTqQ6TnGmx++3Xpa/kYpbsU8ENrEj//8IDREeJ6LKzFr9hRefXqoAJNieRqn+ZRa/hHO//pnv6E1Vb1WgfbFxswHUNU9PCIM
9DeBNoBfLPWhhKYnQGXOf/y5Kj54gPlussHlgG1WCDL4SsImdcTS7WWi2WAQbj9vaMn/9DeFRAfTGabVTZFJcu+JxD/hIzg/iOHz
e06AIv7Yxbo2nz+cUhP4F/fekBH+t72trejxqbcXKgY7RRHqITQXdGy09By3/9s/82+8NpXXsv99ygfgLhazWhei66pcgPosAmBu
AIcD9r9fimy2ht1kQwZmz9V/IDcxX4rxSBB8OwXKPsbt/w2MrnmPz//xFdEFJDtT+JKrceZY4M5Y9DzhJCibEGcP6yRuXWsiqNPE
6QF8+J//OsJc2sNuwHkCFGDzx58lhI+31OHw7/ZN2+sSlTlehcm/4qwLiSY3rKSVT05NDEG/0rT7GpF4Zx4E8FeRAq4/EOB/CQZw
DyD9CX9IsT1TMKp06RvlXnTX5gqFA3Vj5iQoZ+xP+zShvwJID2FgntDxIEW1E9fKUnTCW/EA10MMSD8A8GeRAOyHAH8MAcBOjPff
/dNXAEwISC/+kk2UWsxA1f/6dXs/aWPxIYA/SLVvoy4Ztx6SPvzHnx2FD6daNv8dbYaJwzyUa7xGt7jGMSemVFyimSehxpspY5RD
BChfEcAKAKYC9BcQgB6KdIyFw4M1QfWCR1RNPsRf3uMD8uMBmBDQvmQPwyO2We6jUhJiZ14oWdtz1hyy/dt/pfpGQNIONgbyvfl3
/2Z1YKx33Eg/1KckTuA51lOnhKWWKWBlH5tleuI3IedYlytljSa8n6nRnOn0nGHyykbBtNpc9ZsU9Qip7XpjgwrehsbpT5Q9X9GB
R4U2Nj8IjgY7WGV3v9BjOvX1V3kpfWkm1iOy+c7KYA0vBmv6eJZbtBmTLG+SdkOjf808C7pLbWk2Mt+h96xSLQA+pcIy7le5Teuw
zNjeDUuuRgwOG736yAx4XluA+nAG4Bfm4m2cZJOgNIo/6xuzPbs1ion18bj1j7w/+sfB86qA8mS1TyAvFzKggQfrJCb094cGsS7m
DYGxaiXVAtzPJNLpIVYgWfr3yeh0f5eAkglCaZapyy+3r7miMiIKs1jzHGQWaG8me3uJwENdXYr1Bad19kdyLFlumcNi9eVsbGwU
tEKcXsxUvLNW6yTITEqU+mB2v+x5gjE5vUb9LPrY3374pOigmjAmoR2WtAJJyqO7s8oz2h6wdH9BozK/yrJZ2b0sZzdWTCoV588N
+uvPpY1cwQ/H9ReBJv/TC3l0n2T81oLjmbrv/u3Xl4cFzfuA5/EdwCcApt1/k2oKHgeFXMXVhwabn6pN7aHM5iy07U04fzzxvapE
jm61wBVRcEM/VuBTkuG3IMHejKiPuP3ZE3/9xT+1C7vD63H7YXb+7p+p5tsYHX7LDI99KWXidFY/9ij/OwuWKwUSE0VcrUKhcEoQ
XXDdcIYdXP3q1cNyLjMjB8D+6SmXYSWCOlnNChXiD7dtTG57pURUJgdPYzqdhNUW4yOrCZaPOl2KcevBrf+3fgxgctojTEgVTr8B
8ef9p8bDgf03zx29fV5DlN/BjRlcDGuS590n3M+uv9IsMpNeEIq7wUT6g6Yqk44THbtP0MEz538HAchvBPSng/kmfM8tNSulfnKe
FC5MBpt71ZCQoRE51tQHzxmcai5+/ld/acL5vOfWdi66gS5iITa4cTLL5+24idAmJOsCgpZ+HfwlWJ3sZk24HCRp4DXjbke1+x6x
W6rPiSLcl0lhJXfqoWEfoL8cBHA/gHsB/BrAHyYVn5fcrMPmP/oRUX5zdWIKYB/JysL+WN5CNpWdiZfIGteTDzXq9coQINr5rbJv
9DvefY9Lf/av9L5d1T8bIljRCSgWhleUzkpvbsd4nc7SIv2lEp7gu62q0TPc11KxjUPmOhmchKRpqowbkgRy8HxTTaKdsvXUP5L3
TaGxK4YIY5NPwn4s838QkwG01/apbsenTm/hhd3ikj0LXAZW8MkmMqIxjSIO8nsQ6Y70253O3h7nSqjCwZcrGF59cIP4Sl+k1wms
cZHarU7z6XpmPW9zObc5uDws9drm2W3vjnfWKjcdaTV9mLIaP3y/nVOKFbRG4tbfItz/932vD+xmsKHQHoUlVAl+KnhyKhLnv3Ag
ifs+R6T+HW8IODVM8SgnouO7USLvdPp0QYDr5QLwMuD5AvXUmxiW80SLRzVztHTTdndkyxp9Dm/dHsGNX6//1W/fAqRfB7BVVMkg
La0oKmdoiGzl2IBoG2BfA/BnAO8DeBfABzuWBy/eUmHTEmS4+fn64uMIPh8kFjGCo8hEdMmdys12AOk3ALwJ4D0AK0j35hNHXYem
/3jpyEaqizRw7dkxWUQgo/bCt1sN1bvQtRc6USu5avXT2yMbrqm5FG5qG2MKftAyibnz29L2vAfv99kf1QpqhtPSrUoRFLx+WVV0
SzadElK8duyFcMkPcZpbDS8NUtNseib1Np/SgSkGML61uqmxbhLroJo6QOj525D0Jzng/REAmB3AVwA8Dugvvvw8nCMwf4DM4pdP
QzzbWxolDNF9P/KPXs1W1cak+L/q3zVAedkGLsdpXeOgVsyf8RfpNb1rC/XvHUyRUSr2I4bGTAQ0gPTe998UqDEFa2YYxQaSHWuz
cwLsNW/cLXQbWNTrl8Fhb+9I4S/RfXfcgcaAA9y+3rX1u0mRR+dHIND4VS1Etwfy8B4GO1c5+IJaqB0VCu9RZRuWeKJfpCi2Kz0D
afO8LyM598R99uHA6WEvs0aXtD/3+5s3tAM93sfP1QXA/JkeiS5mE4z5gxy+1n05xAZa+8oy/BrslCB0OBf9l74gDdrMsTrZUi3Q
7Qb917Cr3EVzY3rqt0Wh8VoShzD/Y+xJotAH0/Fn6l0G36Zf5ba8FEENPo/qC4MGL1g7u8N+OxAAxn9EACYHMAmASQFMBhxPAhgP
wPgA/uhd/bFBkQ0e05lkBfv1vnoF8P09BupD9muTWLsOg6OMVsXlY+NkAzTap5xu31EvJPQc+Z4i2sZqM7S90NOtGWj68Khfuwpl
DogXGM18E8et24ouJjLN0mGdG86vkdINWyNXjQt7N/qAhyCxw27u1t5PZWQbUw2hsJqJpaALaeGaorNmHekLwgLVLhbfj0YjPfHj
oGhO3PxEdMIyCX9B9mHSJCK9aNrh1fbpzuPHLFIcs9/RyZVXO4WC2mQDmz0Ov5IHosuJF7dPVUPB/DGZj+2oNRDVeJDtbq8vzufE
m467kReIrgg3ZHFOJX1RNuXFtb4pbIykikXUUyxP20wG29eUWFghjWTpW6dmpTxA/AEI0H6uA1gQwEIAZgLwCGC8zwqwhwDmQ6EA
7gfkHwTwAIAZAeVfAzA9gN/qcrL9MGWlDR/6o5+lKMQM9PdUiGbwyoyDGh1wdo3ZuewK8bh/MwMgPRuA2QHMAWA6AEt8P8v593yI
EzgfOcSf+LcdgHjV0+qh//7hKiC/xRzL5JLVD82uJxy6XKmPD6Sdd/cvvqTj9DOLzXpl8qK0m7Mohz9vQfMc9h950gdryAwxR3qE
4Nb7v/4Z3w282xdkuUOxPgaq/VO+NZmcg6o8ivxfTAbo7yZsfs4oGrDQNtjg5kNiXc8lFF4cCvlMqiesKbeC3Wl7LIRrWOeERaAR
45Sid6pGjQIb8+sCG4mQqR9Mvk0FS8lS7+w9EtgkhdXHu39PEbE2ZgHcT+m0rRxc/h99KkqAnQLA3wDtf/9DH4vxv/SJPmH3x5x+
TYGCC/6ndzt+Ue5B2yGE07+l+qt/u/yZpaOyEHdeiZwWBK8HD28Y8D01w87JjUD+me/56v/kphCcABX/8ZdQchLqVTCtZZPTwMsL
7Mscr3xgtD7bc0vBWkFbnfQUlUOIHMkB10sGrI88M94kuPpeKfb3fn3ITjyluv6J15wzYfpJx0mBLv2wf2egAyniC7C/uXVjIegG
Lh6I8H/xUmljAH4LYHxWJZpUX2dwq3uKvh+//XOvc2N5SgwxOFY84lyDmQOeTZFyr/Qmrj04/m0PAzWJIRz1bBoFFlS6EC1/+6rn
Q79Obz6HVTRx8sBiVVkKTm2ZEXX7mNLrJqNNj6xrbFKvykaTD6HC8dS3awm4z33UPj9zqVhDFiYqlmRXHVANA9p3X+4dfYmHk6DG
PJxeiKvn6XxlmpaCLo5z/vI9Knknkcg8aCC9iN33qzJfZ4DxmeFOI0HHY6C4iv+dTzNB+KJ9y1RyCtR4469/Nlv/fQkjYhyUePF3
fHIEqC94wgL3/v1+/QDvN6yd8bSV1R2WC2ddurKVIFlhTCNvynoI8TF54D0dN31df8bDPkkFBc+Z9HKdEgy5urMzpWehRa1aQ2JS
6fFLr/CC0PHoVPgSUSfGq3SV8PvkRE8WR3ofP9rXG5/50TSM+ke8s5aysJl6w6sPg3rXehc7YqNJcoVoYHEYRG7sHTjn6fkKSFfM
Vj2y7sVkfL7jIRuRXfqiCRc0xuGX8Mi9jYQfeAklAcp68IRWOsi56HBhGKC/JWg/Tz/YY8G1p78cCbA/RKzjl/P+094iAPZbgOct
D+CtqKchhxEIWCTBaCt7x3jqUyJGidi0GEy8l8sTp7IurNXM6pAdE0qzC2xD9m3m8dunFKD2TT0kuGQgFt+w9ntBGMbpzZc+EVhI
vn31gs/NvA/3E8865T2QhWN+Gj/FzLKyvJ67psUygVPfL9SSDr21yovhmNP1PYZVCBq2BeNJuewS9Tj/ziRRb1Z6+VuIkt/OHxgf
dau9sHThH72tnpKyIv/Qf77PYQ+DVNtGcPX9T/uYm3koAOjvSAHclhJbuv1WTK1zhzn/yPn285iCJ69v4+IJO7/g6ivRGz3nzb3F
ZBtrTCe/QqN0RSfdmGztoM8ubnx6/68+qTERibN6rS0yi++aisFzwRKjzpgYEa1zcPtbPNyciw+NxwDwL+xoj/+ywPm3/vgvriBl
u22zDrm0xkClOMe5Db7Q7b3nH2W/SMciqlZENgTQytLFysTHBv4Z0Ljktn6hNK/gglVKi+iyEtWgkSUlV4N0/ReHJuxqoXyw5g8e
7p71Zs2T1ouzl0FS0CCrtM6l3CmNG4D75Wa+U0JHCtN81ec9HeFkr/z8i1JRTdgBLBI6ddFlyzax2UK5leSB619xB0CekJIa/AK0
L3+hGWNUwhQo6Y/euEfF/tPKz0krj9nQMZQDSOrSEMGMoyXs8AIGnkpbh1WybKDFo/pv/isApgPqqQHYzPa/36cJSawBs/cEqCbh
f/FtXXi6NXwM+BOgLipcfWj+NIUC1GcYgEkA5cs8/m/5APzfeRb/iYcDJGAOzNYf4r2Jqve7PccjfQvLDxwPRLoHklhPgJr/6KG9
J96mBZT3GqC/tH+npbAmH6cP/cf/aR28zUuj9v2S4R896quDZjwHaH5068N0LklzgS03n/C6Po4CSETlO0puBiLDfIW41hnlf+LN
o1UgTiAfXH32+OsvA3AugPNuLx89tpz9gUniP17ekXU1zdU9IqsCUyJDjq+9pbqGYBBsxx3homMF7RRQ8d2IIu6NvBFHeot3DZWf
2IHNOCl7lcs9rPbv/yedeyP8rlYMnk8S+5tl8lFt1ZXw80+K75AdsiwPPRRXrCUA57mpAJ5fj6r2U1mXMZCPzJ/xEtlZGGy0PijD
ChaHL25BaxRcuQqonzUAPdhtgL2bYX/O/V/6jaKhA/klilOgzG+49DXmFm/MHBkN29jAAewd8mej37LF0HN74+gUSCfflo6wwfl8
i/yjoMMnm5rBj44TtjawGFZ7O0F6x3vQRIukpq+zGjo/Af93DuAewPveBNgJAXpdXwD2iKPDeFZcPHDeH71kj7LJIcpNb7VenN79
rb9695xrapwlh//sX/CpytlI0vxnv0CjWo/kErmSesPVxVOpvaeMT6K2haYRHODWUnOWJxnlVp8B/+cQZu1FP4Crj+n/p6cOeUIZ
2o/jtL8sY0pxoLhYBCn1uoHpR1enR4CGkLwtOP/yzF//8vWnflCmjV1I+72cVfM+z1/T1Vkvs2JJoGXi6UxmkpTxT4tUGgM57OE5
GUiGV2eB4a71BvzNu03IaJI6d18a5LhHeE/7tdYbMJ/XYQZ9lAjFznjd38uiSM2GflVfL5bRljO7QpC4PAs8TuY6Nd2eROAu4Por
61fhfTW453Pj7/PBM84Owdv/Z78EavWlpPgBzn+7/td/ewrIL/eMY1d+BTe+9vi7vpWDl6cRmY473477Lw9PO33ulFtV9zOZ4Xqm
Ikn6FZB/uWP9whrtg47KcOGXNHQOWfYcefLv/uBkNcup+DpOPzPwr37mvN2vIilmX0izb3Ada3i/6BqgPJ9XayHuuPFcpc3f9xty
prBdddIPDuCS75yKRuAOoB0JTPzX+8anFnH5cpWVNhbzd3zZE2lUszI4AQry+eN/HXEMB3xfzRA735Q9PZC5X2SNv1z5PnHTxNae
754Ptkk/UE1e6vfgfNqkRgGflHpdk4znrtGaLROgP6MAMCWAH1pR/Hqz3ILKcRcxro+MK5i/tA77yMGpEbEFtoI2FPLx4wHXs/7L
qMZG5vc/n6p3jNDF3enUDzNTpvgU/a/1HG5A+nfA+RvALg1gKQBLAtezAQw263WZdJgENRn+Wa+1/EXMsiA0RnCskQ7RNcGWce4W
Yp1bONzcNTNi+BhT41GjiVeCMuqSyVENwoERvcIHVryA8wRiz1m+Cb4KQsd8fZUVZrpXJQCwiwAYAtAbTUSJmd2qSYcU2jHfXMdC
GYHlpQwqv55M/IaOkWhLXU25xdKyKqYRPRSCzQEdTMs2TZbUE8l+I7pFrdpwiomtpzF/JjocevP7g0fQ1LaKwrtNLw53vvRTXVM5
QEenlXgEh/ckelao3b3Xd4Ko+hkTI61/44Hoens6FzMTNvTNQk4s+ZWgtegQwezeW8i8bxE1Y9q/lRM03nEz50PguU6V/GQqY+NW
cXkYkFOWaiP3kXLHtX5p0sHMpGfGuP0ZQX/0sKv1xNFGa/N4Pegsevl20M93jJVHFO3u/5rvTlBM6P54rQQtlmW5U/CSNG5uImGm
KNITXlc/ZtJaThEitViBLFDiBZetNRTxSdaSzCQeutmLMWOaK6VuqDixNFyprsD72jEAjxKayIq/u0L6elHIOhZ7hm2271ARCh7R
uOGir9b7nBLRjiS7IJMIi0dsPnqaYdSsmdG+uHIDonNAC1hvvAJgcUB9wQfY6QBMAGAQgMUA5Xl9HpGY+CAML6N/3l+O5Nv9fctJ
JpNyApWS9LxB7GQ0bN76vbN2eig63q6XTIjMeUO4OxR0QsQMjeLaZFxbEDQbwjvmuzanp1ryUalj121Vd95puXRNSBkcXMQs1uW7
Q1st7XFaGZkEC002ymb4ReUnWzVRRNfyC55yj4z9I6P6NpcRY9or6RpwVLjFbVtr2hRxDgzrliuFZugdQ5uUKB6ShjjhOr52d9UM
0ve7ia+jrtx7s6OvIuqDqmnR7fEWyM0uPr9x05nsBbSQ40ijao799DnXN3wrxh21wrflP+IC0RzJe58vLa8eIWO6oBMJUUHbDg2D
7DocFej2+enHTjeaOo4Ts23Wd6mh+bbnzjWVCgWlpFxT/WEFKH9Puba69wbX/QdQj6iOg2GFKfc9Zu7EzMp8cgxYrsRXL1ryaqmi
601S4rFTPL/zQDV/2K3btTfblp3tago1lSu4bdX2N1wfUqT1zkftTbgbqqogv4Dx5701p0AMZ984SKN6yKsIQqLV5MVlFgHSWdJo
72bbyeXxpyy/L6WQeYUalpdn2sxivN2XCJe82l5/TzXxUP9wXTTlHqPSk6viB9yYCIGThJamDJtDut1hxR5SWOqLB6lX5bwxQcvp
5hiOdUzrGRe+oHOwRMORQ6+NcQwkGf7cO/lagrXe3ol7nxUZpuPFRjonYajmRyUNsG2gETZQXlJyQIJPq9Nb7rwwagaR4WyZaikm
YVB7GTNQLKAE8RWDJDsPk2Iq7vn4Gd28CQuaUdTuUU9njVXii+xnb0DXRFes2Ocnbuo1Cv70DIhAhSTNiOjqkOTI8Y8M9n6h1Axc
QiG7uVwH6wJ6HTV7rmqmXGd2ZaVyfSq1fze4RrlBLefCTibXapDuO7fDB7USU0S4cDmU4Uxnc937VrdkQpZq51zlC+7U9sh3cqOq
uoOU6Aj7jk+4tWitkcOtVPd7jyBp76pmv7l9RY9iWgIzAxohLZqzCzyXP/PF1ahn0I2UqPacaeKk08NQputrZGLBzsj4yes613uk
L7G3uQwQzp9RNZw+9wyCc5Dbr8mCWNRDNPP0DK2WzVbGaSRC6hkmmLEZQm0GprLwPeF3P0J8NzPhRS+c29peEnx8XLhXPE/DAolN
kCfguOn+TZxzxrS8tlCtUR5NcaD6PupJM9ZLJnJFNcrfoucO4drNoSJG18qzr5pZpEIt1wMTezCs7Jv9oBNIss7GlSce+zq5+w2B
Hh3qyAoR+YgU+Zlzik5p7qaqcFjWvKJcWMG3lTpMEoX4niUsw8N8llEu9yWbDbVF0jdatWItVzTvGC+jfPWdh0SVQ6pll6WkN4XL
gp4xrDI+SXXA+du6vvPIUxL7FJ7FEW7oguNZ1sSM6qJvh+ZuSfnfHIZkGCg+Tbue/pgl7rHW8EWWaq2i3JYLrbXT47fQgsofaJSf
wtBVJCi4eFk1vY3QtAMX34c2Y007e/d4Q32McSNFw/ebmhw7QVSjvs94QmR6i3r4pcZEnlKEA0y/ocSkYB8T91Q349rv0DbGCZen
I3a+0LpwJcb86INe3gGIaob8hXqhROaJTgH4omZOowRGOquRKWZJJFem8LXwfZ7tOCEIGxxfPDn6NSnr7o9KGtK4PWhbrSJS2y0I
m31kVv6B5p/zcPI1102lnq4hgtpJdKh2JpZ9AOcnZFO1vdGbHweluvw9rwIP0B9ONYY+jLz/Ct20zDP6wdErArnxKk/gMSOy8JA+
Fr2nH7NSywW5F9qN6DBaSknWNdlAjvl9TaKghLXLUQalC+S+kijUz7HfOYe3BB8FPfvpdqenU7U9/vX/zm/qxs5UyoMB8Smgj9lV
9H04O8tfO3D8Yjy/Q5SXwqgWttC/MZ96vSbti3lBcz09OLbAcqD9jYxEKyi5NV4/WK1oBSzgqH2P4i29AdeWXhm2zPDzmec34ScJ
frTMYMLf6j70Z+TOFBTffLTjB+vs8SE1Ll7HtxaO1KkA4xsBAMcB9qMiwPyZ2JJEcFaWYo3o8vC933GjBZ1CGvBIwjlBj/PbrA8b
U0ZuipVjK25+H6CipAi3Ho//8ugDHTj4QSqj8K6poQjg/oDzGfNrlNNVoxOgMJU/+t+rdsD90Va3baknU7qRudznSy6r5/0Gfe1M
MahzdIu2kr+DyOfTur7ri7H+C9iSLzIvlEqLFssr9dw5prtw5wssIj7JupM3vZY5OKlxxTQHubSQQTtH5gDr7bpnQYeXPQ6QqEd1
Wx7kvpuzAPsMgD2PvVKIF9w0o8OCSvraYlqSCsW73wZdR6XzuCioE8KKjWiSQm5APDE+9M7gu759fYFqQ3f5Avo1k1k/R2YwnzZe
ZL9756yI0+uv/zPf5UsKBJxnEwbgAACHANgXwPQA/eVwgD0IwJEAjgJwNID9AewDYD8ARwCYH3B9oQB7MIAtzsglXf+lF28uIv4z
h2kSVEOE82+gYm1/rUaKiEXinufFn/kVQ0m5pPft+ys4/SO+v3ryvwF2n3tOD03SJ0Dpv/7aDVcOPiy8xaWn/MvThhEJkbj5agbF
X44E6NEHHsBHuVhXkUme395Di2MxWr6NYI0YRkx2a748k/jNzLNk/ph1HzO4j3DObe5CNbL0Oyk5NM6hqo2IHD69n1am67JyYtds
9TRKLE6lzIruQB/1yXozeb4AJ69l6i8Ow8rC2Dl3nmBMwcUuvGbDjbbFaTo78SiifdXOBcF1rNdq3n7q7CeG4UVUPffiRmDfFPqi
99mHb1Z26rXRvRquiAo5eSkjCuOnjeD216Y+3g+1XxdbzqPnflIgfe/tiYdWNDoFan1PfFt2qV7wY6H+CQ/NwjufqGhtnmVksLpO
qTN9SFrAgCHsou+DZvlJgKFeXFJr+jlVpmwAPryt7bNM/rni7df5ePwnN5I0KiWjvzDnKD1pKkr+qsBepNFJI+A9rkv0VrwxiJg5
qko9WFke+1QxrtMbQsZlNr+D7WLlR3/8snWLWD4zLvgOn1rpNW7hiwczibyfoYa5p3TogKH6MJVfizJPerl19/YVsckjjhqk1vrh
8npOGEt/D0Tpk+8/mCWPtYqM0Raqv/RQ2cycr8dBcTTC95qPDUjl0C0j2huccYdZgxNbc2lxG5jIW9MfYPQEnluS5L/5ojIRkXYb
jrkvWGPS57hswYI3wFGHDG8SeZhazSb7rngsLEBy99h4ru98JqkRR26+sPZEdbZf6by7fVXnmZ/r/MzLd6go6+3h3Gm8RXXe/EvN
rd/Qhood2WnnbY1x6H3sucESOtfBTNwUBP5KxFLBJkD2DJ28QjNaS9YSpu7ZphLmp4fO5L7x7ZrUDpXY7HZ4HwUZuHM16hGDELX1
OTEpKtROTd2fecrqMwh3tE15yE+bQXlkmhl/0EdQyGvh9I2shBuX0FRbnVeS9uqjUnI/7OvX78GT27cX2jWZQqbvfhfIgBug82O0
zNnLqxr6M2Zdu6agqGC7eiOLwrdWVPWyW/lR6chs+i9UBtq/ZO7r+Y/0wpGqGc8YkhlyFD59evjq3m+JBmjDjpGgos/gV2MI1F0q
XAOZ1rDGSeT4e549bhx8sMaNzvBd6duRZuPOnF09P6qCq/utXsQV3zBgvPvU2n3iwh+d7q4vNfagzQhNkcJH2EmrVqZ+mcfeIZhI
GHJcFD7rplow8Nw0p1yyv4hTi4KZS1GtU854K6XtnFu7RlRiSHgWnuw5VVdQcJuzxrNgI0T/HjjlYz33pd5hO808vXJaeKp64Fn/
cGHW9Xdw466yt8ZNam2Y4JHgtkmL+bvZcTZCXKpdAtoaF+LqNlxXlrSdFTagofQUpJv0fd6a0PlRbgtFcGGYlMnkOxqF/YX864r/
0ovAX4DPcH9+oF7lP7d4qoOHTfnUmTV3pIipDzmzWvj59fsqpcpsbjauPyD42x8kSM2LYp9wqtaYC/RLDHEUdgO+Z9Vfi7T2/jW/
rwHwWCpB/MPUbc3qHwVI5LvGR/7LmgnN0ePw9qbXbuW1J8nouObPYRc31X0kx93LoZ9ND+GqcHP7Y1T+ScP+uN//0953QDWxRe1O
SOiioKKICoggAhYEu6iBECB0aYqNEgJEQxJCkKbSFRTpAiICAtJUBEVABEXE3lCxexUb9oIF1Iv49iTjFQfvm/ev9f61/mLWOuvb
e39zztmzT5nJnCm31cxY6143lWylb6+cPzGDc0p5xehROe/zNloUu929F7+i/ZnuSKN5e19I0Ovd0zxdNVONVWLNzPnryu126NQ9
Dbqkd8NxPDVjzIhg6/ItZYLzRhlhe2TZyfWIm2nxmEwvn/a5m+ZLvTxbSWVbViwdnbTCx3dOvtx5561G+ywbtgR+dk350JH/xNVv
37lpdunPGo/y1jPGdFSXbUqVOU/dLJVyo32E1yjnJdn3ozSptN25JwdPWkLurq06cXBkdLBV1q5RcnGvSa66J/S0Zl4YQq24FbLm
7dxunfcjZ4VfNltilV3Wpbc9OeThg7zh28+u7bXJ6Tp7qukvg2kpKycrlnfWmlSfKK9O27FVMemC/rEkPQfGpqcztZXGLnlpT2Vu
bNqpR09oXUi6GjNbKnLU6bC/X+y3h/ftxh359OyBg+ns8+GDn1ltrSxInjDa8Q13QpdxtLIJdc+N+KKlmY5ZV7UdPxa03WRkT89B
FPRe3823uZD3V2S9RbTv0ldShyd9n3byhsqqEWesKue9tXbW6IyiP3/48qzPZbv8z3o37suNlqEO3z6lbPA3kwPCYy94DsaXw0qi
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
wy/0Rbe8LejwGGyeLnwRv8i4NzLLiNNzYN8N+q78pYznkrT1Fd7uhynvDtol2U4IGuUz3eZdzznKy2UPbBtTUmLorZHdjz6cfG0S
K2uy9wNnTEHdPYuZ1h9usxzMGfunprm5NwepSral0slly21rrm2ZiHyRKh1sfOzUuJffLfa0HiyaMWRRavuTFn5V7zCL8op9ad9D
H1+wWJS2+cLESkYT86OJypWno2qK3RN2BDnYJCmTzaUEiPE2/hZO2X5LxtEe4y+Sm/v+1pyy6t6pmyeoMQ1PuqOuTZPJthiR4Ico
0+pz1Nb+3Ti/98qIR8mOg+XMc9Us3we284smrNWefjCmxCQ9tzJ2zDCvmb4vtM7nznSxy++ZfZvtPEg3/yXjsD88j30wNVdjQr35
zJTb4ZdiJn9mbBiU+yjjUkLN5cnRxtKtDbapf4W2V7ZVniwvi5AN5e8z2ZwrO/2mwcrlf985deiInSG94iOS2G0x3tg9RrPL/cJ9
Wt0O69i8PA+Nl3Ynt5/aONE647BtfvGs2rfcZTOL1XKZ1pudWkzHXn729675NxgxpxF6/PzkS1v2cY5QGMfO1oxwsk6ysKm+PyG8
TtOssrqP+dRs167S2ad1q3Oe1T3yGXdT23ajJ23FpM3aCwtb/Cv0B8+2zbw2/TG/XsWJZnXVXU3qtOnBhB3ne6xb5xa99N3I1Kuy
2rOlwuHh/OchxleREfnz2LSMaRW6C6fbdI1d464f95lilrVw+9jsR/7J1i1GVTPmvbCplV0zM/qrj/xs6/Me1caeJjWmJ+smHAvR
Vn+nxL9oRWLUeKbJ8caUOMy2GVXUeIZinp5ZuTCfHhHetmjQKYnrdOt9jTUB+pk39Nc9lui0GP3CeuOlefLyy5Vrv8dcMizrSrTa
sKQ9vNROo+GM1rJVajvirPPM4IMY7Gr50etWtgcucbfYWkwxetBVJecZmuX21wIl6+p5vqv19DjlBRcWfZRriDKvqlJoOrhgyYew
L2+ZJ3aOtY59Wcd6//q6YZ9bTnpTcpBdYcAe+tZRi5jqrEtR+paLzIrkHjivdLGvd5nQqSq47WG70+lJBTv+0dHP41VPJQYrUGOX
zHNe4MiOnRoXfXvkbCPT6H0SOnmC88EzqoaOuSzpYp+XNDzhw3cXhZL4Fsnw1s2WtU5GWWEuozevcA64Mjes1CJWGHUlR2vRGXvm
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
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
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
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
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
"""


ICONS_JAVA = r"""package com.winlator.cmod;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import com.winlator.cmod.container.Container;
import com.winlator.cmod.container.Shortcut;
import com.winlator.cmod.core.ExeIconExtractor;

import java.io.File;
import java.io.FileOutputStream;

// Windroid X - game icons: the game's own icon from its .exe when there is none (Saladin),
// and small old icons (32 px) made big and smooth with Scale2x (pixel art without blur, without blocks)
public final class WindroidIcons {
    private WindroidIcons() {}

    // an icon that is all one colour (black square) or nearly all transparent = no icon
    public static boolean looksEmpty(Bitmap icon) {
        if (icon == null || icon.getWidth() <= 0) return true;
        try {
            int w = icon.getWidth(), h = icon.getHeight(), step = Math.max(1, Math.min(w, h) / 32);
            java.util.Set<Integer> colours = new java.util.HashSet<>();
            int opaque = 0, total = 0;
            for (int y = 0; y < h; y += step) {
                for (int x = 0; x < w; x += step) {
                    int c = icon.getPixel(x, y);
                    total++;
                    if ((c >>> 24) > 40) { opaque++; if (colours.size() < 8) colours.add(c & 0xF0F0F0); }
                }
            }
            return opaque < total / 20 || colours.size() <= 2;
        }
        catch (Throwable e) { return false; }
    }

    public static Bitmap improve(Shortcut shortcut, Bitmap icon) {
        try {
            if (looksEmpty(icon)) icon = null;
            if (icon == null || icon.getWidth() < 64) {
                Bitmap fromExe = fromExe(shortcut);
                if (fromExe != null && !looksEmpty(fromExe) && (icon == null || fromExe.getWidth() > icon.getWidth())) icon = fromExe;
            }
            if (icon == null) return null;
            return icon.getWidth() <= 48 ? framed(icon, 128, 92) : smooth(icon, 128);   // old small icons: not blown up
        }
        catch (Throwable e) {
            return icon;
        }
    }

    // the best icon inside the game's .exe, kept next to the computer (found once)
    private static Bitmap fromExe(Shortcut shortcut) {
        if (shortcut.container == null || shortcut.file == null) return null;
        File dir = new File(shortcut.container.getRootDir(), ".windroid_icons4");
        String base = shortcut.file.getName().replaceAll("\\.desktop$", "");
        File png = new File(dir, base + ".png"), none = new File(dir, base + ".none");
        if (png.isFile()) return BitmapFactory.decodeFile(png.getPath());
        if (none.isFile()) return null;
        dir.mkdirs();
        File exe = exeFile(shortcut);
        Bitmap bitmap = null;
        if (exe != null) {
            try { bitmap = ExeIconExtractor.extractBitmap(exe); } catch (Throwable ignored) {}
            if (bitmap == null || looksEmpty(bitmap)) bitmap = peIcon(exe);          // Windows' own way (Saladin)
            if (bitmap == null || looksEmpty(bitmap)) bitmap = fromFolder(exe);      // an icon next to the game
        }
        try {
            if (bitmap != null) {
                try (FileOutputStream out = new FileOutputStream(png)) { bitmap.compress(Bitmap.CompressFormat.PNG, 100, out); }
            }
            else none.createNewFile();
        }
        catch (Exception e) {}
        return bitmap;
    }

    // Windows' own way: the icon group inside the .exe/.dll rebuilt as a .ico file, decoded by Android
    // (all old formats: 1/4/8/24/32-bit and PNG icons). Saladin's icon came out empty the other way.
    public static Bitmap peIcon(File file) {
        if (file == null || !file.isFile() || file.length() < 64 || file.length() > 400L * 1024 * 1024) return null;
        try (java.io.RandomAccessFile f = new java.io.RandomAccessFile(file, "r")) {
            if (u16(f, 0) != 0x5A4D) return null;
            long pe = u32(f, 0x3C);
            if (pe <= 0 || pe > f.length() - 256 || u32(f, pe) != 0x4550) return null;
            int sections = u16(f, pe + 6), optSize = u16(f, pe + 20);
            long opt = pe + 24;
            long resRva = u32(f, opt + (u16(f, opt) == 0x20B ? 112 + 16 : 96 + 16));
            if (resRva == 0) return null;
            long[][] secs = new long[Math.min(sections, 96)][3];
            for (int i = 0; i < secs.length; i++) {
                long s = opt + optSize + i * 40L;
                secs[i][0] = u32(f, s + 12);
                secs[i][1] = Math.max(u32(f, s + 8), u32(f, s + 16));
                secs[i][2] = u32(f, s + 20);
            }
            long root = rva(secs, resRva);
            if (root < 0) return null;
            java.util.Map<Integer, long[]> icons = new java.util.HashMap<>();   // id -> {offset, size}
            java.util.List<long[]> groups = new java.util.ArrayList<>();
            for (long[] e : entries(f, root)) {
                if (e[0] != 3 && e[0] != 14) continue;
                for (long[] name : entries(f, root + (e[1] & 0x7FFFFFFFL))) {
                    if ((name[1] & 0x80000000L) == 0) continue;
                    for (long[] lang : entries(f, root + (name[1] & 0x7FFFFFFFL))) {
                        if ((lang[1] & 0x80000000L) != 0) continue;
                        long data = root + lang[1];
                        long off = rva(secs, u32(f, data)), size = u32(f, data + 4);
                        if (off < 0 || size <= 0 || off + size > f.length()) continue;
                        if (e[0] == 3) icons.put((int)name[0], new long[]{off, size});
                        else groups.add(new long[]{off, size});
                        break;
                    }
                }
            }
            Bitmap best = null;
            for (long[] g : groups) {
                byte[] grp = new byte[(int)Math.min(g[1], 65536)];
                f.seek(g[0]); f.readFully(grp);
                java.nio.ByteBuffer gb = java.nio.ByteBuffer.wrap(grp).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                int count = gb.getShort(4) & 0xFFFF;
                java.io.ByteArrayOutputStream body = new java.io.ByteArrayOutputStream();
                java.nio.ByteBuffer head = java.nio.ByteBuffer.allocate(6 + 16 * count).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                head.position(6);
                int used = 0;
                for (int i = 0; i < count && 6 + i * 14 + 14 <= grp.length; i++) {
                    int p = 6 + i * 14;
                    long[] ic = icons.get(gb.getShort(p + 12) & 0xFFFF);
                    if (ic == null || ic[1] > 4 * 1024 * 1024) continue;
                    byte[] img = new byte[(int)ic[1]];
                    f.seek(ic[0]); f.readFully(img);
                    head.put(grp, p, 8).putInt(img.length).putInt(0);   // offset fixed below
                    body.write(img);
                    used++;
                }
                if (used == 0) continue;
                byte[] h = head.array();
                java.nio.ByteBuffer hb = java.nio.ByteBuffer.wrap(h).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                hb.putShort(0, (short)0).putShort(2, (short)1).putShort(4, (short)used);
                int offset = 6 + 16 * used;
                for (int i = 0; i < used; i++) {
                    hb.putInt(6 + i * 16 + 12, offset);
                    offset += hb.getInt(6 + i * 16 + 8);
                }
                java.io.ByteArrayOutputStream ico = new java.io.ByteArrayOutputStream();
                ico.write(h, 0, 6 + 16 * used);
                ico.write(body.toByteArray());
                byte[] bytes = ico.toByteArray();
                Bitmap b = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                if (b != null && !looksEmpty(b) && (best == null || b.getWidth() > best.getWidth())) best = b;
                if (best != null && best.getWidth() >= 48) break;   // the first (main) icon of the game
            }
            return best;
        }
        catch (Throwable e) {
            return null;
        }
    }

    // no icon in the .exe: an .ico in the game's folder, autorun.inf, or another .exe / .dll there
    private static Bitmap fromFolder(File exe) {
        File dir = exe.getParentFile();
        if (dir == null) return null;
        try {
            File inf = new File(dir, "autorun.inf");
            if (inf.isFile() && inf.length() < 65536) {
                for (String line : new String(java.nio.file.Files.readAllBytes(inf.toPath()), "ISO-8859-1").split("\r?\n")) {
                    String l = line.trim();
                    if (!l.toLowerCase(java.util.Locale.ENGLISH).startsWith("icon=")) continue;
                    String name = l.substring(5).trim().replace('\\', '/');
                    if (name.contains(",")) name = name.substring(0, name.indexOf(','));
                    File icon = new File(dir, name);
                    Bitmap b = icon.getName().toLowerCase(java.util.Locale.ENGLISH).endsWith(".ico") ? BitmapFactory.decodeFile(icon.getPath()) : peIcon(icon);
                    if (b != null && !looksEmpty(b)) return b;
                }
            }
        }
        catch (Throwable ignored) {}
        File[] files = dir.listFiles();
        if (files == null) return null;
        java.util.Arrays.sort(files, (a, b) -> Long.compare(b.length(), a.length()));
        for (File ico : files) {
            if (!ico.getName().toLowerCase(java.util.Locale.ENGLISH).endsWith(".ico")) continue;
            Bitmap b = BitmapFactory.decodeFile(ico.getPath());
            if (b != null && !looksEmpty(b)) return b;
        }
        int tried = 0;
        for (File other : files) {
            String n = other.getName().toLowerCase(java.util.Locale.ENGLISH);
            if (other.equals(exe) || !(n.endsWith(".exe") || n.endsWith(".dll")) || n.startsWith("unins") || n.startsWith("setup")) continue;
            if (++tried > 12) break;
            Bitmap b = peIcon(other);
            if (b != null && b.getWidth() >= 32) return b;
        }
        return null;
    }

    private static java.util.List<long[]> entries(java.io.RandomAccessFile f, long dir) throws java.io.IOException {
        java.util.List<long[]> list = new java.util.ArrayList<>();
        int n = u16(f, dir + 12) + u16(f, dir + 14);
        for (int i = 0; i < Math.min(n, 4096); i++) {
            long e = dir + 16 + i * 8L;
            list.add(new long[]{u32(f, e), u32(f, e + 4)});
        }
        return list;
    }

    private static long rva(long[][] secs, long rva) {
        for (long[] s : secs) if (rva >= s[0] && rva < s[0] + s[1]) return rva - s[0] + s[2];
        return -1;
    }

    private static int u16(java.io.RandomAccessFile f, long pos) throws java.io.IOException {
        f.seek(pos); return f.readUnsignedByte() | (f.readUnsignedByte() << 8);
    }

    private static long u32(java.io.RandomAccessFile f, long pos) throws java.io.IOException {
        f.seek(pos);
        long a = f.readUnsignedByte(), b = f.readUnsignedByte(), c = f.readUnsignedByte(), d = f.readUnsignedByte();
        return a | (b << 8) | (c << 16) | (d << 24);
    }

    // an old small icon (32 px) is drawn smaller in the middle, so it doesn't look blown up in "Games"
    private static Bitmap framed(Bitmap icon, int size, int inner) {
        Bitmap big = smooth(icon, inner);
        if (big.getWidth() != inner) big = Bitmap.createScaledBitmap(big, inner, inner, true);
        Bitmap out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        new android.graphics.Canvas(out).drawBitmap(big, (size - inner) / 2f, (size - inner) / 2f, null);
        return out;
    }

    // the .exe on the phone (D:\Games\x.exe -> the Download folder ...)
    public static File exeFile(Shortcut shortcut) {
        if (shortcut.path == null) return null;
        String path = shortcut.path.trim();
        if (path.startsWith("\"") && path.endsWith("\"") && path.length() > 1) path = path.substring(1, path.length() - 1);
        path = path.replace('\\', '/');
        if (path.startsWith("/")) { File f = new File(path); return f.isFile() ? f : null; }
        if (path.length() < 3 || path.charAt(1) != ':') return null;
        String letter = path.substring(0, 1), rest = path.substring(3);
        Container c = shortcut.container;
        int exe = rest.toLowerCase(java.util.Locale.ENGLISH).indexOf(".exe");
        if (exe > 0) rest = rest.substring(0, exe + 4);   // no arguments after the .exe
        if (letter.equalsIgnoreCase("c")) return anyCase(new File(c.getRootDir(), ".wine/drive_c"), rest);
        for (String[] drive : c.drivesIterator()) {
            if (drive == null || drive.length < 2 || drive[0] == null || drive[1] == null) continue;
            if (drive[0].replace(":", "").trim().equalsIgnoreCase(letter)) {
                File f = anyCase(new File(drive[1]), rest);
                if (f != null) return f;
            }
        }
        return null;
    }

    // Windows doesn't care about capitals, Android does: find each part of the path in any case
    private static File anyCase(File base, String rest) {
        File exact = new File(base, rest);
        if (exact.isFile()) return exact;
        File dir = base;
        String[] parts = rest.split("/");
        for (String part : parts) {
            if (part.isEmpty() || part.equals(".")) continue;
            File next = new File(dir, part);
            if (!next.exists()) {
                next = null;
                String[] names = dir.list();
                if (names != null) for (String n : names) if (n.equalsIgnoreCase(part.trim())) { next = new File(dir, n); break; }
                if (next == null) return null;
            }
            dir = next;
        }
        return dir.isFile() ? dir : null;
    }

    // a Linux path -> the Windows drive it is on (for desktop shortcuts)
    public static String dosPath(Container c, String unix) {
        for (String[] drive : c.drivesIterator()) {
            if (drive == null || drive.length < 2 || drive[0] == null || drive[1] == null) continue;
            String root = drive[1].endsWith("/") ? drive[1].substring(0, drive[1].length() - 1) : drive[1];
            if (unix.startsWith(root + "/"))
                return drive[0].replace(":", "").trim().toUpperCase() + ":" + unix.substring(root.length()).replace('/', '\\');
        }
        return null;
    }

    // small icons: Scale2x until big (edges stay clean), then a soft resize to the exact size
    public static Bitmap smooth(Bitmap icon, int size) {
        if (icon.getWidth() >= size) return icon;
        Bitmap b = icon.copy(Bitmap.Config.ARGB_8888, false);
        while (b.getWidth() < size) b = scale2x(b);
        return b.getWidth() == size ? b : Bitmap.createScaledBitmap(b, size, size * b.getHeight() / b.getWidth(), true);
    }

    private static Bitmap scale2x(Bitmap src) {
        int w = src.getWidth(), h = src.getHeight();
        int[] in = new int[w * h], out = new int[w * h * 4];
        src.getPixels(in, 0, w, 0, 0, w, h);
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int e = in[y * w + x];
                int b = in[Math.max(y - 1, 0) * w + x], hh = in[Math.min(y + 1, h - 1) * w + x];
                int d = in[y * w + Math.max(x - 1, 0)], f = in[y * w + Math.min(x + 1, w - 1)];
                int e0 = e, e1 = e, e2 = e, e3 = e;
                if (b != hh && d != f) {
                    e0 = d == b ? d : e;
                    e1 = b == f ? f : e;
                    e2 = d == hh ? d : e;
                    e3 = hh == f ? f : e;
                }
                int o = (y * 2) * (w * 2) + x * 2;
                out[o] = e0; out[o + 1] = e1;
                out[o + w * 2] = e2; out[o + w * 2 + 1] = e3;
            }
        }
        return Bitmap.createBitmap(out, w * 2, h * 2, Bitmap.Config.ARGB_8888);
    }

    // a Windows .ico (48 and 32 px, 32-bit) for the desktop shortcut of the game
    public static boolean writeIco(Bitmap icon, File file) {
        try {
            int[] sizes = {48, 32};
            byte[][] images = new byte[sizes.length][];
            for (int i = 0; i < sizes.length; i++) {
                int n = sizes[i];
                Bitmap b = Bitmap.createScaledBitmap(icon, n, n, true);
                int[] px = new int[n * n];
                b.getPixels(px, 0, n, 0, 0, n, n);
                int maskRow = ((n + 31) / 32) * 4;
                java.nio.ByteBuffer buf = java.nio.ByteBuffer.allocate(40 + n * n * 4 + maskRow * n).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                buf.putInt(40).putInt(n).putInt(n * 2).putShort((short)1).putShort((short)32).putInt(0).putInt(n * n * 4 + maskRow * n)
                   .putInt(0).putInt(0).putInt(0).putInt(0);
                for (int y = n - 1; y >= 0; y--)
                    for (int x = 0; x < n; x++) buf.putInt(px[y * n + x]);   // ARGB int = BGRA bytes (little endian)
                for (int y = 0; y < n * maskRow; y++) buf.put((byte)0);
                images[i] = buf.array();
            }
            java.nio.ByteBuffer head = java.nio.ByteBuffer.allocate(6 + 16 * sizes.length).order(java.nio.ByteOrder.LITTLE_ENDIAN);
            head.putShort((short)0).putShort((short)1).putShort((short)sizes.length);
            int offset = 6 + 16 * sizes.length;
            for (int i = 0; i < sizes.length; i++) {
                head.put((byte)sizes[i]).put((byte)sizes[i]).put((byte)0).put((byte)0).putShort((short)1).putShort((short)32)
                    .putInt(images[i].length).putInt(offset);
                offset += images[i].length;
            }
            java.io.ByteArrayOutputStream all = new java.io.ByteArrayOutputStream();
            all.write(head.array());
            for (byte[] image : images) all.write(image);
            byte[] data = all.toByteArray();
            if (file.isFile() && java.util.Arrays.equals(java.nio.file.Files.readAllBytes(file.toPath()), data)) return true;
            file.getParentFile().mkdirs();
            try (FileOutputStream out = new FileOutputStream(file)) { out.write(data); }
            return true;
        }
        catch (Throwable e) {
            return false;
        }
    }
}
"""

# Windroid X desktop icons (drawn for Ahmed): a black modern monitor and a black Recycle Bin with grey stripes
COMPUTER_ICO = """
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
/V998P8ANbCfKw==
"""

DRIVE_ICO = """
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
vzPmL51ePVQ=
"""

BIN_ICO = """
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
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
    with open(os.path.join(assets, "windroid_computer.ico"), "wb") as f:
        f.write(_unpack(COMPUTER_ICO))
    with open(os.path.join(assets, "windroid_bin.ico"), "wb") as f:
        f.write(_unpack(BIN_ICO))
    with open(os.path.join(assets, "windroid_drive.ico"), "wb") as f:
        f.write(_unpack(DRIVE_ICO))
    write(os.path.join(java, "WindroidDesktop.java"), DESKTOP_JAVA)
    write(os.path.join(java, "WindroidIcons.java"), ICONS_JAVA)
    # Winlator's look: dark windows (as in BrunoSX's Winlator), drives D: E: X:(CD) Z:
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("        String desktopTheme = container.getDesktopTheme();\n",
         "        WindroidDesktop.winlatorLook(container);   // Windroid: Winlator's light look + drives D: E: X:\n"
         "        String desktopTheme = container.getDesktopTheme();\n"),
    ])
    edit(os.path.join(java, "container", "Container.java"), [
        ('    public static final String DEFAULT_DRIVES = "F:"+Environment.getExternalStorageDirectory().getAbsolutePath()+"D:"+Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);',
         '    public static final String DEFAULT_DRIVES = "D:"+Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)+"E:"+Environment.getExternalStorageDirectory().getAbsolutePath();'),
    ])
    edit(os.path.join(java, "core", "WineUtils.java"), [
        ('        FileUtils.symlink(container.getRootDir().getPath() + "/../..", dosdevicesPath+"/z:");\n',
         '        FileUtils.symlink(container.getRootDir().getPath() + "/../..", dosdevicesPath+"/z:");\n'
         '        // Windroid: X: = CD drive, as in Winlator (the file manager loads ISO images there)\n'
         '        File driveX = new File(container.getRootDir(), ".wine/drive_x");\n'
         '        if (!driveX.isDirectory()) {\n'
         '            driveX.mkdir();\n'
         '            FileUtils.chmod(driveX, 0771);\n'
         '        }\n'
         '        FileUtils.writeString(new File(driveX, ".windows-serial"), "58000000\\n");\n'
         '        FileUtils.symlink("../drive_x", dosdevicesPath+"/x:");\n'),
    ])
    edit(os.path.join(java, "core", "ExeIconExtractor.java"), [
        # old icons with fewer than 256 / 16 colours (Saladin): the palette has only the colours it uses
        ("                    int paletteSize = 256;\n", "                    int paletteSize = windroidColours(data, 256);\n"),
        ("                    int paletteSize = 16;\n", "                    int paletteSize = windroidColours(data, 16);\n"),
        ("        private static Bitmap decodeDIB(byte[] data, int iconId) {\n",
         "        // Windroid: biClrUsed (offset 32) - how many colours the palette really has\n"
         "        private static int windroidColours(byte[] data, int max) {\n"
         "            int used = data.length >= 36 ? readLE32(data, 32) : 0;\n"
         "            return used > 0 && used <= max ? used : max;\n"
         "        }\n\n"
         "        private static Bitmap decodeDIB(byte[] data, int iconId) {\n"),
        ("                result = Bitmap.createScaledBitmap(raw, ICON_SIZE, ICON_SIZE, true);\n",
         "                // Windroid: small old icons grow smooth (Scale2x), not blurred, not blocky\n"
         "                result = com.winlator.cmod.WindroidIcons.smooth(raw, ICON_SIZE);\n"
         "                if (result.getWidth() != ICON_SIZE || result.getHeight() != ICON_SIZE) result = Bitmap.createScaledBitmap(result, ICON_SIZE, ICON_SIZE, true);\n"),
    ])
    edit(os.path.join(java, "ShortcutsFragment.java"), [
        ("                String iconPath = userIcon.exists() ? userIcon.getPath() : (autoIcon.exists() ? autoIcon.getPath() : null);\n",
         "                String iconPath = userIcon.exists() ? userIcon.getPath() : (autoIcon.exists() ? autoIcon.getPath() : null);\n"
         "                if (iconPath == null && WINDROID_ICON_TRIED.add(shortcut.file.getPath())) {   // Windroid: the game's own icon\n"
         "                    File exeFile = resolveExeFile(shortcut);\n"
         "                    if (exeFile != null) ExeIconExtractor.extractAsync(exeFile, autoIcon, false,\n"
         "                        () -> libraryHandler.post(this::publishLibraryItems));\n"
         "                }\n"),
        ("    private void publishLibraryItems() {\n",
         "    private static final java.util.Set<String> WINDROID_ICON_TRIED = java.util.Collections.synchronizedSet(new java.util.HashSet<>());\n\n"
         "    private void publishLibraryItems() {\n"),
    ])
    edit(os.path.join(java, "widget", "InputControlsView.java"), [
        ("    public synchronized void setProfile(ControlsProfile profile) {\n",
         "    // Windroid: keys a HOLD (toggle) button keeps pressed - other buttons can't let go of them\n"
         "    public static final java.util.Set<Binding> WINDROID_HELD = java.util.concurrent.ConcurrentHashMap.newKeySet();\n\n"
         "    public synchronized void setProfile(ControlsProfile profile) {\n"
         "        WINDROID_HELD.clear();\n"),
        ("                    else xServer.injectKeyRelease(binding.keycode);\n",
         "                    else if (!WINDROID_HELD.contains(binding)) xServer.injectKeyRelease(binding.keycode);   // Windroid: HOLD stays\n"),
    ])
    edit(os.path.join(java, "inputcontrols", "ControlElement.java"), [
        ("                else if (!toggleSwitch || selected) {\n"
         "                    setButtonBindingsActive(false);\n"
         "                }\n\n"
         "                if (!mouseMoveMode && toggleSwitch) {\n"
         "                    selected = !selected;\n",
         "                else if (!toggleSwitch || selected) {\n"
         "                    if (toggleSwitch) windroidHold(false);\n"
         "                    setButtonBindingsActive(false);\n"
         "                }\n\n"
         "                if (!mouseMoveMode && toggleSwitch) {\n"
         "                    selected = !selected;\n"
         "                    if (selected) windroidHold(true);\n"),
        ("    private void setButtonBindingsActive(boolean active) {\n",
         "    // Windroid: a HOLD button's keys stay pressed whatever the other buttons do (cruise control)\n"
         "    private void windroidHold(boolean on) {\n"
         "        for (Binding b : bindings) {\n"
         "            if (b == null || b == Binding.NONE || b.isGamepad() || b.getPointerButton() != null) continue;\n"
         "            if (on) com.winlator.cmod.widget.InputControlsView.WINDROID_HELD.add(b);\n"
         "            else com.winlator.cmod.widget.InputControlsView.WINDROID_HELD.remove(b);\n"
         "        }\n"
         "    }\n\n"
         "    private void setButtonBindingsActive(boolean active) {\n"),
    ])
    edit(os.path.join(java, "container", "ContainerManager.java"), [
        ("                for (File file : files) {\n"
         "                    String fileName = file.getName();\n",
         "                for (File file : files) {\n"
         "                    String fileName = file.getName();\n"
         "                    if (com.winlator.cmod.WindroidDesktop.skipInGames(container, file)) continue;   // Windroid: desktop items, not games\n"
         "                    if (com.winlator.cmod.WindroidDesktop.desktopGame(context, container, file, shortcuts)) continue;   // Windroid: a game put on the desktop\n"),
    ])
    # small old-game icons (32 px) drawn sharp, not blurred, in the Games list
    edit(os.path.join(java, "container", "Shortcut.java"), [
        ("        this.icon = icon;\n        this.iconFile = iconFile;\n",
         "        this.icon = icon;\n        this.iconFile = iconFile;\n"),
        ("        this.wmClass = wmClass;\n",
         "        this.wmClass = wmClass;\n"
         "        try { this.icon = com.winlator.cmod.WindroidIcons.improve(this, this.icon); }   // Windroid: the game's own icon, smooth\n"
         "        catch (Throwable e) {}\n"),
    ])
    # 3 quick taps = right click (Windroid 1); a double tap stays a double click
    edit(os.path.join(java, "widget", "TouchpadView.java"), [
        ("    private Runnable fourFingersTapCallback;\n",
         "    private Runnable fourFingersTapCallback;\n"
         "    private static final short WINDROID_TAP_WINDOW = 300;\n"
         "    private static final short WINDROID_SECOND_TAP_WAIT = 180;\n"
         "    private long windroidLastTapTime = 0;\n"
         "    private int windroidTapCount = 0;\n"
         "    private int windroidTapToken = 0;\n"),
        ("                else if (finger1.isTap()) pressPointerButtonLeft(finger1);\n",
         "                else if (finger1.isTap()) {\n"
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
    edit(os.path.join(java, "XServerDisplayActivity.java"), [
        ("        WineStartMenuCreator.create(this, container);\n",
         "        WineStartMenuCreator.create(this, container);\n"
         "        WindroidDesktop.setup(this, container);   // Windroid: the Windroid 1 desktop + Winlator's file manager\n"),
        ('                args += "\\"wfm.exe\\"";\n',
         '                args += WindroidDesktop.startProgram(container);   // Windroid desktop\n'),
    ])
    log("desktop: Windroid 1 desktop (windesk.exe) + games with their icons + black Computer / Recycle Bin icons + Winlator 11 file manager")
    log("touch: 3 quick taps = right click; Games list: sharp old icons, no Computer / Recycle Bin")
    log("Winlator look: dark windows (BrunoSX's file manager look), drives D: (Download) E: (phone) X: (CD) Z:")
    log("desktop icons on the right; Games list: each game's own icon from its .exe")



# ---------------------------------------------------------------------------
# Arabic: the app in Arabic (Settings -> App language -> العربية, or the phone's language)
# Ludashi's own text, translated (Egyptian-friendly Arabic). Technical names stay as they are.
# ---------------------------------------------------------------------------
ARABIC_STRINGS = """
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
4fpGLrf/8f8AU99oAw==
"""

ARABIC_FILES = ["strings", "ui_strings", "ui_extra_strings", "sidebar_strings", "winz_port_strings",
                "storage_strings", "hud_strings", "app_language"]


def patch_arabic(root):
    import xml.etree.ElementTree as ET
    import json, zlib, base64
    table = json.loads(zlib.decompress(base64.b64decode("".join(ARABIC_STRINGS.split()))).decode("utf-8"))
    res = os.path.join(root, "app", "src", "main", "res")
    out_dir = os.path.join(res, "values-ar")
    os.makedirs(out_dir, exist_ok=True)

    def esc(text):
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    count = 0
    for name in ARABIC_FILES:
        src = os.path.join(res, "values", name + ".xml")
        if not os.path.isfile(src):
            continue
        lines = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
        for e in ET.parse(src).getroot():
            if e.tag != "string" or e.get("translatable") == "false" or len(list(e)):
                continue
            arabic = table.get(e.text or "")
            if not arabic:
                continue
            attrs = "".join(f' {k}="{v}"' for k, v in e.attrib.items() if k != "translatable")
            lines.append(f"    <string{attrs}>{esc(arabic)}</string>")
            count += 1
        lines.append("</resources>")
        write(os.path.join(out_dir, name + ".xml"), "\n".join(lines) + "\n")

    # the language list: + العربية
    edit(os.path.join(res, "values", "app_language.xml"), [
        ('    <string name="app_language_pt_br" translatable="false">Português (Brasil)</string>\n',
         '    <string name="app_language_pt_br" translatable="false">Português (Brasil)</string>\n'
         '    <string name="app_language_arabic" translatable="false">العربية</string>\n'),
    ])
    edit(os.path.join(res, "xml", "locales_config.xml"), [
        ('    <locale android:name="pt-BR" />\n', '    <locale android:name="pt-BR" />\n    <locale android:name="ar" />\n'),
    ])
    kt = os.path.join(root, "app", "src", "main", "java", "com", "winlator", "cmod", "ui", "settings", "AppLanguageSettings.kt")
    edit(kt, [
        ('    val supportedTags: List<String> = listOf("", "en", "pt-BR")\n',
         '    val supportedTags: List<String> = listOf("", "en", "pt-BR", "ar")\n'),
        ('        stringResource(R.string.app_language_pt_br)\n',
         '        stringResource(R.string.app_language_pt_br),\n        stringResource(R.string.app_language_arabic)\n'),
    ])
    log(f"Arabic: {count} texts translated (Settings -> App language -> العربية)")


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
    patch_arabic(root)
    log("phase 1 done - Windroid X is ready to build")


if __name__ == "__main__":
    main()
