-- Shows our inventory screen in place of the game's when the inventory is in its plain backpack mode.
-- The game's own widget is left as it is: ours is one more page of its screen switcher.
local engine = require("engine")
local layout = require("ui.layout")
local tokens = require("ui.tokens")
local inventoryScreen = require("screens.inventory")
local inventoryData = require("data.inventory")

local INVENTORY = "/Game/Blueprints/Widgets/Inventory/W_PlayerInventory_Main.W_PlayerInventory_Main_C"
local MODE_BACKPACK = 0
local DESIGN = { width = 1920, height = 1080 }      -- the game's inventory canvas
local STEP = 2                                      -- the box shader's block, in screen pixels

local M = { class = INVENTORY }

local screen        -- { root, nodes, mids, owner } while built

local function context(inventory, options)
    local mids = {}
    local font = engine.object(tokens.font)
    local materials = engine.library("/Script/Engine.Default__KismetMaterialLibrary")
    local scale = engine.library("/Script/UMG.Default__WidgetLayoutLibrary"):GetViewportScale(inventory)
    local boxMaterial
    pcall(function() boxMaterial = engine.object(tokens.material.box) end)
    if not boxMaterial then engine.log("box material missing: corners stay square") end
    return {
        outer = inventory.WidgetTree,
        mids = mids,
        probe = options and options.probe,
        font = function(block, style)
            -- Written into the new text block before Slate builds it; UE4SS cannot pass a font struct to SetFont.
            local info = block.Font
            info.FontObject = font
            info.TypefaceFontName = engine.name(style.bold and "Bold" or "Default")
            info.Size = style.size * 72 / 96         -- px = Size * 96 / 72 (.claude/skills/ui-layout-rules)
        end,
        -- One material instance per look. The shader counts in screen pixels: lengths are scaled to them here,
        -- a ring to whole blocks of the shader's step.
        box = function(bg)
            if not boxMaterial then return nil end
            local ring = bg.ring
            local key = table.concat({ bg.radius, bg.color[1], bg.color[2], bg.color[3], bg.color[4] or 1, bg.stripes or 0,
                ring and ring.width or 0, ring and table.concat(ring.color, "-") or "" }, ",")
            if not mids[key] then
                local mid = materials:CreateDynamicMaterialInstance(inventory, boxMaterial, engine.name("None"), 0)
                mid:SetScalarParameterValue(engine.name("Radius"), bg.radius * scale)
                mid:SetVectorParameterValue(engine.name("Tint"), engine.color(bg.color))
                mid:SetScalarParameterValue(engine.name("StripeOpacity"), bg.stripes or 0)
                if ring then
                    mid:SetScalarParameterValue(engine.name("Ring"), math.max(STEP, math.floor(ring.width * scale / STEP + 0.5) * STEP))
                    mid:SetVectorParameterValue(engine.name("RingColor"), engine.color(ring.color))
                end
                mids[key] = mid
            end
            return mids[key]
        end,
    }
end

local options = {}      -- development: probe, sample (see dev/console.lua)

local function ours(inventory)
    if screen and engine.valid(screen.root) and screen.owner == inventory:GetAddress() then return screen end
    local ctx = context(inventory, options)
    local tree, fit = inventoryScreen.tree{ width = DESIGN.width, height = DESIGN.height, sample = options.sample,
                                            data = not options.sample and inventoryData.read(inventory) or nil }
    local root = layout.build(tree, ctx)
    inventory.InventoryCustomSwitcher:AddChild(root)
    screen = { root = root, tree = tree, nodes = ctx.nodes, mids = ctx.mids, fit = fit, owner = inventory:GetAddress() }
    engine.log(string.format("built inventory screen: slot %d, %d named nodes", fit.slot, #ctx.nodes))
    return screen
end

local function activate(inventory)
    local switcher = inventory.InventoryCustomSwitcher
    local index = switcher:GetChildIndex(ours(inventory).root)
    -- The switcher skips a set to the index it remembers, which is stale after a page was removed: go through 0.
    switcher:SetActiveWidgetIndex(0)
    switcher:SetActiveWidgetIndex(index)
end

-- Rebuilds the screen with development options and shows it.
function M.rebuild(inventory, with)
    M.drop()
    options = with or {}
    activate(inventory)
end

M.hooks = {
    -- The game has just chosen its own page for the mode; in backpack mode ours goes on top of that choice.
    RefreshInventoryMode = function(inventory)
        if inventory.InventoryMode ~= MODE_BACKPACK or not engine.valid(inventory.InventoryCustomSwitcher) then return end
        M.drop()                -- built anew from the game's current state each time the backpack tab comes up
        activate(inventory)
    end,
}

function M.screen() return screen end

function M.drop()
    if screen and engine.valid(screen.root) then pcall(function() screen.root:RemoveFromParent() end) end
    screen = nil
end

return M
