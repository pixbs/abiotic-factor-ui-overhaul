-- Header of a panel (backpack, container, ...): optional picture, a title that truncates, actions at the right.
-- props: id, title, picture (texture path), actions { { id, icon } ... }
local L = require("ui.layout")
local tokens = require("ui.tokens")

local S = tokens.space

local function action(a)
    return L.row{
        id = a.id, w = S.headerRow, h = S.headerRow, justify = "center", items = "center",
        L.icon{ texture = a.icon, color = tokens.color.title, w = S.actionIcon, h = S.actionIcon },
    }
end

return function(props)
    local left = L.row{ gap = S.iconGap, items = "center", grow = 1 }
    if props.picture then
        left[#left + 1] = L.icon{ id = props.id .. ".picture", texture = props.picture, w = S.headerRow, h = S.headerRow }
    end
    left[#left + 1] = L.text{ id = props.id .. ".title", text = props.title, style = tokens.type.title,
                              color = tokens.color.title, ellipsis = true, shrink = true }
    local right = L.row{ gap = S.slotGap }
    for _, a in ipairs(props.actions or {}) do right[#right + 1] = action(a) end
    return L.row{ id = props.id, h = S.headerRow, gap = S.iconGap, items = "center", left, right }
end
