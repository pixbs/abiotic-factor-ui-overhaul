-- The inventory's Backpack tab (Backpack_Grid board): header, gear and character, backpack grid, optional container, footer.
-- This file is the layout only. Sample values stand where live data goes.
local L = require("ui.layout")
local tokens = require("ui.tokens")
local slot = require("components.slot")
local panelHeader = require("components.panel_header")

local C, T, S, I = tokens.color, tokens.type, tokens.space, tokens.icon
local HINTS_HEIGHT = 74.38      -- the footer's key hint block on the board (three lines)
local GEAR = 7                  -- slots in each gear column
-- Key pictures: the boards' sizes for a one-letter key, a word key and a mouse button.
local KEY = { letter = { 19.5774, 18.9153 }, word = { 39.1548, 18.9153 }, mouse = { 25.49, 21.19 } }
local WEIGHT_BAR = { width = 160, height = 6, marker = 16, heavy = 0.746, over = 0.949 }

local M = {}

-- One slot size for the whole screen, as the board's script computes it: the grid's columns fill their share of the
-- width, lowered until the gear columns and the grids fit the height.
function M.fit(width, height, sections, rows)
    local pads = (S.panelPad + S.panelSide) + (sections - 1) * 2 * S.panelPad + (sections > 2 and (S.panelSide - S.panelPad) or 0)
    local gaps = S.sectionGap * (sections - 1)
    local byWidth = math.floor(((width - gaps - pads) / sections - (S.columns - 1) * S.slotGap) / S.columns)
    local function fits(s)
        local footer = S.footerTop + S.footerBottom + math.max(s, HINTS_HEIGHT)
        local inner = height - S.headerHeight - footer - 1 - 2 * S.panelPad
        if GEAR * s + (GEAR - 1) * S.slotGap + S.headerRow + S.panelGap > inner then return false end
        return rows * s + (rows - 1) * S.slotGap <= inner - S.headerRow - S.panelGap
    end
    local s = byWidth
    while s > 1 and not fits(s) do s = s - 1 end
    local grid = S.columns * s + (S.columns - 1) * S.slotGap
    local spare = math.max(0, width - gaps - pads - sections * grid)
    local capped = s < byWidth
    return { slot = s, grid = grid, side = capped and spare / 2 or 0, gearWidth = grid + (capped and 0 or spare) }
end

-- content: slot number -> the slot's content props (components/slot.lua).
local function slots(prefix, count, size, color, content)
    local out = {}
    for i = 1, count do
        local props = { id = prefix .. i, size = size, color = color }
        for key, value in pairs(content and content[i] or {}) do props[key] = value end
        out[i] = slot(props)
    end
    return out
end

local function key(id, kind)
    return L.space{ id = id, w = KEY[kind][1], h = KEY[kind][2] }
end

-- value: carried weight / capacity. The markers stand at the shares where the game calls the load heavy and
-- over-encumbered; they hang over the bar, centred on their share.
local function weightBar(value)
    local B = WEIGHT_BAR
    local function marker(id, share, color)
        return L.icon{ id = id, texture = I.marker, color = color, w = B.marker, h = B.marker, ah = "start", av = "center",
                       inset = { 0, 0, 0, share * B.width - B.marker / 2 } }
    end
    -- As tall as a marker, the bar in its middle: a marker taller than its box would be cut off.
    return L.stack{ w = B.width, h = B.marker,
        L.space{ id = "weight.bar", av = "center", h = B.height, bg = { color = C.track, radius = tokens.radius.bar } },
        L.space{ id = "weight.fill", ah = "start", av = "center", w = B.width * math.min(value, 1), h = B.height,
                 bg = { color = C.weight, radius = tokens.radius.bar } },
        marker("weight.heavy", B.heavy, C.weight),
        marker("weight.over", B.over, C.over),
    }
end

local function column(prefix, size)
    local col = L.col{ gap = S.slotGap, pad = { S.headerRow + S.panelGap, 0, 0, 0 } }
    for i, s in ipairs(slots(prefix, GEAR, size)) do col[i] = s end
    return col
end

local function grid(prefix, count, size, color, content)
    local rows = L.col{ gap = S.slotGap, items = "start" }
    local all = slots(prefix, count, size, color, content)
    for first = 1, count, S.columns do
        local row = L.row{ gap = S.slotGap }
        for i = first, math.min(first + S.columns - 1, count) do row[#row + 1] = all[i] end
        rows[#rows + 1] = row
    end
    return rows
end

local function tab(id, label, icon, active)
    local color = active and C.strong or C.body
    return L.col{ id = id, h = 60, pad = { 0, 16, 0, 16 }, justify = "center", items = "center", gap = 4,
        L.icon{ texture = icon, color = color, w = 32, h = 32 },
        L.text{ text = label, style = T.label, color = color },
    }
end

local function header(fit, data)
    return L.row{ id = "header", h = S.headerHeight, pad = { 0, S.headerSide + fit.side, 0, S.headerSide + fit.side },
        items = "center", bg = { color = C.header },
        L.row{ grow = 1, gap = 26, items = "center",
            L.row{ gap = 6, items = "center",
                L.icon{ id = "armor.icon", texture = I.armor, color = C.title, w = 26, h = 26 },
                L.text{ id = "armor.label", text = "Armor", style = T.body },
                L.text{ id = "armor.value", text = data.armor, style = T.label, color = C.strong },
            },
            L.row{ gap = 6, items = "center",
                L.text{ id = "money.label", text = "Money", style = T.body },
                L.text{ id = "money.value", text = "$" .. data.money, style = T.label, color = C.strong },
            },
        },
        L.row{ gap = 10, items = "center",
            key("tabs.previous", "letter"),
            L.row{ gap = 14, pad = { 0, 12, 0, 12 },
                tab("tab.backpack", "Backpack", I.tabBackpack, true),
                tab("tab.health", "Health", I.tabHealth),
                tab("tab.crafting", "Crafting", I.tabCrafting),
                tab("tab.journal", "Journal", I.tabJournal),
                tab("tab.skills", "Skills", I.tabSkills),
            },
            key("tabs.next", "letter"),
        },
        L.row{ grow = 1, gap = 10, items = "center", justify = "end",
            L.icon{ id = "weight.icon", texture = I.weight, color = C.weight, w = 26, h = 26 },
            weightBar(data.weight.capacity > 0 and data.weight.carried / data.weight.capacity or 0),
            L.text{ id = "weight.value", style = T.label, color = C.strong,
                    text = string.format("%d / %d", math.floor(data.weight.carried), math.floor(data.weight.capacity)) },
        },
    }
end

local function gearPanel(fit, data)
    return L.col{ id = "panel.gear", gap = S.panelGap, pad = { S.panelPad, S.panelPad, S.panelPad, S.panelSide },
        bg = { color = C.panel, radius = tokens.radius.panel }, w = fit.gearWidth + S.panelPad + S.panelSide,
        L.row{ grow = 1, gap = S.panelGap,
            column("gear.left.", fit.slot),
            L.col{ grow = 1, gap = S.panelGap, items = "center",
                L.col{ gap = 8, items = "center",
                    L.text{ id = "player.name", text = data.playerName, style = T.title, color = C.title, ellipsis = true },
                    L.text{ id = "player.role", text = data.role, style = T.body, ellipsis = true },
                },
                L.space{ id = "player.figure", grow = 1, align = "stretch" },
            },
            column("gear.right.", fit.slot),
        },
    }
end

local function backpackPanel(fit, count, content, title)
    return L.col{ id = "panel.backpack", gap = S.panelGap, pad = S.panelPad, bg = { color = C.panel, radius = tokens.radius.panel },
        w = fit.grid + 2 * S.panelPad,
        panelHeader{ id = "backpack.header", title = title, picture = I.tabBackpack,
                     actions = { { id = "backpack.sort", icon = I.sort } } },
        L.col{ id = "backpack.area", grow = 1, grid("backpack.slot.", count, fit.slot, nil, content) },
    }
end

local function panelButton(id, label)
    return L.row{ id = id, grow = 1, h = 52, pad = { 0, 16, 0, 16 }, gap = 10, justify = "center", items = "center",
        bg = { color = C.containerSlot, radius = tokens.radius.button },
        L.text{ text = label, style = T.label, color = C.strong, ellipsis = true },
    }
end

local function containerPanel(fit, count)
    return L.col{ id = "panel.container", gap = S.panelGap, pad = { S.panelPad, S.panelSide, S.panelPad, S.panelPad },
        bg = { color = C.panelContainer, radius = tokens.radius.panel }, w = fit.grid + S.panelPad + S.panelSide,
        panelHeader{ id = "container.header", title = "Metal & Glass S", picture = I.tabBackpack,
                     actions = { { id = "container.sort", icon = I.sort }, { id = "container.rename", icon = I.edit } } },
        L.col{ id = "container.area", grow = 1, grid("container.slot.", count, fit.slot, C.containerSlot) },
        L.row{ gap = S.slotGap, panelButton("container.takeAll", "Take all"), panelButton("container.storeSame", "Store all of same type") },
    }
end

-- Key hints: two columns, the keys right-aligned against their labels; a line is as tall as its taller part.
local function hints()
    local lines = {
        { id = "hint.transfer", label = "Quick-Transfer", keys = { { "word" }, "+", { "mouse" } } },
        { id = "hint.options", label = "Item Options", keys = { { "mouse" } } },
        { id = "hint.drop", label = "Drop Item", keys = { { "letter" } } },
    }
    local keys, labels = L.col{ gap = S.slotGap, items = "end" }, L.col{ gap = S.slotGap }
    for _, line in ipairs(lines) do
        local height = T.body.line
        local row = L.row{ gap = S.slotGap, items = "center", justify = "end" }
        for n, part in ipairs(line.keys) do
            if type(part) == "table" then
                height = math.max(height, KEY[part[1]][2])
                row[#row + 1] = key(line.id .. ".key" .. n, part[1])
            else
                row[#row + 1] = L.text{ text = part, style = T.body }
            end
        end
        row.h = height
        keys[#keys + 1] = row
        labels[#labels + 1] = L.row{ id = line.id .. ".label", h = height, items = "center", L.text{ text = line.label, style = T.body } }
    end
    return L.row{ id = "hints", gap = 10, keys, labels }
end

local function footer(fit, content)
    local bar = L.row{ id = "hotbar", gap = S.slotGap }
    for i, s in ipairs(slots("hotbar.slot.", #content, fit.slot, nil, content)) do bar[i] = s end
    return L.row{ id = "footer", items = "end", pad = { S.footerTop, S.footerSide + fit.side, S.footerBottom, S.footerSide + fit.side },
        L.text{ id = "hotbar.item", text = "", style = T.label, color = C.strong, ellipsis = true, grow = 1, align = "center" },
        bar,
        L.row{ grow = 1, justify = "end", items = "end", hints() },
    }
end

-- What the Backpack_Grid board shows, for comparing the two.
local BOARD = {
    playerName = "Player name", role = "Summer Intern", armor = "5", money = 79, backpackName = "Security Pack",
    weight = { carried = 93.6, capacity = 108 },
    hotbar = { [3] = { selected = true, bars = { { value = 0.45, color = C.durability } } } },
    backpack = { [2] = { count = "3" } },
}
for i = 1, 21 do BOARD.backpack[i] = BOARD.backpack[i] or {} end
for i = 1, 10 do
    BOARD.hotbar[i] = BOARD.hotbar[i] or {}
    BOARD.hotbar[i].hotkey = tostring(i % 10)
end

-- props: width, height (design units of the screen), data (data/inventory.lua), containerSlots (nil: no container
--        open), sample = "board": filled as the Backpack_Grid board is, to compare the two.
function M.tree(props)
    local data, inContainer = props.data, props.containerSlots
    if props.sample == "board" then data, inContainer = BOARD, 30 end
    local count = #data.backpack
    local sections = inContainer and 3 or 2
    local rows = math.ceil(math.max(count, inContainer or 0) / S.columns)
    local fit = M.fit(props.width, props.height, sections, rows)
    local main = L.row{ id = "main", grow = 1, gap = S.sectionGap, justify = "center", pad = { 0, 0, 1, 0 },
        gearPanel(fit, data),
        backpackPanel(fit, count, data.backpack, data.backpackName),
    }
    if inContainer then main[#main + 1] = containerPanel(fit, inContainer) end
    return L.col{ id = "screen", header(fit, data), main, footer(fit, data.hotbar) }, fit
end

return M
