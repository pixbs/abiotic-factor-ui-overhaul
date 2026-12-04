-- Flex-style layout on UMG boxes. A node is a plain table of rules; build() turns a tree of nodes into widgets.
-- Nothing here takes a position: sizes come from content, padding, gap, grow and the few fixed sizes the boards give.
--
--   row / col   children in a line. gap, justify (start | center | end | between), items (stretch | start | center | end)
--   stack       children on top of each other; each child: ah, av (stretch | start | center | end) and inset
--   text        text, style (a tokens.type entry), color, ellipsis
--   icon        texture (path) or resource (a brush resource of the game, e.g. an item picture), color, w, h
--               (drawn whole inside that box, as CSS mask-size: contain)
--   space       empty
-- Any node: id, w, h, grow, shrink, align (its own cross-axis alignment), pad {top, right, bottom, left} or a number,
--           bg {color, radius, ring {width, color}, stripes (opacity)}, visible.
local engine = require("engine")
local tokens = require("ui.tokens")

local L = {}

local ALIGN = { stretch = 0, start = 1, center = 2, ["end"] = 3 }
local AUTO, FILL = 0, 1
local SELF_HIT_TEST_INVISIBLE, HIT_TEST_INVISIBLE = 4, 3
local ELLIPSIS = 1

local function node(kind) return function(n) n = n or {}; n.kind = kind; return n end end
L.row, L.col, L.stack, L.text, L.icon, L.space = node("row"), node("col"), node("stack"), node("text"), node("icon"), node("space")

local function margin(p)
    if type(p) == "number" then return { Left = p, Top = p, Right = p, Bottom = p } end
    return { Top = p[1] or 0, Right = p[2] or 0, Bottom = p[3] or 0, Left = p[4] or 0 }
end

-- Children of a row or column with the spacers that justify needs.
local function justified(n)
    local out, spacer = {}, function() return { kind = "space", grow = 1, spacer = true } end
    local justify = n.justify or "start"
    if justify == "center" or justify == "end" then out[#out + 1] = spacer() end
    for i, child in ipairs(n) do
        if i > 1 and justify == "between" then out[#out + 1] = spacer() end
        out[#out + 1] = child
    end
    if justify == "center" then out[#out + 1] = spacer() end
    return out
end

local build

local function line(n, ctx)
    local row = n.kind == "row"
    local panel = engine.new(row and "HorizontalBox" or "VerticalBox", ctx.outer)
    panel:SetVisibility(SELF_HIT_TEST_INVISIBLE)
    local seen = 0
    for _, child in ipairs(justified(n)) do
        local slot = panel:AddChild(build(child, ctx))
        local gap = 0
        if not child.spacer then
            seen = seen + 1
            if seen > 1 then gap = n.gap or 0 end
        end
        slot:SetPadding(row and { Left = gap, Top = 0, Right = 0, Bottom = 0 } or { Left = 0, Top = gap, Right = 0, Bottom = 0 })
        local fill = child.grow or child.shrink
        slot:SetSize({ Value = child.grow or 1, SizeRule = fill and FILL or AUTO })
        local cross = ALIGN[child.align or n.items or "stretch"]
        -- shrink: the slot takes the room that is left and the child, aligned to its start, gets no more of it than
        -- it wants: as wide as its content, or cut off where the room ends (CSS min-width: 0 on a flex item).
        local main = child.shrink and ALIGN.start or ALIGN.stretch
        if row then
            slot:SetVerticalAlignment(cross)
            slot:SetHorizontalAlignment(main)
        else
            slot:SetHorizontalAlignment(cross)
            slot:SetVerticalAlignment(main)
        end
    end
    return panel
end

local function stack(n, ctx)
    local panel = engine.new("Overlay", ctx.outer)
    panel:SetVisibility(SELF_HIT_TEST_INVISIBLE)
    for _, child in ipairs(n) do
        local slot = panel:AddChild(build(child, ctx))
        slot:SetHorizontalAlignment(ALIGN[child.ah or "stretch"])
        slot:SetVerticalAlignment(ALIGN[child.av or "stretch"])
        if child.inset then slot:SetPadding(margin(child.inset)) end
    end
    return panel
end

local function text(n, ctx)
    local style = n.style or tokens.type.body
    local block = engine.new("TextBlock", ctx.outer)
    block:SetText(engine.text(n.text or ""))
    ctx.font(block, style)
    block:SetColorAndOpacity({ SpecifiedColor = engine.color(n.color or tokens.color.body), ColorUseRule = 0 })
    block:SetVisibility(HIT_TEST_INVISIBLE)
    if n.ellipsis then block:SetTextOverflowPolicy(ELLIPSIS) end
    if n.shadow then                                   -- the boards' text-shadow: 0 1px 2px rgba(0, 0, 0, 0.8)
        block:SetShadowOffset({ X = 0, Y = 1 })
        block:SetShadowColorAndOpacity({ R = 0, G = 0, B = 0, A = 0.8 })
    end
    -- The board's line box: as tall as the style's line height, the glyphs in its middle.
    local lineBox = engine.new("SizeBox", ctx.outer)
    lineBox:SetHeightOverride(style.line)
    lineBox:SetVisibility(SELF_HIT_TEST_INVISIBLE)
    local slot = lineBox:AddChild(block)
    slot:SetVerticalAlignment(ALIGN.center)
    slot:SetHorizontalAlignment(ALIGN.stretch)
    n.block = block
    return lineBox
end

local function icon(n, ctx)
    local image = engine.new("Image", ctx.outer)
    if n.texture then image:SetBrushFromTexture(engine.object(n.texture), true) end
    if n.resource then
        image:SetBrushResourceObject(n.resource)
        image:SetDesiredSizeOverride({ X = 64, Y = 64 })     -- square, any size: the box around it sets the size
    end
    if n.color then image:SetColorAndOpacity(engine.color(n.color)) end
    image:SetVisibility(HIT_TEST_INVISIBLE)
    local fit = engine.new("ScaleBox", ctx.outer)       -- the whole picture inside the box, proportions kept
    fit:SetVisibility(SELF_HIT_TEST_INVISIBLE)
    fit:AddChild(image)
    n.image = image
    return fit
end

local function space(n, ctx)
    local spacer = engine.new("Spacer", ctx.outer)
    spacer:SetSize({ X = 0, Y = 0 })
    return spacer
end

local KINDS = { row = line, col = line, stack = stack, text = text, icon = icon, space = space }

build = function(n, ctx)
    local depth = ctx.depth or 0
    if n.id then ctx.depth = depth + 1 end
    local widget = KINDS[n.kind](n, ctx)
    ctx.depth = depth
    if n.pad or n.bg then
        local border = engine.new("Border", ctx.outer)
        border:SetVisibility(SELF_HIT_TEST_INVISIBLE)
        border:SetPadding(margin(n.pad or 0))
        local shaded = n.bg and n.bg.radius and ctx.box(n.bg)        -- pixel corners, ring and stripes are the shader's
        if shaded then
            border:SetBrushFromMaterial(shaded)
            border:SetBrushColor({ R = 1, G = 1, B = 1, A = 1 })
        else
            border:SetBrushColor(engine.color(n.bg and n.bg.color or tokens.color.none))
        end
        border:SetHorizontalAlignment(ALIGN.stretch)
        border:SetVerticalAlignment(ALIGN.stretch)
        border:AddChild(widget)
        n.border = border
        widget = border
    end
    if n.w or n.h then
        local size = engine.new("SizeBox", ctx.outer)
        size:SetVisibility(SELF_HIT_TEST_INVISIBLE)
        if n.w then size:SetWidthOverride(n.w) end
        if n.h then size:SetHeightOverride(n.h) end
        size:AddChild(widget)
        widget = size
    end
    if n.visible == false then widget:SetVisibility(1) end
    if n.id and n.visible ~= false then
        ctx.nodes[#ctx.nodes + 1] = n
        if ctx.probe then widget = ctx.probe(n, widget, depth) or widget end
    end
    n.widget = widget
    return widget
end

-- ctx: outer (owner of the new widgets), font(textBlock, style), box(bg) -> material or nil, nodes (filled: nodes with an id),
--      probe(node, widget, depth) -> widget or nil (development: lets a measuring pass wrap named nodes; depth counts
--      the named nodes around it).
function L.build(tree, ctx)
    ctx.nodes = ctx.nodes or {}
    return build(tree, ctx)
end

return L
