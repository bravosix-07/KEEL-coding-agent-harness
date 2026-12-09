
"use strict";

// ---- Canvas setup ----------------------------------------------------
const canvas = document.getElementById('canvas');
const ctx = canvas.getContext('2d');
const W = 900, H = 600;

// ---- Boid state -------------------------------------------------------
let boids = [];
const BOID_COUNT = 50;

function rand(min, max) { return Math.random() * (max - min) + min; }

function createBoid(x, y) {
  const angle = rand(0, Math.PI * 2);
  const speed = rand(1, 3);
  return {
    x: x ?? rand(0, W),
    y: y ?? rand(0, H),
    vx: Math.cos(angle) * speed,
    vy: Math.sin(angle) * speed,
  };
}

function initBoids(n) {
  boids = [];
  for (let i = 0; i < n; i++) boids.push(createBoid());
}

initBoids(BOID_COUNT);

// ---- Parameters -------------------------------------------------------
const params = {
  separation: 1.5,
  alignment:  1.0,
  cohesion:   1.0,
  maxSpeed:   4.0,
  neighborRadius: 60,
};

// ---- Boid logic (classic Craig Reynolds) -----------------------------
function distance(a, b) {
  const dx = a.x - b.x, dy = a.y - b.y;
  return Math.sqrt(dx * dx + dy * dy);
}

function steer(boid, boids) {
  let sepX = 0, sepY = 0, sepCount = 0;
  let aliX = 0, aliY = 0, aliCount = 0;
  let cohX = 0, cohY = 0, cohCount = 0;
  const r = params.neighborRadius;

  for (const other of boids) {
    if (other === boid) continue;
    const d = distance(boid, other);
    if (d > r || d === 0) continue;

    // Separation: steer away from close neighbours (weighted by 1/d)
    const inv = 1 / d;
    sepX += (boid.x - other.x) * inv;
    sepY += (boid.y - other.y) * inv;
    sepCount++;

    // Alignment: match average velocity
    aliX += other.vx;
    aliY += other.vy;
    aliCount++;

    // Cohesion: steer toward average position
    cohX += other.x;
    cohY += other.y;
    cohCount++;
  }

  let ax = 0, ay = 0;

  if (sepCount > 0) {
    ax += (sepX / sepCount) * params.separation;
    ay += (sepY / sepCount) * params.separation;
  }
  if (aliCount > 0) {
    ax += (aliX / aliCount) * params.alignment;
    ay += (aliY / aliCount) * params.alignment;
  }
  if (cohCount > 0) {
    ax += ((cohX / cohCount - boid.x)) * params.cohesion;
    ay += ((cohY / cohCount - boid.y)) * params.cohesion;
  }

  return { x: ax, y: ay };
}

function updateBoids() {
  // Compute forces
  const forces = boids.map(b => steer(b, boids));

  // Apply forces
  for (let i = 0; i < boids.length; i++) {
    const b = boids[i];
    const f = forces[i];
    b.vx += f.x;
    b.vy += f.y;

    // Limit speed
    const spd = Math.sqrt(b.vx * b.vx + b.vy * b.vy);
    const max = params.maxSpeed;
    if (spd > max) {
      b.vx = (b.vx / spd) * max;
      b.vy = (b.vy / spd) * max;
    }

    // Move
    b.x += b.vx;
    b.y += b.vy;

    // Wrap around edges
    if (b.x < 0) b.x += W;
    if (b.x > W) b.x -= W;
    if (b.y < 0) b.y += H;
    if (b.y > H) b.y -= H;
  }
}

// ---- Rendering -------------------------------------------------------
function draw() {
  ctx.clearRect(0, 0, W, H);

  // Draw faint grid
  ctx.strokeStyle = '#1c2333';
  ctx.lineWidth = 1;
  for (let x = 0; x <= W; x += 60) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
  }
  for (let y = 0; y <= H; y += 60) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
  }

  // Draw boids as triangles pointing in direction of travel
  for (const b of boids) {
    const spd = Math.sqrt(b.vx * b.vx + b.vy * b.vy);
    if (spd < 0.01) continue;
    const angle = Math.atan2(b.vy, b.vx);
    const size = 7;

    // Body colour: speed-mapped from blue (slow) to orange (fast)
    const t = Math.min(spd / params.maxSpeed, 1);
    const r = Math.round(30 + t * 200);
    const g = Math.round(100 + t * 100);
    const bl = Math.round(200 - t * 120);
    ctx.fillStyle = `rgb(${r},${g},${bl})`;

    ctx.beginPath();
    ctx.moveTo(
      b.x + Math.cos(angle) * size * 1.5,
      b.y + Math.sin(angle) * size * 1.5
    );
    ctx.lineTo(
      b.x + Math.cos(angle + 2.3) * size,
      b.y + Math.sin(angle + 2.3) * size
    );
    ctx.lineTo(
      b.x + Math.cos(angle - 2.3) * size,
      b.y + Math.sin(angle - 2.3) * size
    );
    ctx.closePath();
    ctx.fill();
  }
}

// ---- Game loop -------------------------------------------------------
let lastTime = 0;
let fpsFrames = 0;
let fpsTime = 0;
const fpsDisplay = document.getElementById('fps-display');

function loop(time) {
  updateBoids();
  draw();

  // FPS counter
  fpsFrames++;
  if (time - fpsTime >= 1000) {
    fpsDisplay.textContent = fpsFrames;
    fpsFrames = 0;
    fpsTime = time;
  }

  requestAnimationFrame(loop);
}

requestAnimationFrame(loop);

// ---- UI controls -----------------------------------------------------
function setupSlider(id, paramKey, displayId) {
  const slider = document.getElementById(id);
  const display = document.getElementById(displayId);
  slider.addEventListener('input', () => {
    const val = parseFloat(slider.value);
    params[paramKey] = val;
    display.textContent = val;
  });
}

setupSlider('separation', 'separation', 'sep-val');
setupSlider('alignment', 'alignment', 'ali-val');
setupSlider('cohesion', 'cohesion', 'coh-val');
setupSlider('maxspeed', 'maxSpeed', 'spd-val');
setupSlider('radius', 'neighborRadius', 'rad-val');

document.getElementById('add-btn').addEventListener('click', () => {
  for (let i = 0; i < 10; i++) boids.push(createBoid());
  document.getElementById('boid-count').textContent = boids.length;
});

document.getElementById('reset-btn').addEventListener('click', () => {
  initBoids(50);
  document.getElementById('boid-count').textContent = boids.length;
});

// Click to add a boid
canvas.addEventListener('click', (e) => {
  const rect = canvas.getBoundingClientRect();
  const scaleX = canvas.width / rect.width;
  const scaleY = canvas.height / rect.height;
  const x = (e.clientX - rect.left) * scaleX;
  const y = (e.clientY - rect.top) * scaleY;
  boids.push(createBoid(x, y));
  document.getElementById('boid-count').textContent = boids.length;
});

// Drag to scatter: spawn a burst of boids
let dragging = false;
canvas.addEventListener('mousedown', (e) => { dragging = true; });
canvas.addEventListener('mousemove', (e) => {
  if (!dragging) return;
  const rect = canvas.getBoundingClientRect();
  const scaleX = canvas.width / rect.width;
  const scaleY = canvas.height / rect.height;
  const x = (e.clientX - rect.left) * scaleX;
  const y = (e.clientY - rect.top) * scaleY;
  boids.push(createBoid(x, y));
  document.getElementById('boid-count').textContent = boids.length;
});
canvas.addEventListener('mouseup',   () => { dragging = false; });
canvas.addEventListener('mouseleave', () => { dragging = false; });

// Initial count
document.getElementById('boid-count').textContent = boids.length;

console.log('🦅 Boids simulation ready. Adjust sliders and interact with the canvas!');
