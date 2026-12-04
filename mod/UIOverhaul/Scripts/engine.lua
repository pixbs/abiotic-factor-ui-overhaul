-- The only file that calls UE4SS and the engine. Rules: .claude/skills/ue4ss-client-mod.
local M = {}

local RETRY_MS = 3000
local classes, objects = {}, {}

function M.log(msg)
    print(string.format("[UIOverhaul] %s\n", tostring(msg)))
end

function M.valid(obj)
    if obj == nil then return false end
    local ok, res = pcall(function() return obj:IsValid() end)
    return ok and res == true
end

-- A loaded class or asset by path; loads it once if needed.
function M.object(path)
    local found = objects[path]
    if M.valid(found) then return found end
    found = StaticFindObject(path)
    if not M.valid(found) then
        -- An asset of a mod pak is in no asset registry, which UE4SS's LoadAsset needs; this loads by path alone.
        local package, name = path:match("^(.-)%.(.+)$")
        local helpers = StaticFindObject("/Script/AssetRegistry.Default__AssetRegistryHelpers")
        pcall(function() found = helpers:GetAsset({ PackageName = FName(package), AssetName = FName(name) }) end)
    end
    if not M.valid(found) then error("not found: " .. path) end
    objects[path] = found
    return found
end

function M.class(name)
    classes[name] = classes[name] or M.object("/Script/UMG." .. name)
    return classes[name]
end

function M.new(className, outer)
    return StaticConstructObject(M.class(className), outer)
end

function M.library(path)
    return M.object(path)
end

function M.name(text) return FName(text) end
function M.text(text) return FText(text) end

-- sRGB bytes -> the linear colour Slate wants.
function M.color(rgba)
    local function lin(c)
        c = c / 255
        if c <= 0.04045 then return c / 12.92 end
        return ((c + 0.055) / 1.055) ^ 2.4
    end
    return { R = lin(rgba[1]), G = lin(rgba[2]), B = lin(rgba[3]), A = rgba[4] or 1 }
end

-- Post-hooks Blueprint functions of a class, retrying until the game has loaded it.
-- hooks: function name -> callback(Context). Callbacks run on the game's main thread.
function M.hookWhenLoaded(classPath, hooks)
    local done = false
    local function attempt()
        if done then return end
        ExecuteInGameThread(function()
            if done then return end
            if not M.valid(StaticFindObject(classPath)) then pcall(LoadAsset, classPath) end
            if M.valid(StaticFindObject(classPath)) then
                local failed
                for fn, callback in pairs(hooks) do
                    local ok, err = pcall(RegisterHook, classPath .. ":" .. fn, callback)
                    if not ok then failed = err end
                end
                if not failed then
                    done = true
                    M.log("hooked " .. classPath)
                    return
                end
                M.log("hook failed, retrying: " .. tostring(failed))
            end
            ExecuteWithDelay(RETRY_MS, attempt)
        end)
    end
    attempt()
end

-- Level change destroys the whole UI: before() drops state, after() resumes.
function M.onMapChange(before, after)
    if type(RegisterLoadMapPreHook) ~= "function" or type(RegisterLoadMapPostHook) ~= "function" then
        M.log("level change hooks not available in this UE4SS version")
        return
    end
    RegisterLoadMapPreHook(before)
    RegisterLoadMapPostHook(after)
end

function M.forget()
    classes, objects = {}, {}
end

return M
