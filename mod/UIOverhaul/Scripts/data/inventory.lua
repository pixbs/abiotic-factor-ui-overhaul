-- What the inventory screen shows, read from the game. Values come from the character and, for what the game only
-- works out inside its own widgets (item pictures, counts, role, armor), from those widgets: the game keeps them
-- current whether or not they are on screen. Nothing here changes the game.
local engine = require("engine")

local M = {}

local COLLAPSED, HIDDEN = 1, 2

local function shown(widget)
    if not engine.valid(widget) then return false end
    local visibility = widget:GetVisibility()
    return visibility ~= COLLAPSED and visibility ~= HIDDEN
end

local function text(block)
    if not engine.valid(block) then return "" end
    return block:GetText():ToString()
end

-- One of the game's item slot widgets -> the content props of our slot (components/slot.lua).
local function slot(widget)
    local out = {}
    if not engine.valid(widget) then return out end
    if shown(widget.Icon) then out.resource = widget.Icon.Brush.ResourceObject end
    if shown(widget.StackText) then out.count = text(widget.StackText) end
    if shown(widget.HotkeyNumberText) then out.hotkey = text(widget.HotkeyNumberText) end
    return out
end

local function children(panel)
    local out = {}
    if not engine.valid(panel) then return out end
    for i = 0, panel:GetChildrenCount() - 1 do out[#out + 1] = slot(panel:GetChildAt(i)) end
    return out
end

function M.read(inventory)
    local character = inventory.OwningCharacter
    local gear, pack, hotbar = inventory.W_Inventory_EquipSlots, inventory.W_Inventory_PlayerBackpack, inventory.W_PlayerHUD_Hotbar
    local carried = character.CharacterInventory.CurrentTotalInventoryWeight + character.CharacterHotbarInventory.CurrentTotalInventoryWeight
    local data = {
        playerName = text(gear.PlayerNameText),
        role = text(gear.PhDText),
        armor = text(gear.Armor_Text),
        money = character.CurrentMoney,
        weight = { carried = carried, capacity = character.MaxInventoryWeight },
        backpackName = inventory.BackpackName:ToString(),
        backpack = children(pack.W_BackpackGrid.UGrid_InventorySlots),
        hotbar = {},
    }
    for _, name in ipairs{ "HotbarSlot_1", "HotbarSlot_2", "HotbarSlot_3", "HotbarSlot_4", "HotbarSlot_5", "HotbarSlot_6",
                           "HotbarSlot_7", "HotbarSlot_8", "HotbarSlot_FannyPack1", "HotbarSlot_FannyPack2" } do
        local widget = hotbar[name]
        if shown(widget) then data.hotbar[#data.hotbar + 1] = slot(widget) end
    end
    return data
end

return M
