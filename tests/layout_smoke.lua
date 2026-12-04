-- Builds the inventory screen against stand-in widgets: catches Lua errors and counts what would be created.
--   lua tests/layout_smoke.lua
package.path = "mod/UIOverhaul/Scripts/?.lua;" .. package.path

local created = {}
local function widget(class)
    local w = { class = class, children = {} }
    created[class] = (created[class] or 0) + 1
    return setmetatable(w, { __index = function(self, key)
        if key == "AddChild" then
            return function(_, child) self.children[#self.children + 1] = child; return widget("Slot") end
        end
        return function() return widget("Value") end
    end })
end

package.loaded.engine = {
    new = function(class) return widget(class) end,
    object = function(path) return path end,
    text = function(t) return t end,
    name = function(n) return n end,
    color = function(c) return c end,
    log = print,
}

local layout = require("ui.layout")
local screen = require("screens.inventory")
for _, case in ipairs{ { 2, 4 }, { 3, 4 }, { 2, 7 } } do
    local fit = screen.fit(1920, 1080, case[1], case[2])
    print(string.format("fit sections=%d rows=%d -> slot %d grid %d side %.1f gear %g", case[1], case[2], fit.slot, fit.grid, fit.side, fit.gearWidth))
end
local tree, fit = screen.tree{ width = 1920, height = 1080, sample = "board" }
local ctx = { outer = {}, font = function() end, box = function(bg) return "box" .. bg.radius end }
layout.build(tree, ctx)
local kinds = {}
for class, n in pairs(created) do if class ~= "Slot" and class ~= "Value" then kinds[#kinds + 1] = class .. " " .. n end end
table.sort(kinds)
print("named nodes: " .. #ctx.nodes .. " | widgets: " .. table.concat(kinds, ", "))
