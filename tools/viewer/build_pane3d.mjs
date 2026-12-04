// Bundles live3d.js with the inventory character pane's config into extracted/Player3D/pane3d.js (one classic script for a board's <head>).
//   node tools/viewer/build_pane3d.mjs <dir holding node_modules/three> <esbuild package dir> [--local DIR]
// --local DIR: files copied to DIR/a/ and addressed relatively, plus DIR/index.html showing the viewer frozen at the exported time
// beside the engine's render of the same pose (extracted/Renders/player_pane_idle_x4.png), for checking before anything is uploaded.
// Inputs: extracted/Player3D/scene.json + player.glb (tools/export/run_ue_export_player3d.ps1, blender_player3d.py), the textures
// (tools/extract_textures.py), and their upload addresses in tools/design_assets.json (tools/record_uploads.py).
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const args = process.argv.slice(2);
const li = args.indexOf('--local');
const LOCAL = li >= 0 ? path.resolve(args.splice(li, 2)[1]) : null;
const [threeDir, esbuildDir] = args;
if (!threeDir || !esbuildDir) throw new Error('usage: build_pane3d.mjs <dir holding node_modules/three> <esbuild package dir> [--local DIR]');
const KEY = 'InventoryCharacterPane_Mat';   // the material the pane's Image brush draws
const D = path.join(ROOT, 'extracted', 'Player3D');
const scene = JSON.parse(fs.readFileSync(path.join(D, 'scene.json'), 'utf8'));
const table = JSON.parse(fs.readFileSync(path.join(ROOT, 'tools', 'design_assets.json'), 'utf8'));
const byPath = Object.fromEntries(Object.entries(table).map(([k, v]) => [path.resolve(k).toLowerCase(), v]));
const url = (local) => {
  if (LOCAL) {
    fs.mkdirSync(path.join(LOCAL, 'a'), { recursive: true });
    fs.copyFileSync(local, path.join(LOCAL, 'a', path.basename(local)));
    return 'a/' + path.basename(local);
  }
  const u = byPath[path.resolve(local).toLowerCase()];
  if (!u) throw new Error('not uploaded: ' + local);
  return u;
};

// Unreal world (cm; X forward, Y right, Z up) -> glTF (m; Y up), the chain blender_player3d.py checks on the bones:
// Unreal FBX export mirrors Y, Blender keeps Z up and scales to m, the glTF export maps Blender (x, y, z) to (x, z, -y).
const point = (v) => [v.x * 0.01, v.z * 0.01, v.y * 0.01];
const dir = (v) => [v.x, v.z, v.y];
const srgbToLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);   // FLinearColor(FColor)

const cam = scene.camera;
if (cam.capture_source !== 'SCS_SCENE_COLOR_HDR' || cam.projection_type !== 'PERSPECTIVE') throw new Error('capture not handled: ' + cam.capture_source);
if (cam.target.size[0] !== cam.target.size[1]) throw new Error('non-square target: the FOV would need its aspect');
if (Object.keys(cam.post_process).length) throw new Error('post-process overrides not handled');

// The game turns the pane by the SpringArm's yaw (W_Inventory_EquipSlots CheckRotateState, AutoRotateInventoryCam): camera and light
// hang on the arm's end, so with no lag, no collision and an upright arm they orbit rigidly around the arm's vertical axis.
const rig = scene.rig;
const arm = rig.SpringArm;
for (const n of ['CharacterPane_RenderTarget', 'CharacterPane_SpotLight']) if (rig[n].parents[0] !== 'SpringArm') throw new Error(n + ' not on the SpringArm');
if (arm.enable_camera_lag || arm.enable_camera_rotation_lag || arm.do_collision_test || arm.use_pawn_control_rotation || arm.absolute_rotation) throw new Error('spring arm setting not handled');
if (Math.abs(arm.up.z - 1) > 1e-6) throw new Error('arm not upright: its yaw axis is not vertical');
const pivot = point({ x: arm.location.x + arm.target_offset.x, y: arm.location.y + arm.target_offset.y, z: arm.location.z + arm.target_offset.z });

const light = scene.lights.CharacterPane_SpotLight;
if (light.intensity_units !== 'UNITLESS' || !light.use_inverse_squared_falloff) throw new Error('light units not handled');
const deg = Math.PI / 180;
const inner = Math.min(Math.max(light.inner_cone_angle, 0), 89) * deg;                                  // FSpotLightSceneProxy
const outer = Math.min(Math.max(light.outer_cone_angle * deg, inner + 0.001), 89 * deg + 0.001);

// Material instances of M_AbioticCharacter_Master: the base colour in live3d.js holds only for these switch / parameter values.
const MASTER = '/Game/Models/Characters/M_AbioticCharacter_Master.M_AbioticCharacter_Master';
const WHITE = '/Engine/EngineResources/WhiteSquareTexture.WhiteSquareTexture';
const SWITCHES = { UseCustomCubemap: false, Cracks: false, UsesSpecular: false, EmissiveTexture: false, MaskedTexture: false, BloodStains: true, FleshCuts: true };
const materials = {};
const textures = {};
for (const part of Object.values(scene.parts)) {
  for (const p of part.materials) {
    const m = scene.materials[p];
    const name = p.split('.').pop();
    const fail = (why) => { throw new Error(name + ': ' + why); };
    if (m.parent !== MASTER) fail('parent ' + m.parent);
    for (const [k, v] of Object.entries(SWITCHES)) if (m.switches[k] !== v) fail('switch ' + k);
    if (m.scalars.BloodAmount !== 0 || m.scalars.CutDamage !== 0) fail('blood / cut damage');
    if (m.scalars.Opacity !== 1 || m.scalars.ActiveCamoOpacity !== 1) fail('opacity');
    for (const t of ['ColorMaskTexture', 'BlankTexture', 'CutTexture0']) if (m.textures[t] !== WHITE) fail(t);
    const c = m.vectors.Color;
    const d = m.vectors.DebuffColor;
    if (m.switches.FaceDebuff && d.a !== 0 && (d.r !== c.r || d.g !== c.g || d.b !== c.b)) fail('FaceDebuff tints the colour');
    const tex = m.textures.Texture;
    let map = null;
    if (tex !== WHITE) {
      const info = scene.textures[tex];
      if (info.filter !== 'TF_NEAREST') fail('texture filter ' + info.filter);
      map = tex.split('.').pop();
      const local = path.join(ROOT, 'extracted', ...tex.split('.')[0].split('/').slice(2)) + '.png';   // /Game/<p> -> extracted/<p>.png
      textures[map] = { url: url(local), srgb: info.srgb, nearest: true };
    }
    materials[name] = { map, color: [c.r, c.g, c.b] };
  }
}

const config = {
  glb: url(path.join(D, 'player.glb')),
  maxSize: cam.target.size[0] * 4,   // at most the x4 render of the pane
  camera: { position: point(cam.location), forward: dir(cam.forward), up: dir(cam.up), fov: cam.fov_angle,
            near: 0.01 },             // DefaultEngine.ini NearClipPlane=1 (cm)
  pivot,                              // the SpringArm's origin: camera and light turn around the vertical through it
  light: { position: point(light.location), forward: dir(light.forward),
           // PointLightComponent ComputeLightBrightness: unitless x 16 (legacy scale), per cm2; three.js wants candela per m2
           intensity: light.intensity * 16 / (100 * 100),
           color: ['r', 'g', 'b'].map((k) => srgbToLinear(light.light_color[k] / 255)),
           distance: light.attenuation_radius * 0.01, inner, outer },
  textures,
  materials,
  ...(LOCAL ? { check: { time: scene.anim.time } } : {}),
};

const require = createRequire(import.meta.url);
const esbuild = require(esbuildDir);
await esbuild.build({
  stdin: { contents: `import { register } from './live3d.js';\nregister(${JSON.stringify(KEY)}, ${JSON.stringify(config)});\n`,
           resolveDir: HERE, loader: 'js' },
  bundle: true, format: 'iife', minify: true, legalComments: 'eof',
  nodePaths: [path.join(threeDir, 'node_modules')],
  outfile: path.join(LOCAL || D, 'pane3d.js'),
});
if (LOCAL) {
  const ref = url(path.join(ROOT, 'extracted', 'Renders', 'player_pane_idle_x4.png'));
  const side = cam.target.size[0];
  fs.writeFileSync(path.join(LOCAL, 'index.html'), `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#16383d;display:flex;gap:8px">
<canvas id="c" style="width:${side}px;height:${side}px"></canvas><img id="r" src="${ref}" style="width:${side}px;height:${side}px">
<script src="pane3d.js"></script><script>
const q = new URLSearchParams(location.search);   // ?layer=basecolor&ref=<file in a/>: one shading layer beside the engine's capture of it
if (q.get('ref')) document.getElementById('r').src = 'a/' + q.get('ref');
window.AbfLive3D[${JSON.stringify(KEY)}](document.getElementById('c'), q.get('layer') ? { layer: q.get('layer') } : null);</script>`);
}
console.log(JSON.stringify(config, null, 1));
