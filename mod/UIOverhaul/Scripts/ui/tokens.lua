-- Design tokens of the redesign boards (Backpack_Grid, SlotStates_Redesign): the one place for their numbers.
local T = {}

-- sRGB, as on the boards.
T.color = {
    header = { 16, 41, 45 },
    panel = { 31, 71, 85 },
    panelContainer = { 59, 72, 61 },
    slot = { 40, 92, 99 },
    containerSlot = { 145, 112, 69 },
    title = { 113, 197, 246 },
    body = { 180, 214, 220 },
    strong = { 255, 255, 255 },
    weight = { 255, 227, 86 },
    over = { 255, 121, 121 },
    durability = { 0, 188, 0 },
    track = { 0, 0, 0, 0.45 },
    none = { 0, 0, 0, 0 },
}

-- Typography classes: font size and line height in board px.
T.type = {
    title = { size = 32, line = 42, bold = true },      -- .t-t
    label = { size = 16, line = 20, bold = true },      -- .t-l
    body = { size = 16, line = 20, bold = false },      -- .t-b
    count = { size = 13, line = 16, bold = true },      -- .t-c
}
T.font = "/Game/Blueprints/Widgets/Fonts/texgyreadventor_Font.texgyreadventor_Font"

-- Pixel-stepped corner sizes (.px-N).
T.radius = { thin = 2, bar = 3, button = 10, slot = 10, panel = 24 }

T.space = {
    headerHeight = 80, headerSide = 66,
    panelPad = 26, panelSide = 42, panelGap = 16, sectionGap = 3,
    slotGap = 6, slotBase = 84, columns = 6,
    footerTop = 26, footerSide = 42, footerBottom = 42,
    headerRow = 42, actionIcon = 26, iconGap = 10,
}

-- Game textures behind the boards' icons (mod_src/layouts/inventory_assets.json).
T.icon = {
    armor = "/Game/Textures/GUI/CustomizationIcons/Categories/icon_shield.icon_shield",
    weight = "/Game/Textures/GUI/icon_weight.icon_weight",
    marker = "/Game/Textures/GUI/Icons/icon_encumbrancemarker.icon_encumbrancemarker",
    sort = "/Game/Textures/GUI/Icons/icon_resources.icon_resources",
    edit = "/Game/Textures/GUI/icon_edit.icon_edit",
    tabBackpack = "/Game/Textures/GUI/icon_backpack.icon_backpack",
    tabHealth = "/Game/Textures/GUI/icon_health_status.icon_health_status",
    tabCrafting = "/Game/Textures/GUI/icon_crafting.icon_crafting",
    tabJournal = "/Game/Textures/GUI/Icons/icon_pda.icon_pda",
    tabSkills = "/Game/Textures/GUI/Icons/icon_skills.icon_skills",
}

T.material = { box = "/Game/Mods/UIOverhaul/M_UIO_Box.M_UIO_Box" }

return T
