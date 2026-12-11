// Visualizador 3D dos silos (three.js). Carregado só quando alguém abre um modelo.
import * as THREE from 'three';
import { GLTFLoader } from './lib/GLTFLoader.js';
import { OrbitControls } from './lib/OrbitControls.js';
import { MeshoptDecoder } from './lib/meshopt_decoder.module.js';

export async function criarVisor(el, url, aoProgresso) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  el.appendChild(renderer.domElement);
  const cena = new THREE.Scene();
  cena.background = new THREE.Color('#ffffff');
  cena.add(new THREE.HemisphereLight(0xffffff, 0x5a5a5a, 2.3));
  const sol = new THREE.DirectionalLight(0xffffff, 1.5); cena.add(sol);
  const cam = new THREE.PerspectiveCamera(40, 1, 0.05, 2000);
  cena.add(cam); sol.position.set(1, 2, 1.5); cam.add(sol);  // luz acompanha a câmera
  const ctl = new OrbitControls(cam, renderer.domElement);
  ctl.enableDamping = true; ctl.dampingFactor = 0.12; ctl.screenSpacePanning = true; ctl.zoomToCursor = true;

  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
    .loadAsync(url, e => aoProgresso && e.total && aoProgresso(e.loaded / e.total));
  const modelo = gltf.scene;
  const pecas = (gltf.scenes[0] && gltf.scenes[0].userData.pecas) || modelo.userData.pecas || [];
  const malhas = [];
  modelo.traverse(o => {
    if (o.isMesh) {
      o.material.flatShading = true; o.material.metalness = 0; o.material.roughness = 0.85;
      o.material.side = THREE.DoubleSide; o.material.needsUpdate = true;
      malhas.push(o);
    }
  });
  cena.add(modelo);
  modelo.updateMatrixWorld(true);
  const caixa = new THREE.Box3().setFromObject(modelo);
  const centro = caixa.getCenter(new THREE.Vector3());
  const raio = caixa.getSize(new THREE.Vector3()).length() / 2;
  cam.near = raio / 200; cam.far = raio * 40; cam.updateProjectionMatrix();
  ctl.minDistance = raio * 0.01; ctl.maxDistance = raio * 6;

  function enquadrar(alvo, dist) {
    const t = alvo ? new THREE.Vector3(...alvo) : centro;
    const vf = cam.fov * Math.PI / 180, hf = 2 * Math.atan(Math.tan(vf / 2) * cam.aspect);
    const d = dist || (alvo ? raio * 0.6 : raio * 0.7 / Math.sin(Math.min(vf, hf) / 2));
    const dir = alvo ? cam.position.clone().sub(ctl.target).normalize() : new THREE.Vector3(0.75, 0.45, 1).normalize();
    ctl.target.copy(t); cam.position.copy(t).addScaledVector(dir, d); ctl.update(); pedir();
  }

  let ouvintes = [], agendado = false, vivo = true;
  function desenhar() {
    agendado = false; if (!vivo) return;
    const mexeu = ctl.update();
    // planos de corte acompanham a distância: chegar perto não "come" pedaços do modelo
    const dist = cam.position.distanceTo(ctl.target);
    cam.near = Math.max(raio / 20000, dist / 300); cam.far = dist + raio * 6; cam.updateProjectionMatrix();
    renderer.render(cena, cam);
    ouvintes.forEach(f => f());
    if (mexeu) pedir();
  }
  function pedir() { if (!agendado) { agendado = true; requestAnimationFrame(desenhar); } }
  ctl.addEventListener('change', pedir);
  const ro = new ResizeObserver(() => {
    const w = el.clientWidth, h = el.clientHeight; if (!w || !h) return;
    const primeira = !renderer.domElement.width || renderer.domElement.width === 300;
    renderer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix();
    if (primeira) enquadrar(); else pedir();
  });
  ro.observe(el);
  if (el.clientWidth) { renderer.setSize(el.clientWidth, el.clientHeight); cam.aspect = el.clientWidth / el.clientHeight; cam.updateProjectionMatrix(); }
  enquadrar();

  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), v = new THREE.Vector3();
  return {
    pecas,
    // ponto do modelo sob o dedo/mouse
    tocar(cx, cy) {
      const r = renderer.domElement.getBoundingClientRect();
      ndc.set(((cx - r.left) / r.width) * 2 - 1, -((cy - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, cam);
      const hit = ray.intersectObjects(malhas, false)[0];
      if (!hit) return null;
      const attr = hit.object.geometry.attributes._part;
      const id = attr && hit.face ? attr.getX(hit.face.a) : -1;
      return { ponto: hit.point.toArray().map(n => +n.toFixed(3)), peca: pecas[id] || '' };
    },
    // posição na tela de pontos 3D
    projetar(pts) {
      const r = renderer.domElement;
      return pts.map(p => {
        v.set(p[0], p[1], p[2]).project(cam);
        return { x: (v.x + 1) / 2 * r.clientWidth, y: (1 - v.y) / 2 * r.clientHeight, ok: v.z < 1 && v.z > -1 };
      });
    },
    aoMudar(f) { ouvintes.push(f); pedir(); },
    enquadrar, pedir,
    // sobe a imagem (fração da altura), para o ponto focado ficar acima da ficha
    deslocar(f) {
      const w = el.clientWidth, h = el.clientHeight;
      if (f) cam.setViewOffset(w, h, 0, h * f, w, h); else cam.clearViewOffset();
      cam.updateProjectionMatrix(); pedir();
    },
    destruir() { vivo = false; ro.disconnect(); ctl.dispose(); renderer.dispose(); malhas.forEach(m => { m.geometry.dispose(); m.material.dispose(); }); renderer.domElement.remove(); },
  };
}
