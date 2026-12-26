// What the 3D layouts share on top of three-base.js: a canvas the size of the kit's
// stage, a camera whose views are given in stage pixels, DOM labels that follow 3D
// points (so text stays sharp and at least 42px), and keyed state transitions.
// Everything is a pure function of t.
import { THREE, createStage } from "./three-base.js";
import { RoundedBoxGeometry } from "../vendor/RoundedBoxGeometry.js";
export { THREE };

export const W = 1000, H = 880;
const FOV = 30, DIST = H / 100 / 2 / Math.tan((FOV * Math.PI) / 360); // 100px = 1 unit at the origin

export function createWorld(host, look, { elev = 16, floorY = null, wall = null } = {}) {
  const canvas = document.createElement("canvas");
  canvas.style.cssText = `position:absolute;left:0;top:0;width:${W}px;height:${H}px`;
  const layer = document.createElement("div");
  layer.className = "l3-layer";
  host.append(canvas, layer);
  const stage = createStage(canvas, look, { width: W, height: H, fov: FOV });
  const { renderer, scene, camera, floor, key } = stage;
  key.shadow.mapSize.set(1024, 1024);
  Object.assign(key.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7 });
  key.shadow.camera.updateProjectionMatrix();

  const tilt = (elev * Math.PI) / 180;
  const aim = (yaw, target, dist) => {
    camera.position.set(Math.sin(yaw) * Math.cos(tilt), Math.sin(tilt), Math.cos(yaw) * Math.cos(tilt)).multiplyScalar(dist).add(target);
    camera.lookAt(target);
    camera.updateMatrixWorld();
  };
  const origin = new THREE.Vector3();
  aim(0, origin, DIST);
  const base = camera.clone();
  base.updateMatrixWorld();

  // The point of a plane that the resting camera shows at stage pixel (px, py).
  const ray = new THREE.Raycaster();
  const cast = (px, py, plane) => {
    ray.setFromCamera(new THREE.Vector2((px / W) * 2 - 1, 1 - (py / H) * 2), base);
    return ray.ray.intersectPlane(plane, new THREE.Vector3()) || new THREE.Vector3();
  };
  const onWall = (px, py, z = 0) => cast(px, py, new THREE.Plane(new THREE.Vector3(0, 0, 1), -z));
  const onFloor = (px, py, y = 0) => cast(px, py, new THREE.Plane(new THREE.Vector3(0, 1, 0), -y));

  if (floorY !== null) floor.position.y = floorY;
  if (wall !== null) {
    const back = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), floor.material);
    back.position.z = wall;
    back.receiveShadow = true;
    scene.add(back);
  }

  const v = new THREE.Vector3();
  const project = (point) => {
    v.copy(point).project(camera);
    return { x: ((v.x + 1) / 2) * W, y: ((1 - v.y) / 2) * H };
  };

  // A slow sway, drifting a little towards what is being talked about.
  function view(t, focus = origin, push = 0) {
    const target = new THREE.Vector3().copy(focus).multiplyScalar(0.06);
    aim(Math.sin(t * 0.45) * 0.035, target, DIST * (1 - 0.02 * push));
  }

  const colour = (c) => new THREE.Color(c);
  const mix = (a, b, u) => colour(a).lerp(colour(b), u);
  const neutral = mix(look.surface, look.ink, look.dark ? 0.22 : 0.08);
  const mat = (color, extra = {}) => new THREE.MeshStandardMaterial({ color: colour(color), roughness: 0.42, metalness: 0.08, ...extra });
  const geos = new Map();
  const cached = (k, make) => geos.get(k) || geos.set(k, make()).get(k);
  const add = (geo, material, parent = scene) => {
    const m = new THREE.Mesh(geo, material);
    m.castShadow = m.receiveShadow = true;
    parent.add(m);
    return m;
  };
  const box = (w, h, d, material, parent, r = 0.12) =>
    add(cached(`b${w},${h},${d},${r}`, () => new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2, h / 2, d / 2))), material, parent);
  const cyl = (top, bottom, h, material, parent, seg = 32) =>
    add(cached(`c${top},${bottom},${h},${seg}`, () => new THREE.CylinderGeometry(top, bottom, h, seg)), material, parent);
  const ball = (r, material, parent) => add(cached(`s${r}`, () => new THREE.SphereGeometry(r, 28, 18)), material, parent);
  const group = (parent = scene) => { const g = new THREE.Group(); parent.add(g); return g; };
  // A round pipe along a curve. draw(u) shows its first u; at(u) is a point on it.
  function pipe(curve, radius, material, parent = scene) {
    const geo = new THREE.TubeGeometry(curve, 40, radius, 10, false);
    const mesh = add(geo, material, parent);
    return { mesh, curve, draw: (u) => { mesh.visible = u > 0; geo.setDrawRange(0, Math.round(40 * Math.min(1, u)) * 60); }, at: (u) => curve.getPoint(Math.min(1, Math.max(0, u))) };
  }

  // A text label; place(el, point) keeps it on a 3D point.
  function label(cls, text, width, height) {
    const el = document.createElement("div");
    el.className = `l3 ${cls}`;
    el.style.width = `${width}px`;
    el.style.height = `${height}px`;
    el.innerHTML = "<span></span>";
    layer.append(el);
    say(el, text);
    return el;
  }
  // New text is measured again, so it shrinks to fit (never below 42px) and only then wraps.
  function say(el, text) {
    if (el.__t === String(text ?? "")) return;
    el.__t = String(text ?? "");
    const span = el.firstChild;
    span.textContent = el.__t;
    span.style.cssText = "";
    Kit.fit(span, 42);
  }
  function place(el, point, { dx = 0, dy = 0, opacity = 1, scale = 1 } = {}) {
    const p = project(point);
    el.style.left = `${p.x + dx}px`;
    el.style.top = `${p.y + dy}px`;
    el.style.opacity = opacity;
    el.style.transform = `translate(-50%, -50%) scale(${scale})`;
  }
  // A label that stays where it is on the stage.
  function pin(el, x, y, opacity = 1) {
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
    el.style.opacity = opacity;
    el.style.transform = "translate(-50%, -50%)";
  }

  return { ...stage, renderer, layer, onWall, onFloor, project, view, colour, mix, neutral, mat, add, box, cyl, ball, group, pipe, label, say, place, pin };
}

// snaps[0] is the opening state, snaps[i + 1] the state after step i; each is a Map
// id -> {x, y, ...}. Returns what to draw at t: for every id its old and new entry and
// how far the change has got. An entry's `delay` staggers it.
export function between(snaps, cues, t, dur = 0.55) {
  let k = -1;
  cues.forEach((c, i) => { if (t >= c) k = i; });
  const now = snaps[k + 1], was = k < 0 ? now : snaps[k];
  return [...new Set([...was.keys(), ...now.keys()])].map((id) => {
    const a = was.get(id) || null, b = now.get(id) || null;
    const u = k < 0 ? 1 : Kit.ease(Kit.prog(t, cues[k] + ((b || a).delay || 0), dur));
    return { id, a, b, u, step: k };
  });
}
// The position between two entries: newcomers drop in, leavers rise away, movers hop.
export function glide({ a, b, u }, { drop = 2.2, hop = 0.35 } = {}) {
  if (!a) return { x: b.x, y: b.y + (1 - u) * drop, z: b.z || 0, s: Math.min(1, u * 1.6) };
  if (!b) return { x: a.x, y: a.y + u * drop, z: a.z || 0, s: 1 - u };
  const moved = Math.abs(a.x - b.x) + Math.abs(a.y - b.y) > 0.05;
  return { x: Kit.lerp(a.x, b.x, u), y: Kit.lerp(a.y, b.y, u), z: Kit.lerp(a.z || 0, b.z || 0, u) + (moved ? Math.sin(Math.PI * u) * hop * 2 : 0), s: 1 };
}
