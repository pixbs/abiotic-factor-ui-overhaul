# Rules of the agent `rename` (container rename modal). Runs inside tools/build_design.py's namespace (see load_rule_files()).
# State = environment variable RENAME_STATE (comma separated names); without it nothing below changes any screen.
#
# State "container_rename": the inventory with a container open (build with --state, the container's DisplayName from it) and the rename popup over it.
import os as _os

_RENAME = set(filter(None, _os.environ.get("RENAME_STATE", "").split(",")))
_TIB = "W_MenuPopup_TextInputBox"


def _inv_text(key):
    return loctable('LOCTABLE("/Game/StringTables/StringTable_Inventory.StringTable_Inventory", "%s")' % key) or ""


# W_Inventory_Container (W_Inventory_Container.txt ubergraph): Button_EditContainerName.OnClicked -> 6461 -> 6356 (MainInventoryComponent valid) -> 5326..6355:
#   Create(W_MenuPopup_TextInputBox); Text_InputHint = container_rename_hinttext; Text_InputDefault = MainInventoryComponent.DisplayName; Text_Main = container_rename_maintext;
#   Text_Title = container_rename_title; AllowSpecialCharacters True; Character_Limit 21; AddToViewport(0); EditableTextInput.SetKeyboardFocus();
#   YesClicked -> SetNewContainerName, NoClicked -> CancelRenameContainer.
# Over the inventory: the HUD holding W_PlayerInventory_Main is AddToViewport(0) too (Abiotic_PlayerCharacter.txt ubergraph 73789); SOverlay::AddSlot puts an equal
#   ZOrder after the slots already there (SOverlay.cpp:252), so the popup is drawn on top, as a full-viewport root.
# W_MenuPopup_TextInputBox.Construct (W_MenuPopup_TextInputBox.txt ubergraph block 428; no PreConstruct): SetIsPassword(Is Password = False);
#   Button_ShowPassword = Select(False -> 1 Collapsed); MainText = Text_Main; TitleText = ToUpper(Text_Title); SetHintText(Text_InputHint); SetText(Text_InputDefault).
#   ErrorText (Collapsed) and CircularThrobber_0 (Hidden) keep their definition visibility until an error / a click.
if "container_rename" in _RENAME and "EXTRA_ROOTS" in globals():
    EXTRA_ROOTS.append(("/Game/Blueprints/Widgets/MenuSystem/" + _TIB,
                        {"position": "absolute", "left": "0px", "top": "0px", "width": "%dpx" % ROOT_SIZE[0], "height": "%dpx" % ROOT_SIZE[1]}))
    RUNTIME_TEXT[(_TIB, "TitleText")] = _inv_text("container_rename_title").upper()
    RUNTIME_TEXT[(_TIB, "MainText")] = _inv_text("container_rename_maintext")
    RUNTIME_VISIBILITY[(_TIB, "Button_ShowPassword")] = "COLLAPSED"

    _e = load("/Game/Blueprints/Widgets/MenuSystem/" + _TIB)["by_name"]["EditableTextInput"]
    _ws = dict(parse(_e["props"]["widget_style"]))
    # Keyboard focus -> SEditableTextBox::GetBorderImage returns BackgroundImageFocused before any hover test (SEditableTextBox.cpp:252-260).
    _ws["BackgroundImageNormal"] = _ws["BackgroundImageHovered"] = _ws["BackgroundImageFocused"]
    # Foreground: the style's Focused/ForegroundColor are UseColor_Foreground, the user widget's ForegroundColor is UseForeground (UserWidget.cpp:91),
    #   nothing above sets one -> the root FWidgetStyle foreground, White (WidgetStyle.h:21).
    _fg = {"R": 1.0, "G": 1.0, "B": 1.0, "A": 1.0}
    # SelectedBackgroundColor is UseColor_Foreground (engine default) -> (White - foreground) * 0.5 + FLinearColor(-0.2, -0.05, 0.15) (A = 1)
    #   (SlateEditableTextTypes.cpp:204-206); negative channels pack to 0 (FLinearColor::ToFColorSRGB, Color.cpp:250-252).
    _sel = {k: max(0.0, (1.0 - _fg[k]) * 0.5 + d) for k, d in (("R", -0.2), ("G", -0.05), ("B", 0.15))}
    _sel["A"] = min(1.0, (1.0 - _fg["A"]) * 0.5 + 1.0)
    _font = parse(_ws["TextStyle"]["Font"]) if isinstance(_ws["TextStyle"]["Font"], str) else _ws["TextStyle"]["Font"]
    _ff = FONT_FILES.get(("texgyreadventor_Font", str(_font.get("TypefaceFontName", "Default")))) or FONT_FILES.get(("texgyreadventor_Font", "Default"))
    # Caret width = clamp(0.08 x max character height, 1, 2) (TextEditHelper.cpp:13-18); max character height = size px x line height / em of the face.
    _caret_w = min(2.0, max(1.0, 0.08 * float(_font.get("Size", 24)) * 96.0 / 72.0 * font_metrics(_ff[0]))) if _ff else 2.0
    RUNTIME_PROPS[(_TIB, "EditableTextInput")] = {"widget_style": _ws, "hint_text": _inv_text("container_rename_hinttext"), "foreground": _fg,
                                                  "selection_color": _sel, "caret_width": _caret_w,
                                                  # SetKeyboardFocus (cause SetDirectly, not Mouse) + SelectAllTextWhenFocused True -> all text selected,
                                                  # caret at the end, visible (HandleFocusReceived, SlateEditableTextLayout.cpp:859-882)
                                                  "select_all": True, "caret": True}

    def _rename_state(state):
        # Text_InputDefault = MainInventoryComponent.DisplayName (raw; the container header shows it upper-cased)
        name = state.get("container", {}).get("display_name")
        if name:
            RUNTIME_PROPS[(_TIB, "EditableTextInput")]["text"] = name
    STATE_HOOKS.append(_rename_state)
