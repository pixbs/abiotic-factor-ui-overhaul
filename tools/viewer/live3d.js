// Live 3D brush for design boards: redraws a scene-capture material (a 3D pane) with three.js, as the engine shades it.
// Bundled with its config by build_pane3d.mjs. register(key, config) sets window.AbfLive3D[key] = mount(canvas) -> dispose.
// The board's <canvas data-live3d="<key>"> fills the widget; like the game's render target it is square and stretched to the widget.
// cfg.check = {time, layer}: pose frozen at that time and the drawing kept readable, to compare with the engine's render (build --local);
// layer "basecolor" / "normal" draws the base colour / world normal unlit, as the engine's SCS_BaseColor / SCS_Normal capture.
// Not drawn: the engine's screen-space AO, which multiplies direct light (DeferredLightingCommon.ush AccumulateDynamicLighting,
// Shadow.SurfaceShadow = AmbientOcclusion); against a capture with the AmbientOcclusion show flag off, lighting agrees within 3 %.
// Dragging across the canvas turns the rig (camera + light) around cfg.pivot, as the game's SpringArm yaw does. The game has no drag
// (it spins the arm from a checkbox), so the angle per pixel is three.js OrbitControls': 2π per element height.
import {
  AnimationMixer, Group, MeshLambertMaterial, NearestFilter, NearestMipmapNearestFilter, NoToneMapping, PerspectiveCamera,
  RepeatWrapping, SRGBColorSpace, Scene, ShaderChunk, SpotLight, TextureLoader, Timer, Vector3, WebGLRenderer,
} from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

// Unreal's spot cone: Square(saturate((cos - CosOuter) * InvCosConeDifference)) (DynamicLightingCommon.ush SpotAttenuation);
// three.js uses smoothstep. With penumbra = 1 - inner / outer, penumbraCosine is Unreal's CosInnerCone.
const SPOT_THREE = 'return smoothstep( coneCosine, penumbraCosine, angleCosine );';
if (!ShaderChunk.lights_pars_begin.includes(SPOT_THREE)) throw new Error('live3d: three.js spot attenuation changed');
ShaderChunk.lights_pars_begin = ShaderChunk.lights_pars_begin.replace(SPOT_THREE,
  'return pow2( saturate( ( angleCosine - coneCosine ) / ( penumbraCosine - coneCosine ) ) );');

// Base colour of the material as its graph resolves for these parameters (build_pane3d.mjs checks the preconditions):
// c = Texture x Color; BaseColor = lerp(1, c, c) x c (MF_BloodOnCharacter with BloodAmount 0 gives 1, MF_FleshCuts with CutDamage 0 gives 1).
function material(m, textures, layer) {
  const mat = new MeshLambertMaterial({ map: m.map ? textures[m.map] : null });
  mat.color.setRGB(m.color[0], m.color[1], m.color[2]);   // linear, as Unreal's vector parameters
  mat.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>',
      '#include <map_fragment>\n\tdiffuseColor.rgb *= 1.0 - diffuseColor.rgb + diffuseColor.rgb * diffuseColor.rgb;');
    if (layer === 'basecolor') shader.fragmentShader = shader.fragmentShader.replace('#include <opaque_fragment>', 'gl_FragColor = vec4( diffuseColor.rgb, 1.0 );');
    if (layer === 'normal') shader.fragmentShader = shader.fragmentShader.replace('#include <opaque_fragment>',   // Unreal world axes
      'vec3 wn = inverseTransformDirection( normal, viewMatrix );\n\tgl_FragColor = vec4( wn.x, wn.z, wn.y, 1.0 );');
  };
  mat.customProgramCacheKey = () => 'abf-character-master-' + layer;
  return mat;
}

function mount(cfg, canvas) {
  let stopped = false;
  let frame = 0;
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: false, preserveDrawingBuffer: !!cfg.check });
  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = NoToneMapping;          // SCS_SceneColorHDR: linear scene colour, no tonemapper
  renderer.outputColorSpace = SRGBColorSpace;    // RTF_RGBA8_SRGB target
  const scene = new Scene();                     // no sky or ambient light: the pane is lit by its spot light alone
  const rig = new Group();                       // the SpringArm: camera and light hang on it
  rig.position.fromArray(cfg.pivot);
  scene.add(rig);
  const local = (p) => new Vector3().fromArray(p).sub(rig.position);
  const camera = new PerspectiveCamera(cfg.camera.fov, 1, cfg.camera.near, 1000);
  camera.position.copy(local(cfg.camera.position));
  camera.up.fromArray(cfg.camera.up);
  rig.add(camera);
  camera.lookAt(new Vector3().fromArray(cfg.camera.position).add(new Vector3().fromArray(cfg.camera.forward)));
  const L = cfg.light;
  const spot = new SpotLight(0xffffff, L.intensity, L.distance, L.outer, 1 - L.inner / L.outer, 2);
  spot.color.setRGB(L.color[0], L.color[1], L.color[2]);
  spot.position.copy(local(L.position));
  spot.target.position.copy(local(L.position)).add(new Vector3().fromArray(L.forward));
  rig.add(spot, spot.target);

  let drag = null;
  canvas.style.touchAction = 'none';
  canvas.style.cursor = 'grab';
  const down = (e) => {
    if (e.button !== 0) return;
    drag = { id: e.pointerId, x: e.clientX };
    canvas.setPointerCapture(e.pointerId);
    canvas.style.cursor = 'grabbing';
    e.preventDefault();
    e.stopPropagation();
  };
  const move = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    rig.rotation.y -= 2 * Math.PI * (e.clientX - drag.x) / Math.max(1, canvas.getBoundingClientRect().height);   // as seen, at any zoom
    drag.x = e.clientX;
    e.stopPropagation();
    if (cfg.check) draw();
  };
  const up = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    drag = null;
    canvas.style.cursor = 'grab';
    e.stopPropagation();
  };
  const events = { pointerdown: down, pointermove: move, pointerup: up, pointercancel: up };
  for (const [k, f] of Object.entries(events)) canvas.addEventListener(k, f);

  const loader = new TextureLoader();
  const textures = {};
  for (const [name, t] of Object.entries(cfg.textures)) {
    const tex = textures[name] = loader.load(t.url, () => cfg.check && draw());
    tex.colorSpace = t.srgb ? SRGBColorSpace : '';
    tex.flipY = false;                           // glTF UVs
    tex.wrapS = tex.wrapT = RepeatWrapping;      // TA_Wrap
    if (t.nearest) {                             // TF_Nearest: point sampling
      tex.magFilter = NearestFilter;
      tex.minFilter = NearestMipmapNearestFilter;
    }
  }
  const mats = {};
  for (const [name, m] of Object.entries(cfg.materials)) mats[name] = material(m, textures, cfg.check && cfg.check.layer);

  let mixer = null;
  const timer = new Timer();
  new GLTFLoader().load(cfg.glb, (gltf) => {
    if (stopped) return;
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      const swap = (m) => {
        if (!mats[m.name]) throw new Error('live3d: no material ' + m.name);
        return mats[m.name];
      };
      o.material = Array.isArray(o.material) ? o.material.map(swap) : swap(o.material);
      o.frustumCulled = false;                   // skinned bounds are the bind pose
    });
    scene.add(gltf.scene);
    mixer = new AnimationMixer(gltf.scene);
    for (const clip of gltf.animations) mixer.clipAction(clip).play();
    if (cfg.check) {
      mixer.setTime(cfg.check.time);
      draw();
    }
  });

  // check mode draws once per loaded file: a hidden page runs no animation frames
  const draw = () => {
    if (stopped) return;
    const r = canvas.getBoundingClientRect();
    const side = Math.max(1, Math.min(cfg.maxSize, Math.round(Math.max(r.width, r.height) * (window.devicePixelRatio || 1))));
    if (canvas.width !== side || canvas.height !== side) renderer.setSize(side, side, false);
    timer.update();
    if (mixer && !cfg.check) mixer.update(timer.getDelta());
    renderer.render(scene, camera);
  };
  const tick = () => {
    if (stopped) return;
    frame = requestAnimationFrame(tick);
    draw();
  };
  tick();
  return () => {
    stopped = true;
    cancelAnimationFrame(frame);
    for (const [k, f] of Object.entries(events)) canvas.removeEventListener(k, f);
    renderer.dispose();
    renderer.forceContextLoss();
  };
}

export function register(key, cfg) {
  window.AbfLive3D = window.AbfLive3D || {};
  window.AbfLive3D[key] = (canvas, check) => mount(check ? { ...cfg, check: { ...cfg.check, ...check } } : cfg, canvas);
}
