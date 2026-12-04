-- Development only (never shipped): lets a running game be driven from files, on the game's main thread.
--   <dir>/cmd.txt   "<number> <command>"; a new number runs the command once
--   <dir>/out.txt   what the command answered
-- Commands: reload | show [board] | probe <depth> [board] | lua <code>
--   show    opens our screen; "board" fills it as the design board is (container open, the board's slot counts)
--   probe   the same, with every named node of that depth painted in its own flat colour; the colours go to
--           <dir>/probe.json, for tools/uio_measure.py to read the rectangles off a screen capture
local engine = require("engine")

local M = {}

local CHARACTER = "/Game/Blueprints/Characters/Abiotic_PlayerCharacter.Abiotic_PlayerCharacter_C"
local INTERVAL = 0.3

local dir, last, nextPoll = UIO.devDir, UIO.devLast, 0

local function read(path)
    local file = io.open(path, "r")
    if not file then return nil end
    local text = file:read("*a")
    file:close()
    return text
end

local function answer(text)
    local file = io.open(dir .. "/out.txt", "w")
    if file then file:write(tostring(text)); file:close() end
end

local commands = {}

function commands.reload() UIO.reload(); return "reloaded" end

local function liveInventory()        -- the class's own templates have no switcher
    for _, found in ipairs(FindAllOf("W_PlayerInventory_Main_C") or {}) do
        if engine.valid(found) and engine.valid(found.InventoryCustomSwitcher) then return found end
    end
end

local function show(with)
    local inventory = liveInventory()
    if not inventory then return nil end
    inventory:SetVisibility(0)
    UIO.app.rebuild(inventory, with)
    return UIO.app.screen()
end

function commands.show(arg)
    local screen = show{ sample = arg == "board" and "board" or nil }
    return screen and string.format("shown, slot %d", screen.fit.slot) or "no live inventory widget"
end

-- 5 levels per channel; black and white are left out (the game's own text and the empty screen have them).
local function probeColor(index)
    local levels = { 0, 64, 128, 191, 255 }
    index = (index - 1) % 122 + 1
    if index >= 61 then index = index + 1 end      -- 61 is 64, 128, 128: the slot face as this display shows it
    return { levels[index % 5 + 1], levels[(index // 5) % 5 + 1], levels[(index // 25) % 5 + 1] }
end

-- The linear colour that reaches the screen as these bytes: Slate shows sRGB(linear ^ (2.2 / DisplayGamma)), and the
-- game's gamma setting is not 2.2.
local function onScreen(bytes)
    local gamma = FindFirstOf("GameEngine").DisplayGamma
    local out = { A = 1 }
    for i, key in ipairs{ "R", "G", "B" } do
        out[key] = engine.color({ bytes[i], 0, 0 }).R ^ (gamma / 2.2)
    end
    return out
end

function commands.probe(arg)
    local depth, mode = arg:match("^(%d+)%s*(%S*)")
    depth = tonumber(depth)
    local entries, index = {}, 0
    local screen = show{
        sample = mode == "board" and "board" or nil,
        probe = function(node, widget, nodeDepth)
            if nodeDepth ~= depth then return nil end
            index = index + 1
            local color = probeColor(index)
            entries[#entries + 1] = string.format('  {"id": "%s", "color": [%d, %d, %d]}', node.id, color[1], color[2], color[3])
            local over = engine.new("Overlay", widget:GetOuter())
            local paint = engine.new("Border", widget:GetOuter())
            paint:SetBrushColor(onScreen(color))
            for _, child in ipairs{ widget, paint } do      -- both fill the node's box; the paint lies over the node
                local slot = over:AddChild(child)
                slot:SetHorizontalAlignment(0)
                slot:SetVerticalAlignment(0)
            end
            return over
        end,
    }
    if not screen then return "no live inventory widget" end
    local file = assert(io.open(dir .. "/probe.json", "w"))
    file:write(string.format('{"depth": %d, "nodes": [\n%s\n]}\n', depth, table.concat(entries, ",\n")))
    file:close()
    return string.format("%d nodes of depth %d painted", #entries, depth)
end

function commands.lua(code)
    local chunk, err = load(code)
    if not chunk then return "syntax: " .. tostring(err) end
    return tostring(chunk())
end

local function poll()
    local now = os.clock()
    if now < nextPoll then return end
    nextPoll = now + INTERVAL
    local text = read(dir .. "/cmd.txt")
    if not text then return end
    local id, name, rest = text:match("^(%d+)%s+(%S+)%s*(.*)")
    if not id or id == last then return end
    last = id
    UIO.devLast = id
    local ok, result = pcall(function()
        if not commands[name] then return "unknown command " .. tostring(name) end
        return commands[name](rest)
    end)
    answer(id .. " " .. (ok and "ok " or "error ") .. tostring(result))
end

-- The tick hook is registered once and calls whatever poll the latest load of this file left in UIO.devPoll.
function M.start(directory)
    dir = directory
    UIO.devDir = directory
    if not last then
        local first = read(dir .. "/cmd.txt")
        last = first and first:match("^(%d+)") or nil      -- a command left from an earlier run is not run again
    end
    UIO.devPoll = poll
    if not UIO.devHooked then
        UIO.devHooked = true
        engine.hookWhenLoaded(CHARACTER, { ReceiveTick = function() if UIO.devPoll then pcall(UIO.devPoll) end end })
    end
    engine.log("dev console on " .. dir)
end

return M
