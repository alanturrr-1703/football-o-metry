import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { buildBowl, buildFacade, buildPitch, buildRoof, buildSky, buildSurroundings, materials } from "./stadium/build.js";
import { clamp01, ease } from "./stadium/geometry.js";
import { PITCH_LENGTH, PITCH_WIDTH, boardTexture, drawBoard, labelSprite } from "./stadium/textures.js";

// StatsBomb's 120 x 80 grid, with the team attacking +x.
const toX = (x) => (x / 120) * PITCH_LENGTH - PITCH_LENGTH / 2;
const toZ = (y) => (y / 80) * PITCH_WIDTH - PITCH_WIDTH / 2;

export const VIEWS = {
  broadcast: { label: "Main stand", position: [0, 43, 71], target: [0, 2, -8] },
  goal: { label: "Behind goal", position: [-89, 43, 0], target: [14, 2, 0] },
  pitchside: { label: "Pitchside", position: [-8, 1.8, 37], target: [12, 9, -40] },
  tactical: { label: "Overhead", position: [0, 210, 0.1], target: [0, 0, 0] },
  aerial: { label: "Aerial", position: [230, 170, 270], target: [0, 12, 0] },
};

export const TIMES = {
  day: {
    top: 0x8fbde6, horizon: 0xeef3f7, sun: 0xfff3df, sunIntensity: 2.6, sunDir: [-0.45, 0.85, 0.4],
    hemi: 0.85, exposure: 1.0, led: 0, floods: 0, stars: 0, windows: 0, glow: 0.25, fog: 0xe9eef2,
  },
  dusk: {
    top: 0x31507e, horizon: 0xf2b183, sun: 0xffa868, sunIntensity: 1.5, sunDir: [-0.95, 0.16, 0.32],
    hemi: 0.42, exposure: 1.05, led: 0.75, floods: 0.8, stars: 0.25, windows: 0.6, glow: 0.9, fog: 0xd9b9a2,
  },
  night: {
    top: 0x07122a, horizon: 0x1f3456, sun: 0x9db4ff, sunIntensity: 0.22, sunDir: [0.35, 0.75, -0.5],
    hemi: 0.16, exposure: 1.1, led: 1.25, floods: 1.6, stars: 1, windows: 1, glow: 0.05, fog: 0x15243d,
  },
};

const ROOF_SECONDS = 11;
const PITCH_SECONDS = 14;

/**
 * The Estadio Santiago Bernabéu, built procedurally: four-tier bowl with every
 * seat, steel louvre façade, corner ramp towers, fixed roof with two sliding
 * halves of five cushions each, a 360° video ring, and a pitch in six trays that
 * retracts into the greenhouse below. The selected player's touches sit on the turf.
 */
export default function Stadium({
  grid, points, average, positions, view = "broadcast", roofClosed = false, pitchStored = false,
  time = "day", tour = false, board = [], onStatus,
}) {
  const mount = useRef(null);
  const api = useRef(null);
  const statusRef = useRef(onStatus);
  useEffect(() => { statusRef.current = onStatus; }, [onStatus]);

  useEffect(() => {
    const host = mount.current;
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0xe9eef2, 520, 1900);
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = 0.6;

    const hemi = new THREE.HemisphereLight(0xeaf2fb, 0xd8cfbf, 0.85);
    scene.add(hemi);
    const sun = new THREE.DirectionalLight(0xfff3df, 2.6);
    sun.castShadow = true;
    sun.shadow.mapSize.set(4096, 4096);
    Object.assign(sun.shadow.camera, { left: -190, right: 190, top: 190, bottom: -190, near: 10, far: 900 });
    sun.shadow.bias = -0.0004;
    sun.shadow.normalBias = 0.6;
    scene.add(sun, sun.target);
    const floods = [[-48, 1], [48, 1], [-48, -1], [48, -1]].map(([x, zs]) => {
      const light = new THREE.SpotLight(0xf4f7ff, 0, 150, 0.62, 0.55, 0);
      light.position.set(x, 64, zs * 46);
      light.target.position.set(x * 0.2, 0, -zs * 6);
      scene.add(light, light.target);
      return light;
    });

    const m = materials();
    const sky = buildSky(scene);
    const bowl = buildBowl(scene, m);
    const facade = buildFacade(scene, m, bowl.top + 9.5);
    const roof = buildRoof(scene, m, bowl.top);
    const pitch = buildPitch(scene, m);
    const city = buildSurroundings(scene);

    const boardMap = boardTexture();
    drawBoard(boardMap, []);
    const boardMaterial = new THREE.MeshStandardMaterial({
      color: 0x0a1628, emissive: 0xffffff, emissiveMap: boardMap, emissiveIntensity: 0.9, roughness: 0.4, side: THREE.DoubleSide,
    });
    scene.add(new THREE.Mesh(roof.boardGeometry, boardMaterial));

    // Data layer on the turf.
    const heatCanvas = document.createElement("canvas");
    heatCanvas.width = 600;
    heatCanvas.height = 400;
    const heatTexture = new THREE.CanvasTexture(heatCanvas);
    heatTexture.colorSpace = THREE.SRGBColorSpace;
    const heat = new THREE.Mesh(
      new THREE.PlaneGeometry(PITCH_LENGTH, PITCH_WIDTH).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ map: heatTexture, transparent: true, depthWrite: false }),
    );
    heat.position.y = 0.04;
    heat.renderOrder = 2;
    const overlay = new THREE.Group();
    const dataLayer = new THREE.Group();
    dataLayer.add(heat, overlay);
    scene.add(dataLayer);

    const camera = new THREE.PerspectiveCamera(50, 1, 0.5, 6000);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.minDistance = 4;
    controls.maxDistance = 1100;
    controls.maxPolarAngle = Math.PI * 0.495;
    controls.autoRotateSpeed = 0.45;
    const start = VIEWS.aerial;
    camera.position.set(start.position[0] * 2.1, start.position[1] * 2.2, start.position[2] * 2.1);
    controls.target.set(...start.target);

    const resize = () => {
      const { clientWidth, clientHeight } = host;
      renderer.setSize(clientWidth, clientHeight, false);
      camera.aspect = clientWidth / Math.max(1, clientHeight);
      camera.updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(host);
    resize();
    let onScreen = true;
    const visibility = new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; });
    visibility.observe(host);

    // Animated state.
    const state = {
      roof: 0, roofTarget: 0, pitch: 0, pitchTarget: 0,
      light: {}, lightTarget: TIMES.day,
      flight: null, reportAt: 0, last: { roof: -1, pitch: -1 },
    };
    const colorKeys = ["top", "horizon", "sun", "fog"];
    for (const [key, value] of Object.entries(TIMES.day)) {
      state.light[key] = colorKeys.includes(key) ? new THREE.Color(value)
        : Array.isArray(value) ? new THREE.Vector3(...value) : value;
    }
    const scratchColor = new THREE.Color();
    const scratchVector = new THREE.Vector3();

    const flyTo = (preset, seconds) => {
      state.flight = {
        fromPos: camera.position.clone(), fromTarget: controls.target.clone(),
        toPos: new THREE.Vector3(...preset.position), toTarget: new THREE.Vector3(...preset.target),
        t: 0, seconds: reduceMotion ? 0.001 : seconds,
      };
    };

    const applyLight = (dt) => {
      const k = reduceMotion ? 1 : 1 - Math.exp(-dt * 1.6);
      const L = state.light;
      for (const [key, value] of Object.entries(state.lightTarget)) {
        if (colorKeys.includes(key)) L[key].lerp(scratchColor.set(value), k);
        else if (Array.isArray(value)) L[key].lerp(scratchVector.set(...value), k);
        else L[key] += (value - L[key]) * k;
      }
      sky.uniforms.top.value.copy(L.top);
      sky.uniforms.horizon.value.copy(L.horizon);
      sky.uniforms.sunColor.value.copy(L.sun);
      sky.uniforms.sunDir.value.copy(L.sunDir).normalize();
      sky.uniforms.glow.value = L.glow;
      sky.starMaterial.opacity = L.stars;
      scene.fog.color.copy(L.fog);
      sun.color.copy(L.sun);
      sun.intensity = L.sunIntensity;
      sun.position.copy(L.sunDir).normalize().multiplyScalar(420);
      hemi.intensity = L.hemi;
      renderer.toneMappingExposure = L.exposure;
      scene.environmentIntensity = 0.04 + L.hemi * 0.7;
      facade.skin.emissiveIntensity = L.led;
      bowl.glass.emissiveIntensity = L.windows * 0.9;
      roof.lampMaterial.emissiveIntensity = 0.2 + L.floods * 2.2;
      roof.cushionMaterial.emissiveIntensity = L.floods * 0.12;
      city.blockMaterial.emissiveIntensity = L.windows * 0.8;
      floods.forEach((light) => { light.intensity = L.floods * 4; });
    };

    const applyRoof = () => {
      roof.cushions.forEach((c) => {
        const lead = 4 - c.index;
        const t = ease(clamp01(state.roof * 1.36 - lead * 0.09));
        c.group.position.set(c.openX + (c.closedX - c.openX) * t, c.openY + (c.closedY - c.openY) * t, 0);
      });
    };

    const applyPitch = () => {
      const q = state.pitch;
      pitch.trays.forEach((tray) => {
        const order = 5 - tray.index;
        const local = clamp01((q - order * 0.12) / 0.4);
        const finalY = -12.6 + order * 1.3;
        const drop = ease(clamp01(local * 2));
        const slide = ease(clamp01(local * 2 - 1));
        tray.group.position.set(tray.homeX + (50 - tray.homeX) * slide, finalY * drop, 0);
      });
      pitch.grow.emissiveIntensity = q * 2.2;
      pitch.growLight.intensity = q * 260;
      dataLayer.visible = q < 0.002;
    };

    let frame = 0;
    let elapsed = 0;
    let lastTime = performance.now();
    const tick = () => {
      frame = requestAnimationFrame(tick);
      const now = performance.now();
      const dt = Math.min((now - lastTime) / 1000, 0.1);
      lastTime = now;
      if (!onScreen) return;
      elapsed += dt;

      if (state.flight) {
        const f = state.flight;
        f.t = Math.min(1, f.t + dt / f.seconds);
        const e = ease(f.t);
        camera.position.lerpVectors(f.fromPos, f.toPos, e);
        controls.target.lerpVectors(f.fromTarget, f.toTarget, e);
        if (f.t >= 1) state.flight = null;
      }
      if (reduceMotion) {
        state.roof = state.roofTarget;
        state.pitch = state.pitchTarget;
      }
      const roofGap = state.roofTarget - state.roof;
      state.roof += Math.sign(roofGap) * Math.min(dt / ROOF_SECONDS, Math.abs(roofGap));
      const pitchGap = state.pitchTarget - state.pitch;
      state.pitch += Math.sign(pitchGap) * Math.min(dt / PITCH_SECONDS, Math.abs(pitchGap));
      applyRoof();
      applyPitch();
      applyLight(dt);

      if (!reduceMotion) {
        boardMap.offset.x = (elapsed * 0.018) % 1;
        pitch.boards.offset.x = (elapsed * 0.05) % 1;
        bowl.ribbonTexture.offset.x = (-elapsed * 0.03) % 1;
        facade.led.offset.x = (elapsed * 0.02) % 1;
        facade.led.offset.y = (elapsed * 0.01) % 1;
        city.moveTraffic(dt);
        pitch.flags.forEach((flag, i) => { flag.rotation.y = Math.sin(elapsed * 2.4 + i) * 0.35; });
      }

      if (elapsed > state.reportAt) {
        state.reportAt = elapsed + 0.15;
        const { roof: r, pitch: p } = state;
        if (Math.abs(r - state.last.roof) > 0.004 || Math.abs(p - state.last.pitch) > 0.004) {
          state.last = { roof: r, pitch: p };
          statusRef.current?.({ roof: r, pitch: p, seats: bowl.seatCount });
        }
      }
      controls.update();
      renderer.render(scene, camera);
    };
    tick();

    api.current = {
      camera, controls, heatCanvas, heatTexture, overlay, boardMap, state, flyTo, flownOnce: false,
      setTime: (key) => { state.lightTarget = TIMES[key] ?? TIMES.day; },
    };

    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      visibility.disconnect();
      controls.dispose();
      const textures = new Set();
      scene.traverse((object) => {
        object.geometry?.dispose();
        const list = Array.isArray(object.material) ? object.material : [object.material];
        list.forEach((material) => {
          if (!material) return;
          for (const value of Object.values(material)) if (value?.isTexture) textures.add(value);
          material.dispose();
        });
      });
      textures.forEach((value) => value.dispose());
      pmrem.dispose();
      renderer.dispose();
      host.removeChild(renderer.domElement);
      api.current = null;
    };
  }, []);

  useEffect(() => {
    const first = !api.current.flownOnce;
    api.current.flownOnce = true;
    api.current.flyTo(VIEWS[view] ?? VIEWS.broadcast, first ? 5.5 : 2.2);
  }, [view]);

  useEffect(() => { api.current.controls.autoRotate = tour; }, [tour]);
  useEffect(() => { api.current.state.roofTarget = roofClosed ? 1 : 0; }, [roofClosed]);
  useEffect(() => { api.current.state.pitchTarget = pitchStored ? 1 : 0; }, [pitchStored]);
  useEffect(() => { api.current.setTime(time); }, [time]);

  const boardKey = board.join("|");
  useEffect(() => {
    drawBoard(api.current.boardMap, boardKey ? boardKey.split("|") : []);
  }, [boardKey]);

  useEffect(() => {
    const { heatCanvas, heatTexture } = api.current;
    const ctx = heatCanvas.getContext("2d");
    ctx.clearRect(0, 0, heatCanvas.width, heatCanvas.height);
    const max = grid?.length ? Math.max(...grid) : 0;
    if (max) {
      const small = document.createElement("canvas");
      small.width = 12;
      small.height = 8;
      const sctx = small.getContext("2d");
      const image = sctx.createImageData(12, 8);
      grid.forEach((value, index) => {
        image.data.set([226, 150, 44, Math.round(Math.sqrt(value / max) * 235)], index * 4);
      });
      sctx.putImageData(image, 0, 0);
      ctx.save();
      ctx.filter = "blur(18px)";
      ctx.drawImage(small, 0, 0, heatCanvas.width, heatCanvas.height);
      ctx.restore();
    }
    heatTexture.needsUpdate = true;
  }, [grid]);

  useEffect(() => {
    const { overlay } = api.current;
    overlay.children.slice().forEach((child) => {
      overlay.remove(child);
      child.geometry?.dispose();
      child.material?.map?.dispose();
      child.material?.dispose();
    });
    if (points?.length) {
      const dots = new THREE.InstancedMesh(
        new THREE.CylinderGeometry(0.42, 0.42, 0.1, 14),
        new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.4 }),
        points.length,
      );
      const matrix = new THREE.Matrix4();
      points.forEach(([x, y], index) => dots.setMatrixAt(index, matrix.makeTranslation(toX(x), 0.1, toZ(y))));
      overlay.add(dots);
    }
    (positions ?? []).forEach((item) => {
      const disc = new THREE.Mesh(
        new THREE.CylinderGeometry(0.9, 0.9, 0.18, 24),
        new THREE.MeshStandardMaterial({ color: 0xfffefb, roughness: 0.5 }),
      );
      disc.position.set(toX(item.x), 0.14, toZ(item.y));
      overlay.add(disc);
      const label = labelSprite(item.label);
      label.position.set(toX(item.x), 2.8, toZ(item.y));
      overlay.add(label);
    });
    if (average) {
      const x = toX(average.x);
      const z = toZ(average.y);
      const base = new THREE.Mesh(
        new THREE.CylinderGeometry(1.6, 1.6, 0.28, 40),
        new THREE.MeshStandardMaterial({ color: 0x1d3552, roughness: 0.4 }),
      );
      base.position.set(x, 0.2, z);
      overlay.add(base);
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(2.3, 0.15, 10, 48),
        new THREE.MeshStandardMaterial({ color: 0xb5813f, metalness: 0.6, roughness: 0.3 }),
      );
      ring.rotation.x = Math.PI / 2;
      ring.position.set(x, 0.26, z);
      overlay.add(ring);
      const pole = new THREE.Mesh(
        new THREE.CylinderGeometry(0.1, 0.1, 6, 10),
        new THREE.MeshStandardMaterial({ color: 0x1d3552 }),
      );
      pole.position.set(x, 3.3, z);
      overlay.add(pole);
      const label = labelSprite("AVERAGE");
      label.position.set(x, 7.6, z);
      overlay.add(label);
    }
  }, [points, average, positions]);

  return (
    <div
      className="stadium"
      ref={mount}
      role="img"
      aria-label="3D model of the Estadio Santiago Bernabéu with the selected player's touches on the pitch"
    />
  );
}
