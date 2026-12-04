"""Builds the mod's UI materials with the Mod Editor, under /Game/Mods/UIOverhaul. mod/shaders/pack.sh runs this
headless, then cooks and packs the result for the game.

M_UIO_Box: a box with pixel-stepped round corners, an optional ring and optional diagonal weight stripes.
Everything is quantised to blocks of Step screen pixels (not layout units): the shader works on the quad's own pixel
grid, taken from the UV derivatives. Lengths (Radius, Ring) are therefore given in screen pixels.

| Parameter | Meaning |
|---|---|
| Tint | fill colour and opacity |
| Radius | corner radius; a block is inside when its centre is inside the round corner (the boards' .px-N shapes) |
| Ring, RingColor | a ring of that width along the edge; inside it the same shape with radius Radius - Ring |
| StripeOpacity, StripeA, StripeB | the boards' weight stripes over the fill: diagonal bands 6 blocks wide, 12 apart |
| Step | block size, 2 |
The widget's tint only fades the box (its alpha).
"""
import unreal

mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
FOLDER = "/Game/Mods/UIOverhaul"

BOX = """float2 size = 1.0 / max(abs(ddx(UV)) + abs(ddy(UV)), 1e-6);    // the quad in screen pixels
float2 p = UV * size;
float2 m = min(p, size - p);                                    // distance to the nearer edges
float2 c = (floor(m / Step) + 0.5) * Step;                      // centre of the pixel block it is in
float2 d = max(Radius - c, 0.0);
float outer = dot(d, d) <= Radius * Radius ? 1.0 : 0.0;
float innerRadius = max(Radius - Ring, 0.0);
float2 ci = c - Ring;
float2 di = max(innerRadius - ci, 0.0);
float inner = (Ring <= 0.0 || (ci.x > 0.0 && ci.y > 0.0 && dot(di, di) <= innerRadius * innerRadius)) ? 1.0 : 0.0;
float2 cell = floor(p / Step);
float band = fmod(cell.x + cell.y, 12.0) < 6.0 ? 1.0 : 0.0;
float3 fill = lerp(TintRGB, lerp(StripeB, StripeA, band), StripeOpacity);
return float4(lerp(RingRGB, fill, inner), outer * lerp(RingA, TintA, inner));"""


def material(name):
    path = FOLDER + "/" + name
    if eal.does_asset_exist(path):
        mat = eal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_UI)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    return mat, path


def link(ok, what):
    if not ok:
        raise RuntimeError("material link failed: " + what)


def build_box():
    mat, path = material("M_UIO_Box")
    y = [0]

    def at():
        y[0] += 130
        return -900, y[0]

    node = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -400, 300)
    node.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    node.set_editor_property("code", BOX)
    names = ["UV", "Radius", "Step", "Ring", "StripeOpacity", "TintRGB", "TintA", "RingRGB", "RingA", "StripeA", "StripeB"]
    pins = []
    for name in names:
        pin = unreal.CustomInput()
        pin.set_editor_property("input_name", name)
        pins.append(pin)
    node.set_editor_property("inputs", pins)

    link(mel.connect_material_expressions(mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, *at()), "", node, "UV"), "UV")
    for name, value in (("Radius", 10.0), ("Step", 2.0), ("Ring", 0.0), ("StripeOpacity", 0.0)):
        scalar = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, *at())
        scalar.set_editor_property("parameter_name", name)
        scalar.set_editor_property("default_value", value)
        link(mel.connect_material_expressions(scalar, "", node, name), name)
    for name, value, rgb, alpha in (("Tint", (1, 1, 1, 1), "TintRGB", "TintA"), ("RingColor", (1, 1, 1, 1), "RingRGB", "RingA"),
                                    ("StripeA", (0.497, 0.468, 0.407, 1), "StripeA", None), ("StripeB", (0.051, 0.048, 0.041, 1), "StripeB", None)):
        vector = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, *at())
        vector.set_editor_property("parameter_name", name)
        vector.set_editor_property("default_value", unreal.LinearColor(*value))
        link(mel.connect_material_expressions(vector, "", node, rgb), rgb)
        if alpha:
            link(mel.connect_material_expressions(vector, "A", node, alpha), alpha)

    rgb = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, 200)
    for channel, on in (("r", True), ("g", True), ("b", True), ("a", False)):
        rgb.set_editor_property(channel, on)
    a = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, 400)
    for channel, on in (("r", False), ("g", False), ("b", False), ("a", True)):
        a.set_editor_property(channel, on)
    link(mel.connect_material_expressions(node, "", rgb, ""), "rgb")
    link(mel.connect_material_expressions(node, "", a, ""), "a")
    fade = mel.create_material_expression(mat, unreal.MaterialExpressionVertexColor, -100, 600)
    opacity = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, 150, 450)
    link(mel.connect_material_expressions(a, "", opacity, "A"), "opacity a")
    link(mel.connect_material_expressions(fade, "A", opacity, "B"), "opacity fade")
    link(mel.connect_material_property(rgb, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR), "colour")
    link(mel.connect_material_property(opacity, "", unreal.MaterialProperty.MP_OPACITY), "opacity")
    mel.recompile_material(mat)
    saved = eal.save_asset(path, only_if_is_dirty=False)
    unreal.log("UIO: material %s saved: %s" % (path, saved))
    if not saved:
        raise RuntimeError("could not save " + path)


build_box()
