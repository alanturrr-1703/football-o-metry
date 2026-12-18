import * as THREE from "three";

export const PITCH_LENGTH = 105;
export const PITCH_WIDTH = 68;
export const GRASS = { length: 120, width: 80 };

function texture(width, height, draw, { repeat = false, color = true } = {}) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  draw(ctx, width, height);
  const result = new THREE.CanvasTexture(canvas);
  if (color) result.colorSpace = THREE.SRGBColorSpace;
  result.anisotropy = 8;
  if (repeat) {
    result.wrapS = THREE.RepeatWrapping;
    result.wrapT = THREE.RepeatWrapping;
  }
  result.userData = { canvas, ctx };
  return result;
}

// Deterministic noise so the model looks the same on every load.
function random(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

/** The grass (120 x 80 m including run-off) with a mown pattern and FIFA markings. */
export function pitchTexture() {
  const ppm = 12;
  return texture(GRASS.length * ppm, GRASS.width * ppm, (ctx, w, h) => {
    const stripes = 20;
    for (let i = 0; i < stripes; i += 1) {
      ctx.fillStyle = i % 2 ? "#4f8f47" : "#5c9c52";
      ctx.fillRect((i * w) / stripes, 0, w / stripes + 1, h);
    }
    for (let j = 0; j < 10; j += 1) {
      ctx.fillStyle = j % 2 ? "rgba(255,255,255,0.025)" : "rgba(0,0,0,0.025)";
      ctx.fillRect(0, (j * h) / 10, w, h / 10 + 1);
    }
    const rand = random(7);
    for (let i = 0; i < 26000; i += 1) {
      ctx.fillStyle = rand() > 0.5 ? "rgba(20,60,20,0.07)" : "rgba(210,240,190,0.05)";
      ctx.fillRect(rand() * w, rand() * h, 1 + rand() * 2, 1 + rand() * 3);
    }
    // Wear in the goalmouths and centre circle.
    for (const [cx, cy, rr] of [[7.5 + 5, 40, 7], [112.5 - 5, 40, 7], [60, 40, 6]]) {
      const g = ctx.createRadialGradient(cx * ppm, cy * ppm, 0, cx * ppm, cy * ppm, rr * ppm);
      g.addColorStop(0, "rgba(140,150,90,0.18)");
      g.addColorStop(1, "rgba(140,150,90,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }
    const ox = (GRASS.length - PITCH_LENGTH) / 2;
    const oy = (GRASS.width - PITCH_WIDTH) / 2;
    const p = (x, y) => [(x + ox) * ppm, (y + oy) * ppm];
    ctx.strokeStyle = "rgba(255,255,255,0.95)";
    ctx.fillStyle = "rgba(255,255,255,0.95)";
    ctx.lineWidth = 0.12 * ppm;
    const rect = (x, y, rw, rh) => ctx.strokeRect(...p(x, y), rw * ppm, rh * ppm);
    const circle = (x, y, r, a0 = 0, a1 = Math.PI * 2) => {
      ctx.beginPath();
      ctx.arc(...p(x, y), r * ppm, a0, a1);
      ctx.stroke();
    };
    const spot = (x, y, r = 0.15) => {
      ctx.beginPath();
      ctx.arc(...p(x, y), r * ppm, 0, Math.PI * 2);
      ctx.fill();
    };
    const L = PITCH_LENGTH;
    const W = PITCH_WIDTH;
    rect(0, 0, L, W);
    ctx.beginPath();
    ctx.moveTo(...p(L / 2, 0));
    ctx.lineTo(...p(L / 2, W));
    ctx.stroke();
    circle(L / 2, W / 2, 9.15);
    spot(L / 2, W / 2, 0.2);
    for (const side of [0, 1]) {
      const x = (d) => (side ? L - d : 0);
      rect(x(16.5), W / 2 - 20.16, 16.5, 40.32);
      rect(x(5.5), W / 2 - 9.16, 5.5, 18.32);
      const px = side ? L - 11 : 11;
      spot(px, W / 2);
      const a = Math.acos(5.5 / 9.15);
      if (side) circle(px, W / 2, 9.15, Math.PI - a, Math.PI + a);
      else circle(px, W / 2, 9.15, -a, a);
      // Goal line inside the posts is drawn thicker.
      ctx.save();
      ctx.lineWidth = 0.2 * ppm;
      ctx.beginPath();
      ctx.moveTo(...p(side ? L : 0, W / 2 - 3.66));
      ctx.lineTo(...p(side ? L : 0, W / 2 + 3.66));
      ctx.stroke();
      ctx.restore();
    }
    for (const [cx, cy, a0] of [[0, 0, 0], [L, 0, Math.PI / 2], [L, W, Math.PI], [0, W, -Math.PI / 2]]) {
      circle(cx, cy, 1, a0, a0 + Math.PI / 2);
    }
  });
}

/** Dark steel louvre pattern used as an emissive map: lit at dusk and at night. */
export function facadeLedTexture() {
  return texture(1024, 256, (ctx, w, h) => {
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, w, h);
    for (let x = 0; x < w; x += 2) {
      for (let y = 0; y < h; y += 4) {
        const wave = Math.sin((x / w) * Math.PI * 6 + (y / h) * Math.PI * 2.4);
        const ripple = Math.sin((x / w) * Math.PI * 22 - (y / h) * Math.PI * 5);
        const v = Math.max(0, wave * 0.65 + ripple * 0.25 + 0.15);
        const blue = Math.round(150 + 105 * v);
        ctx.fillStyle = `rgba(${Math.round(170 * v + 60)}, ${Math.round(190 * v + 50)}, ${blue}, ${Math.min(1, v * 1.15)})`;
        ctx.fillRect(x, y, 2, 3);
      }
    }
  }, { repeat: true });
}

/** The 360-degree video ring under the roof. Redrawn when the selected player changes. */
export function boardTexture() {
  return texture(4096, 256, () => {}, { repeat: true });
}

export function drawBoard(board, items) {
  const { ctx, canvas } = board.userData;
  const w = canvas.width;
  const h = canvas.height;
  const bg = ctx.createLinearGradient(0, 0, 0, h);
  bg.addColorStop(0, "#102340");
  bg.addColorStop(1, "#0a1628");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "rgba(255,255,255,0.05)";
  for (let x = 0; x < w; x += 4) ctx.fillRect(x, 0, 1, h);
  ctx.textBaseline = "middle";
  let x = 60;
  const parts = items.length ? items : ["ESTADIO SANTIAGO BERNABÉU"];
  let i = 0;
  while (x < w) {
    const text = parts[i % parts.length];
    const accent = i % parts.length === 0;
    ctx.font = accent ? "500 132px 'Cormorant Garamond', Georgia, serif" : "500 92px 'IBM Plex Mono', monospace";
    ctx.fillStyle = accent ? "#f5efe2" : "#bcd3ea";
    ctx.fillText(text, x, h / 2 + 6);
    x += ctx.measureText(text).width + 70;
    ctx.fillStyle = "#c9a15c";
    ctx.beginPath();
    ctx.arc(x - 35, h / 2, 9, 0, Math.PI * 2);
    ctx.fill();
    i += 1;
  }
  board.needsUpdate = true;
}

/** Perimeter LED boards. */
export function adBoardTexture() {
  return texture(2048, 64, (ctx, w, h) => {
    ctx.fillStyle = "#0e1d33";
    ctx.fillRect(0, 0, w, h);
    ctx.font = "500 34px 'IBM Plex Mono', monospace";
    ctx.textBaseline = "middle";
    const items = ["FOOTBALL·O·METRY", "ESTADIO SANTIAGO BERNABÉU", "SINCE 1947", "PASEO DE LA CASTELLANA"];
    let x = 30;
    let i = 0;
    while (x < w) {
      ctx.fillStyle = i % 2 ? "#e9eef5" : "#d9b77a";
      const text = items[i % items.length];
      ctx.fillText(text, x, h / 2 + 2);
      x += ctx.measureText(text).width + 80;
      i += 1;
    }
  }, { repeat: true });
}

export function roadTexture() {
  return texture(256, 128, (ctx, w, h) => {
    ctx.fillStyle = "#8b8f95";
    ctx.fillRect(0, 0, w, h);
    const rand = random(3);
    for (let i = 0; i < 1500; i += 1) {
      ctx.fillStyle = rand() > 0.5 ? "rgba(0,0,0,0.06)" : "rgba(255,255,255,0.05)";
      ctx.fillRect(rand() * w, rand() * h, 2, 2);
    }
    ctx.fillStyle = "rgba(255,255,255,0.85)";
    ctx.fillRect(0, h / 2 - 2, w * 0.55, 4);
    ctx.fillRect(0, 6, w, 3);
    ctx.fillRect(0, h - 9, w, 3);
  }, { repeat: true });
}

export function paving() {
  return texture(256, 256, (ctx, w, h) => {
    ctx.fillStyle = "#efe9dd";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(150,135,110,0.25)";
    ctx.lineWidth = 2;
    for (let i = 0; i <= 8; i += 1) {
      ctx.beginPath();
      ctx.moveTo((i * w) / 8, 0);
      ctx.lineTo((i * w) / 8, h);
      ctx.moveTo(0, (i * h) / 8);
      ctx.lineTo(w, (i * h) / 8);
      ctx.stroke();
    }
  }, { repeat: true });
}

export function windowTexture() {
  return texture(128, 128, (ctx, w, h) => {
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, w, h);
    const rand = random(11);
    for (let y = 6; y < h; y += 14) {
      for (let x = 6; x < w; x += 12) {
        if (rand() > 0.45) {
          ctx.fillStyle = rand() > 0.3 ? "#ffd9a0" : "#cfe0ff";
          ctx.fillRect(x, y, 7, 8);
        }
      }
    }
  }, { repeat: true });
}

export function labelSprite(text) {
  const t = texture(256, 64, (ctx) => {
    ctx.fillStyle = "rgba(255,254,251,0.94)";
    ctx.strokeStyle = "rgba(29,53,82,0.35)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.roundRect(4, 8, 248, 48, 6);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "#1d3552";
    ctx.font = "500 26px 'IBM Plex Mono', monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 128, 33);
  });
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false }));
  sprite.scale.set(10, 2.5, 1);
  sprite.renderOrder = 10;
  return sprite;
}
