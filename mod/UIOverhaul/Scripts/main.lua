-- Entry. Hooks are registered once and call into the current modules, so a reload swaps code without new hooks.
-- A handler that fails switches the mod's screen off until the next level, leaving the game's own.
local engine = require("engine")

UIO = UIO or { failed = false, suspended = false }

local function load()
    UIO.app = require("app")
end

local function guarded(name, fn)
    return function(...)
        if UIO.suspended or UIO.failed then return end
        local ok, err = pcall(fn, ...)
        if not ok then
            UIO.failed = true
            engine.log(name .. " failed, screen off: " .. tostring(err))
        end
    end
end

function UIO.reload()
    if UIO.app then pcall(UIO.app.drop) end
    for name in pairs(package.loaded) do
        if name == "app" or name == "engine" or name:match("^data%.") or name:match("^ui%.") or name:match("^components%.") or name:match("^screens%.") or name:match("^dev%.") then
            package.loaded[name] = nil
        end
    end
    engine = require("engine")
    UIO.failed = false
    load()
    if UIO_DEV then require("dev.console").start(UIO_DEV) end
    engine.log("reloaded")
end

load()

if not UIO.hooked then
    UIO.hooked = true
    local hooks = {}
    for fn in pairs(UIO.app.hooks) do
        hooks[fn] = function(context)
            guarded(fn, function()
                local widget = context:get()
                if engine.valid(widget) then UIO.app.hooks[fn](widget) end
            end)()
        end
    end
    engine.hookWhenLoaded(UIO.app.class, hooks)
    engine.onMapChange(
        function() UIO.suspended = true; pcall(UIO.app.drop) end,
        function() UIO.suspended, UIO.failed = false, false end
    )
    if UIO_DEV then require("dev.console").start(UIO_DEV) end
end
