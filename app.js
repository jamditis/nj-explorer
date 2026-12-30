// The viewer: one town at a time, from viewer/places.json. It draws only when something changes.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';

const $ = id => document.getElementById(id), canvas = $('canvas');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.AgXToneMapping; renderer.toneMappingExposure = 1.5;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap; renderer.shadowMap.autoUpdate = false;

const SKY = '#b9d0e4', scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(50, 1, 1, 6000);
scene.background = new THREE.Color(SKY); scene.fog = new THREE.Fog(SKY, 900, 3200);
scene.add(new THREE.HemisphereLight('#dbe8f5', '#8d8676', 1.7));
const sun = new THREE.DirectionalLight('#fff1dc', 3.2); sun.position.set(-520, 620, 480); sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096); sun.shadow.normalBias = 0.6;
Object.assign(sun.shadow.camera, { left: -820, right: 820, top: 820, bottom: -820, near: 10, far: 2200 });
scene.add(sun);

const controls = new OrbitControls(camera, canvas);
Object.assign(controls, { minDistance: 4, maxDistance: 1600, maxPolarAngle: 1.55, zoomToCursor: true }); controls.listenToKeyEvents(canvas);
let asked = 0;
const draw = () => { asked ||= requestAnimationFrame(() => { asked = 0; renderer.render(scene, camera); }); };
controls.addEventListener('change', draw);
function size() { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); draw(); }
addEventListener('resize', size); size();

/** Trees as a trunk and a crown, from the list in the model: 15 numbers for each (kind, form, crown x y z, its half sizes, foot x y z, ...). */
function trees({ rows }) {
  const n = rows.length / 15, at = new THREE.Matrix4(), group = new THREE.Group();
  const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.16, 0.26, 1, 6), new THREE.MeshStandardMaterial({ color: '#5d5043', roughness: 1 }), n);
  const crown = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), new THREE.MeshStandardMaterial({ color: '#66794a', roughness: 1, flatShading: true }), n);
  for (let i = 0; i < n; i++) {
    const [, , x, y, z, rx, ry, rz, fx, fy, fz] = rows.slice(i * 15, i * 15 + 11), h = Math.max(y - fy, 1);
    trunk.setMatrixAt(i, at.makeScale(1, h, 1).setPosition(fx, fy + h / 2, fz));
    crown.setMatrixAt(i, at.makeScale(rx * 0.85, ry * 0.8, rz * 0.85).setPosition(x, y + ry * 0.15, z));
  }
  for (const m of [trunk, crown]) { m.castShadow = true; m.receiveShadow = true; group.add(m); }
  return group;
}

function show(view, button) {
  camera.position.fromArray(view.from); controls.target.fromArray(view.at); controls.update(); draw();
  for (const b of $('views').children) b.setAttribute('aria-pressed', b === button);
}

try {
  const [place] = await (await fetch('./viewer/places.json')).json();
  $('place').textContent = place.name;
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const town = (await loader.loadAsync(`./${place.file}`, e => { $('status').textContent = `Loading ${place.name}: ${Math.min(100, Math.round(100 * e.loaded / place.bytes))}%`; })).scene;
  town.traverse(o => { if (o.isMesh) { o.castShadow = !/road|ground|walk|lawn|asphalt/i.test(o.material.name); o.receiveShadow = true; } });
  if (town.userData.treeList) town.add(trees(town.userData.treeList));
  scene.add(town); renderer.shadowMap.needsUpdate = true;
  const buttons = place.views.map(view => { const b = document.createElement('button'); b.type = 'button'; b.textContent = view.name; b.onclick = () => show(view, b); $('views').append(b); return b; });
  show(place.views[0], buttons[0]); $('status').textContent = '';
} catch (error) {
  console.error(error); $('status').textContent = 'The model did not load. Check your connection and reload the page.';
}
