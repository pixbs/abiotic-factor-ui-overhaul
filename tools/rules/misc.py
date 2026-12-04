# Rules of the agent `misc` (text chat, subtitles, tutorial pop-ups, cursors, mod.io browser). Runs inside tools/build_design.py's namespace
# (see load_rule_files()); every key is (widget short name, element name) of widgets that only these screens use.
#
# A screen can be drawn in more than one state; the state is chosen with the environment variable MISC_STATE (comma separated names),
# so the shared build and the agent copy produce the same page. Without the variable nothing below changes any other screen.
import os as _os

_MISC = set(filter(None, _os.environ.get("MISC_STATE", "").split(",")))

# ---------------------------------------------------------------- W_TextChatBox (/Game/Blueprints/Widgets/TextChat)
# Definition = state "chat closed, no messages": BG, BGBlur and TextInputBox are Hidden, TextChat_Vbox is empty
# (W_TextChatBox has no Construct: lines are only created by ChatMessageReady, i.e. by incoming messages = runtime data).
#
# State "chat_open": Abiotic_PlayerController (ui_logic/cfg/Blueprints/Meta/Abiotic_PlayerController.txt, listing line 28367, block 28312)
# sets IsTextChatOpen = True, calls W_TextChatBox.ChangeTextChatVisibility(0) and SetKeyboardFocus(TextInputBox); closing calls it with 3
# (line 44452). ChangeTextChatVisibility (W_TextChatBox.txt, ubergraph block 3189): TextInputBox, BG and BGBlur .SetVisibility(Select(
# CurrentChatVisiblity): 0 -> ByteConst 3 = HitTestInvisible, 1 / 2 / 3 -> ByteConst 2 = Hidden); ChatBoxToggled(True) for 0, False otherwise.
# The input box has keyboard focus -> SEditableTextBox::GetBorderImage (engine_src/.../SEditableTextBox.cpp:252) returns BackgroundImageFocused,
# not Normal / Hovered. Text is empty and the widget has no HintText, so nothing else is drawn (caret not drawn).
if "chat_open" in _MISC:
    for _n in ("TextInputBox", "BG", "BGBlur"):
        RUNTIME_VISIBILITY[("W_TextChatBox", _n)] = "HIT_TEST_INVISIBLE"
    _ws = dict(parse(load("/Game/Blueprints/Widgets/TextChat/W_TextChatBox")["by_name"]["TextInputBox"]["props"]["widget_style"]))
    _ws["BackgroundImageNormal"] = _ws["BackgroundImageHovered"] = _ws["BackgroundImageFocused"]
    RUNTIME_PROPS[("W_TextChatBox", "TextInputBox")] = {"widget_style": _ws}

# ---------------------------------------------------------------- Cursors (/Game/Blueprints/Widgets/Cursors)
# Software cursor widgets: DefaultEngine.ini [/Script/Engine.UserInterfaceSettings] SoftwareCursors=((Default, W_Cursor_Default_C)); the player
# controller swaps them with SetMouseCursorWidget(Default, <class>) in ChangeCursorType (Abiotic_PlayerController.txt, lines 1214 Repair, 1361 Scrap,
# 2714 Butcher, 2861 WeaponCoating, 611 Default). Every cursor: Construct / Tick -> ScaleBox.SetUserSpecifiedScale(GetViewportScale x CursorScale);
# CursorScale = 1 (class defaults), viewport scale = 1.0 at 1920x1080 (DefaultEngine.ini UIScaleRule=ShortestSide, UIScaleCurve key 1080 -> 1.0).
# W_Cursor_Default Construct (ubergraph block 228 -> 396): InputChanged(IsUsingGamepad = False for a mouse player) -> block 746: Image_0.SetBrushFromTexture(
# os_cursor, bMatchSize=False), slot SetPosition(0, 0), SetAlignment(0, 0), CursorScale = 1 (the gamepad branch, block 482, uses os_cursor_gamepad,
# alignment (0.5, 0.5), CursorScale 3.25: texture /Game/Slate/os_cursor_gamepad not extracted).
# The other cursors set nothing at Construct but the scale. W_Cursor_InvItem needs ItemIcon (material M_IconImage + the held item) and StackSize: state.
_CURSOR_DIR = "/Game/Blueprints/Widgets/Cursors/"
_CURSOR_ICON_SLOT = ("(Offsets=(Left=0.000000,Top=0.000000,Right=24.000000,Bottom=24.000000),Anchors=(Minimum=(X=0.500000,Y=0.500000),"
                     "Maximum=(X=0.500000,Y=0.500000)),Alignment=(X=%g,Y=%g))")
if "cursors" in _MISC and "EXTRA_ROOTS" in globals() and "PLACE" in globals():
    _d = load(_CURSOR_DIR + "W_Cursor_Default")["by_name"]["Image_0"]
    _d["slot"] = dict(_d["slot"], layout_data=_CURSOR_ICON_SLOT % (0, 0))   # SetPosition(0, 0), SetAlignment(0, 0)
    # Specimen sheet: the widgets side by side. The positions are presentation only (the cursor widget follows the pointer in the game);
    # each root gets its desired size (SScaleBox::ComputeDesiredSize = child x scale; SConstraintCanvas::ComputeDesiredSize for the canvas).
    for _i, _n in enumerate(("W_Cursor_Default", "W_Cursor_Butcher", "W_Cursor_Repair", "W_Cursor_Scrap", "W_Cursor_WeaponCoating")):
        _a = _CURSOR_DIR + _n
        _ld = load(_a)
        _cv = desired(_a, _ld["by_name"][_ld["roots"][0]])
        _rect = {"position": "absolute", "left": px(240 + 240 * _i), "top": "500px", "width": px(_cv[0]), "height": px(_cv[1])}
        if _i == 0:
            PLACE[:] = [240.0, 500.0, _cv[0], _cv[1]]   # the main asset of the page (W_Cursor_Default)
        else:
            EXTRA_ROOTS.append((_a, _rect))
# Gamepad variant of W_Cursor_Default (ubergraph block 482, reached when AbioticUIActionRouter.IsUsingGamepad): Image_0.SetBrushFromTexture(
# /Game/Slate/os_cursor_gamepad, bMatchSize=False), slot SetPosition(0, 0), SetAlignment(0.5, 0.5), CursorScale = 3.25 -> ScaleBox scale = 1 x 3.25.
if "cursor_gamepad" in _MISC and "PLACE" in globals():
    _d = load(_CURSOR_DIR + "W_Cursor_Default")["by_name"]["Image_0"]
    _d["slot"] = dict(_d["slot"], layout_data=_CURSOR_ICON_SLOT % (0.5, 0.5))
    RUNTIME_PROPS[("W_Cursor_Default", "Image_0")] = {"brush": swap_resource(_d["props"]["brush"], "/Game/Slate/os_cursor_gamepad.os_cursor_gamepad")}
    RUNTIME_PROPS[("W_Cursor_Default", "ScaleBox_154")] = {"user_specified_scale": 3.25}
    PLACE[:] = [240.0, 500.0, 24.0 * 3.25, 24.0 * 3.25]
