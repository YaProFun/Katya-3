/* 3D-голова Кати: модель Humanoit (Epic MetaHuman-шаблон) в three.js, кадр переносится на 2D-холст облика.
   Сборка: npx esbuild ui/assets/head3d.src.mjs --bundle --format=iife --global-name=Katya3Head3D --minify --target=es2020 --outfile=ui/assets/head3d.js
   Модель (locally, не в git): ui/assets/head3d/model.glb (51 мимический шейп ARKit, 52 кости Mixamo). */
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const FOV = 24;
// Середина лица в метрах модели (глаза y≈1.584, рот y≈1.505) и высота видимой области.
const FACE = { x: 0, y: 1.572, z: 0.085, span: 0.285 };
const DIST = FACE.span / (2 * Math.tan(FOV * Math.PI / 360));

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const smooth = (cur, goal, k) => cur + (goal - cur) * k;

export class Head3D {
  constructor(url) {
    this.url = url;
    this.state = 'loading';      // loading | ready | failed
    this.err = '';
    this.canvas = document.createElement('canvas');
    this.canvas.width = 512; this.canvas.height = 512;
    this._size = 0;
    this._v = { q: new THREE.Quaternion(), e: new THREE.Euler() };
    this._load();
  }

  _load() {
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: 'default' });
    } catch (e) { this.state = 'failed'; this.err = 'webgl: ' + (e && e.message || e); return; }
    renderer.setPixelRatio(1);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.setClearColor(0x000000, 0);
    this.renderer = renderer;
    this.scene = new THREE.Scene();
    const cam = this.camera = new THREE.PerspectiveCamera(FOV, 1, 0.05, 12);
    cam.position.set(FACE.x, FACE.y, FACE.z + DIST);
    cam.lookAt(FACE.x, FACE.y, FACE.z);
    try {
      const pmrem = new THREE.PMREMGenerator(renderer);
      this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
      pmrem.dispose();
    } catch (e) { /* без окружения — хватит простого света */ }
    const key = new THREE.DirectionalLight(0xfff4e8, 1.6); key.position.set(0.55, 1.9, 1.1); this.scene.add(key);
    const fill = new THREE.DirectionalLight(0xdfe8ff, 0.7); fill.position.set(-0.8, 1.5, 0.9); this.scene.add(fill);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x40404c, 0.55));
    new GLTFLoader().load(this.url, (gltf) => this._ready(gltf), undefined, (e) => { this.state = 'failed'; this.err = 'gltf: ' + (e && (e.message || e.type) || e); });
  }

  _ready(gltf) {
    const root = gltf.scene;
    root.traverse((o) => {
      if (o.isMesh) {
        o.frustumCulled = false;
        // прозрачным волосам/ресницам — чтобы не мерцали от порядка сортировки
        if (o.material && o.material.alphaMode === 'BLEND') o.material.depthWrite = false;
      }
    });
    this.root = root;
    this.scene.add(root);
    this.morph = {};
    const add = (name, mesh, idx) => { (this.morph[name] || (this.morph[name] = [])).push([mesh, idx]); };
    root.traverse((o) => {
      if (o.isMesh && o.morphTargetDictionary && o.morphTargetInfluences) {
        for (const [n, i] of Object.entries(o.morphTargetDictionary)) add(n, o, i);
      }
    });
    this.head = root.getObjectByName('mixamorigHead') || null;
    this.neck = root.getObjectByName('mixamorigNeck') || null;
    if (this.head) this.headBase = this.head.quaternion.clone();
    if (this.neck) this.neckBase = this.neck.quaternion.clone();
    this.state = 'ready';
  }

  /* Значение морфа 0..1 (если такого морфа нет — молча ничего). */
  set(name, v) {
    const list = this.morph[name];
    if (!list) return;
    const x = v <= 0 ? 0 : v >= 1 ? 1 : v;
    for (const [mesh, idx] of list) mesh.morphTargetInfluences[idx] = x;
  }

  /* Один кадр: анимация лица по тем же входам, что и 2D-живое лицо (см. liveFace в entities.js),
     затем рендер в свой WebGL-холст размером size×size. Возвращает холст. */
  frame(e, size) {
    size = Math.max(64, Math.min(1024, Math.round(size)));
    if (this._size !== size) { this._size = size; this.canvas.width = size; this.canvas.height = size; this.renderer.setSize(size, size, false); }
    this.renderer.setViewport(0, 0, size, size);
    const now = performance.now(), dt = Math.min(0.1, e._dt || 0.016);
    const A = e._h3 || (e._h3 = {
      ex: 0, ey: 0, tx: 0, ty: 0, rx: 0, ry: 0, nextEye: now + 1500, blinkTill: 0, nextBlink: now + 2500 + Math.random() * 2500,
      smile: 0, smileTill: 0, big: false, open: 0, nextMouth: 0, vowel: 0, wasSpeaking: false, heard: 0, nod: 0, nodV: 0,
    });
    const speaking = e.state === 'speaking', thinking = e.state === 'thinking', listening = e.state === 'listening';
    // --- взгляд: как в 2D-лице ---
    const gk = e.lookGain == null ? 1 : e.lookGain;
    const vx = (e._lx || 0) * 0.55 * gk, vy = (e._ly || 0) * 0.55 * gk;
    if (speaking || listening) { A.tx = vx; A.ty = vy; }
    else if (thinking) { A.tx = 0.55; A.ty = -0.35; }
    else if (e._looking && now <= A.nextEye) { A.tx = vx + A.rx * 0.35; A.ty = vy + A.ry * 0.35; }
    else if (now > A.nextEye) {
      A.rx = (Math.random() * 2 - 0.5) * 1.1; A.ry = (Math.random() * 2 - 0.5) * 0.6;
      A.tx = vx + A.rx * (e._looking ? 0.35 : 0.8); A.ty = vy + A.ry * (e._looking ? 0.35 : 0.8);
      A.nextEye = now + (Math.random() > 0.8 ? 500 : 3000 + Math.random() * 2000);
    }
    const ease = Math.min(1, dt * 8);
    A.ex = smooth(A.ex, A.tx, ease); A.ey = smooth(A.ey, A.ty, ease);
    // --- моргание ---
    let blink = 0;
    if (now > A.nextBlink) { A.blinkTill = now + 120; A.nextBlink = now + 3200 + Math.random() * 3500; }
    if (now <= A.blinkTill) { const k = (A.blinkTill - now) / 120; blink = Math.sin(Math.PI * clamp(k, 0, 1)); }
    // --- тон ответа и улыбка ---
    const TN = (typeof window !== 'undefined' && window.KATYA3_TONE) || null, tnFresh = !!TN && Date.now() - TN.at < 30000;
    const tnWarm = tnFresh && /^(joy|playful|surprise)$/.test(TN.tone), tnSoft = tnFresh && /^(sympathy|calm)$/.test(TN.tone);
    if (speaking || listening) { /* взгляд уже задан */ }
    else if (now > A.nextEye && !A.smileTill && !tnSoft && Math.random() < 0.22) { A.smileTill = now + 2000 + Math.random() * 2000; A.big = Math.random() < 0.15; }
    // --- рот: открыт, пока идёт звук; сила — по громкости кадра ---
    const level = clamp(e.level || 0, 0, 1);
    const voiceNow = speaking && (typeof e.sounding === 'function' ? e.sounding(now) : true);
    let open = 0;
    if (voiceNow) {
      if (now > A.nextMouth) {
        // слог: случайная «гласная» меняет форму губ (округлены/растянуты) для живости
        A.vowel = Math.random();
        A.nextMouth = now + 90 + Math.random() * 70;
      }
      open = 0.12 + 0.78 * level + 0.1 * (A.vowel - 0.5);
    }
    if (!speaking && A.wasSpeaking) {
      const n = tnWarm ? 1 : (tnSoft ? 0 : (Math.random() < 0.45 ? 1 : 0));
      if (n) { A.smileTill = now + (tnWarm ? 3000 : 1500); A.big = Math.random() < 0.2; }
    }
    A.wasSpeaking = speaking;
    if (A.smileTill && now > A.smileTill) { A.smileTill = 0; A.big = false; }
    A.open = smooth(A.open, open, Math.min(1, dt * (e.lipsync ? 18 : 11)));
    const talking = A.open > 0.04;
    const smileGoal = !talking && A.smileTill && (e.state === 'idle' || listening) ? (A.big ? 1 : 0.72) : 0;
    A.smile = smooth(A.smile, smileGoal, Math.min(1, dt * (smileGoal > A.smile ? 9 : 4)));
    // --- движения головы: лёгкий наклон к зрителю и кивок в такт речи ---
    const tsec = now / 1000;
    const yaw = A.ex * 0.16 + Math.sin(tsec * 0.35) * 0.012;              // вправо-влево
    const pitch = -A.ey * 0.10 + Math.sin(tsec * 0.5) * 0.008;            // вверх-вниз
    const roll = Math.sin(tsec * 0.27 + 1.3) * 0.012 + A.ex * 0.02;
    if (this.head) {
      const q = this._v.q.setFromEuler(this._v.e.set(pitch, yaw, -roll, 'XYZ'));
      this.head.quaternion.copy(this.headBase).multiply(q);
    }
    if (this.neck) {
      const q2 = this._v.q.setFromEuler(this._v.e.set(pitch * 0.3, yaw * 0.35, 0, 'XYZ'));
      this.neck.quaternion.copy(this.neckBase).multiply(q2);
    }
    // --- морфы лица (ARKit) ---
    const ex = clamp(A.ex, -1, 1), ey = clamp(A.ey, -1, 1);
    const lb = blink, yb = 1 - blink;                                     // при моргании веки закрыты
    this.set('eyeBlinkLeft', lb); this.set('eyeBlinkRight', lb);
    // небольшой поворот глаз в сторону взгляда (по 0.35 — дальше ведут веки и голова)
    const gx = ex * 0.42, gy = ey * 0.35;
    this.set('eyeLookOutLeft', Math.max(0, -gx) * yb); this.set('eyeLookInLeft', Math.max(0, gx) * yb);
    this.set('eyeLookInRight', Math.max(0, -gx) * yb); this.set('eyeLookOutRight', Math.max(0, gx) * yb);
    this.set('eyeLookDownLeft', Math.max(0, gy) * yb); this.set('eyeLookDownRight', Math.max(0, gy) * yb);
    this.set('eyeLookUpLeft', Math.max(0, -gy) * yb); this.set('eyeLookUpRight', Math.max(0, -gy) * yb);
    // рот: открытие челюсти; «гласные» — лёгкое округление/растяжение губ
    const jaw = clamp(A.open, 0, 1);
    this.set('jawOpen', jaw * 0.92);
    this.set('mouthFunnel', jaw * Math.max(0, 0.5 - A.vowel) * 0.7);
    this.set('mouthPucker', jaw * Math.max(0, 0.25 - A.vowel) * 0.8);
    this.set('mouthClose', 0);
    this.set('mouthLowerDownLeft', jaw * 0.25 * A.vowel); this.set('mouthLowerDownRight', jaw * 0.25 * A.vowel);
    this.set('mouthRollLower', jaw * 0.15 * (1 - A.vowel));
    // улыбка
    this.set('mouthSmileLeft', A.smile * 0.75); this.set('mouthSmileRight', A.smile * 0.75);
    this.set('mouthDimpleLeft', A.smile * 0.3); this.set('mouthDimpleRight', A.smile * 0.3);
    this.set('cheekSquintLeft', A.smile * 0.35); this.set('cheekSquintRight', A.smile * 0.35);
    // брови: в раздумье чуть сведены, при удивлении приподняты
    const thinkK = thinking ? 1 : 0, surprise = tnFresh && TN.tone === 'surprise' ? 1 : 0;
    A._think = smooth(A._think || 0, thinkK, Math.min(1, dt * 5));
    this.set('browInnerUp', A._think * 0.35 + surprise * 0.5);
    this.set('browDownLeft', A._think * 0.25); this.set('browDownRight', A._think * 0.25);
    this.set('browOuterUpLeft', surprise * 0.4); this.set('browOuterUpRight', surprise * 0.4);
    this.renderer.render(this.scene, this.camera);
    return this.canvas;
  }
}

const LIST = new Map();
/* Один экземпляр на модель (общий для всех обликов), чтобы не грузить GLB дважды. */
export function shared(url) {
  let h = LIST.get(url);
  if (!h) { h = new Head3D(url); LIST.set(url, h); }
  return h;
}
export function supported() {
  try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); } catch (e) { return false; }
}
