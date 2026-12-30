// Sprite animation clock, shared by the Enemy Maker (enemies.js, enemies_own.js) and the Character Viewer
// (charviewer.js). Key times are the game's: 1/60 s ticks (or ms, when the caller converted them).

// The key shown `at` (same unit as durations) into an animation: looping, or played once and held on its last key.
function animFrameAt(durations, at, loop, n) {
  n = n === undefined ? durations.length : n;
  const total = durations.slice(0, n).reduce((x, y) => x + y, 0) || 1;
  at = loop ? Math.max(0, at) % total : Math.max(0, at);
  let f = 0;
  while (f < n - 1 && at >= durations[f]) { at -= durations[f]; f++; }
  return f;
}

// The game at `fps` shown frames a second: its clock (the game measures time itself, HarmonyRecomp's README) moves 60/fps
// ticks per shown frame, and each shown frame draws the key the clock is in (docs/research/CHARACTER_VIEWER_DESIGN.md
// section 4, inferred). rate: the motion's own speed (a host motion's "speed", default 1).
// -> {shown: displayed frame number, tick: the clock in ticks at that frame, key}.
function animSampleAt(ticks, seconds, fps, loop, rate) {
  const shown = Math.floor(Math.max(0, seconds) * fps + 1e-9);
  const tick = shown * 60 / fps * (rate || 1);
  return {shown: shown, tick: tick, key: animFrameAt(ticks, tick, loop)};
}

// The keys a game at `fps` never draws (no shown frame's clock falls inside them), over one pass of the animation.
function animSkippedKeys(ticks, fps, rate) {
  const seen = new Set(), total = ticks.reduce((x, y) => x + y, 0), step = 60 / fps * (rate || 1);
  for (let s = 0; s * step < total; s++) seen.add(animFrameAt(ticks, s * step, false));
  return ticks.map((_, i) => i).filter(i => !seen.has(i));
}

if (typeof module !== 'undefined') module.exports = {animFrameAt, animSampleAt, animSkippedKeys};
