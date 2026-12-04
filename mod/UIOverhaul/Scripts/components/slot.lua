-- Item slot (SlotStates_Redesign and Backpack_Grid boards): a square face with pixel corners; its content lies over
-- it, each part placed by its distance from the slot's edges.
-- props: id, size, color, picture (texture path) or resource (a game brush resource), count (text), hotkey (text),
--        selected, stripes (weight opacity),
--        bars { { value 0..1, color } ... } from the bottom up.
local L = require("ui.layout")
local tokens = require("ui.tokens")

local C, T = tokens.color, tokens.type
local PICTURE_INSET = 6 / 84        -- left/top 7.1429 %, width/height 85.7143 %: grows with the slot
local EDGE = 6                      -- count, hotkey number and bars: 6 px from the edges at any slot size
local BAR = 4                       -- bar height; the next bar sits one bar and 2 px higher
local RING = 2

return function(props)
    local size = props.size
    local face = { color = props.color or C.slot, radius = tokens.radius.slot, stripes = props.stripes }
    if props.selected then face.ring = { width = RING, color = C.title } end
    local slot = L.stack{
        id = props.id, w = size, h = size,
        L.space{ bg = face },
        L.icon{ id = props.id and (props.id .. ".picture"), texture = props.picture, resource = props.resource,
                inset = size * PICTURE_INSET, visible = (props.picture or props.resource) ~= nil },
    }
    for i, bar in ipairs(props.bars or {}) do
        local width = size - 2 * EDGE
        slot[#slot + 1] = L.stack{ id = props.id and (props.id .. ".bar" .. i), ah = "stretch", av = "end",
            inset = { 0, EDGE, EDGE + (i - 1) * (BAR + 2), EDGE },
            L.space{ h = BAR, bg = { color = C.track, radius = tokens.radius.thin } },
            L.space{ ah = "start", w = width * bar.value, h = BAR, bg = { color = bar.color, radius = tokens.radius.thin } },
        }
    end
    if props.hotkey then
        slot[#slot + 1] = L.text{ id = props.id and (props.id .. ".hotkey"), text = props.hotkey, style = T.count, color = C.body,
                                  ah = "start", av = "start", inset = { EDGE, 0, 0, EDGE } }
    end
    if props.count then
        slot[#slot + 1] = L.text{ id = props.id and (props.id .. ".count"), text = props.count, style = T.count, color = C.strong,
                                  shadow = true, ah = "end", av = "end", inset = { 0, EDGE, EDGE, 0 } }
    end
    return slot
end
