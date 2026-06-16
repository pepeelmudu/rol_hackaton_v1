// Avatar 3D del Master, en una ventanita de la UI de juego.
// Carga el modelo optimizado (meshopt) + texturas comprimidas y mueve la boca
// con la amplitud del audio que el servidor envía por WebSocket (evento 'amp').
// Escrito para rol_hackaton_v1 (reaprovecha el enfoque de face.js de v3).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';

const canvas = document.getElementById('avatar');
if (canvas) initAvatar(canvas);

function initAvatar(canvas){
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  let lastW = 0, lastH = 0;
  function ensureSize(){
    const r = canvas.getBoundingClientRect();
    const w = r.width | 0, h = r.height | 0;
    if (w && h && (w !== lastW || h !== lastH)){   // re-dimensiona cuando el panel pasa de oculto a visible
      lastW = w; lastH = h;
      renderer.setSize(w, h, false);
      camera.aspect = w / h; camera.updateProjectionMatrix();
    }
  }

  const scene  = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.set(0, 0, 2.3);

  // Luces (sin HDR: suficiente para que el rostro se vea con relieve)
  scene.add(new THREE.AmbientLight(0x335544, 1.1));
  const key = new THREE.DirectionalLight(0x9affc8, 1.4); key.position.set(1, 1.2, 2); scene.add(key);
  const rim = new THREE.DirectionalLight(0x1fe07a, 0.9); rim.position.set(-1.5, 0.5, -1); scene.add(rim);

  let morphMeshes = [], headMesh = null, modelRoot = null;
  const current = {};                    // valores actuales (lerp)
  const target  = { jawOpen:0, mouthFunnel:0 };  // objetivo de boca
  let speaking = false, lastAmpAt = 0;
  let nextBlink = 1500, blink = 0, td = null;

  const loader = new GLTFLoader();
  loader.setMeshoptDecoder(MeshoptDecoder);
  const texLoader = new THREE.TextureLoader();
  const tex = (p, cs=THREE.SRGBColorSpace) => { const t = texLoader.load(p); t.colorSpace = cs; t.flipY = false; return t; };

  loader.load('models/52shapes_v1_meshopt.glb', (gltf) => {
    const headMat = new THREE.MeshStandardMaterial({
      map: tex('models/textures_comp/albedo_comp.jpg'),
      normalMap: tex('models/textures_comp/normal_comp.jpg', THREE.LinearSRGBColorSpace),
      aoMap: tex('models/textures_comp/cavity_comp.jpg', THREE.LinearSRGBColorSpace),
      metalness: 0.0, roughness: 0.62, envMapIntensity: 1.0,
    });
    const black = new THREE.MeshStandardMaterial({ color: 0x000000, roughness: 0.2 });

    gltf.scene.traverse(o => {
      if (!o.isMesh) return;
      const n = o.name;
      o.material = (n==='teeth_ORIGINAL' || n==='eyeLeft_ORIGINAL' || n==='eyeRight_ORIGINAL') ? black.clone() : headMat.clone();
      if (o.morphTargetDictionary && Object.keys(o.morphTargetDictionary).length){
        morphMeshes.push(o);
        if (n==='head_lod0_ORIGINAL') headMesh = o;
      }
    });

    const box = new THREE.Box3().setFromObject(gltf.scene);
    const c = box.getCenter(new THREE.Vector3());
    const s = 3.8 / box.getSize(new THREE.Vector3()).length();   // más grande
    gltf.scene.scale.setScalar(s);
    gltf.scene.position.set(-c.x*s, -c.y*s - 0.42, -c.z*s);        // un poco más abajo
    scene.add(gltf.scene); modelRoot = gltf.scene;
    console.log('[AVATAR] modelo cargado, mallas con morphs:', morphMeshes.length);
  }, undefined, err => console.error('[AVATAR] load error', err));

  function applyMorph(key, val){
    for (const m of morphMeshes){ const i = m.morphTargetDictionary[key]; if (i!==undefined) m.morphTargetInfluences[i] = val; }
  }

  let last = performance.now();
  function loop(now){
    const dt = Math.min(0.05, (now-last)/1000); last = now;
    requestAnimationFrame(loop);
    ensureSize();
    if (!modelRoot){ renderer.render(scene, camera); return; }

    // boca: amplitud REAL del audio que suena en el navegador (sincronía perfecta)
    const an = window.__pcmAnalyser;
    if (an){
      if (!td || td.length !== an.fftSize) td = new Uint8Array(an.fftSize);
      an.getByteTimeDomainData(td);
      let s = 0; for (let i=0;i<td.length;i++){ const x=(td[i]-128)/128; s += x*x; }
      const rms = Math.sqrt(s/td.length);
      target.jawOpen = Math.min(0.9, rms * 3.6);
      target.mouthFunnel = Math.min(0.4, rms * 1.4);
    } else { target.jawOpen = 0; target.mouthFunnel = 0; }
    for (const k of ['jawOpen','mouthFunnel']){
      current[k] = (current[k]||0) + ((target[k]||0) - (current[k]||0)) * 0.5;
      applyMorph(k, current[k]);
    }
    // parpadeo sutil
    nextBlink -= dt*1000;
    if (nextBlink <= 0){ blink = 1; nextBlink = 2500 + Math.random()*3500; }
    blink += (0 - blink) * 0.30;
    applyMorph('eyeBlinkLeft', blink); applyMorph('eyeBlinkRight', blink);
    // leve balanceo
    modelRoot.rotation.y = Math.sin(now/2600) * 0.06;

    renderer.render(scene, camera);
  }
  requestAnimationFrame(loop);
  addEventListener('resize', ensureSize);

  // API pública para el WebSocket de juego
  window.AVATAR = {
    setAmplitude(v){
      lastAmpAt = performance.now();
      target.jawOpen = Math.min(0.9, Math.max(0, v * 4.2));
      target.mouthFunnel = Math.min(0.4, v * 1.5);
    },
    setSpeaking(b){ speaking = b; if (!b){ target.jawOpen = 0; target.mouthFunnel = 0; } },
  };
}
