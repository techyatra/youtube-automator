// The base of the 3D layouts: renderer, camera, lights and soft shadows, coloured by the look.
import * as THREE from "../vendor/three.module.min.js";
export { THREE };

export function createStage(canvas, look, { width = 1080, height = 1920, fov = 38 } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(fov, width / height, 0.1, 200);
  const light = !look.dark;
  scene.add(new THREE.HemisphereLight(0xdfe8ff, new THREE.Color(look.ground), light ? 1.4 : 0.9));
  const key = new THREE.DirectionalLight(0xfff1dd, light ? 2.0 : 2.6);
  key.position.set(4, 13, 9);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.radius = 6;
  key.shadow.bias = -0.0004;
  Object.assign(key.shadow.camera, { left: -8, right: 8, top: 8, bottom: -8, near: 1, far: 40 });
  scene.add(key);
  const rim = new THREE.DirectionalLight(new THREE.Color(look.rim), light ? 0.4 : 1.2);
  rim.position.set(-6, 6, -8);
  scene.add(rim);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.ShadowMaterial({ opacity: light ? 0.18 : 0.45 }));
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  return { renderer, scene, camera, floor, key, render: () => renderer.render(scene, camera) };
}
