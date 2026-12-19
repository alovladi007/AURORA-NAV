// Reproducible surface-drifter navigation experiment. Coordinates in metres.
// Compare a current-blind velocity integral with a two-state error filter per axis.
export const AuroraNav = (() => {
  function drift({ fixEvery = 15, noise = 4, drop = 80, current = 0.25, seed = 22, process = 0.01 } = {}) {
    if (
      ![fixEvery, noise, drop, current, seed, process].every(Number.isFinite) ||
      !Number.isInteger(seed) ||
      seed < 1 ||
      !Number.isInteger(fixEvery) ||
      fixEvery < 1 ||
      fixEvery > 120 ||
      noise <= 0 ||
      noise > 100 ||
      drop < 0 ||
      drop > 240 ||
      Math.abs(current) > 3 ||
      process <= 0 ||
      process > 1
    )
      throw Error("Check drifter sample interval, current and noise.");
    let state = seed >>> 0;
    const random = () => ((state = (Math.imul(1664525, state) + 1013904223) >>> 0) + 0.5) / 4294967296;
    const normal = () => Math.sqrt(-2 * Math.log(random())) * Math.cos(2 * Math.PI * random());
    const axes = Array.from({ length: 2 }, () => ({ x: 0, b: 0, raw: 0, truth: 0, xx: 0, xb: 0, bb: 1 }));
    const rows = [];
    let observations = 0;
    for (let t = 1; t <= 360; t++) {
      const update = t % fixEvery === 0 && (t <= 120 || t > 120 + drop);
      if (update) observations++;
      const log = [t];
      for (let a = 0; a < 2; a++) {
        const f = axes[a],
          v = (a === 0 ? Math.cos(t / 67) : Math.sin(t / 67)) * 0.75;
        const tide = current * ((a ? -0.5 : 1) + 0.2 * Math.sin(t / 75 + a));
        const measured = v + normal() * 0.04;
        f.truth += v + tide;
        f.raw += measured;
        f.x += measured + f.b;
        f.xx += 2 * f.xb + f.bb + 0.04 ** 2;
        f.xb += f.bb;
        f.bb += process ** 2;
        const observation = f.truth + normal() * noise;
        if (update) {
          const variance = f.xx + noise ** 2,
            k = f.xx / variance,
            g = f.xb / variance;
          const innovation = observation - f.x;
          f.x += k * innovation;
          f.b += g * innovation;
          f.bb -= g * f.xb;
          f.xb *= 1 - k;
          f.xx *= 1 - k;
        }
        log.push(f.truth, f.raw, f.x, f.b, update ? observation : null);
      }
      const distance = (k) => Math.hypot(...axes.map((f) => f[k] - f.truth));
      rows.push([...log, distance("raw"), distance("x"), Math.sqrt(axes[0].xx + axes[1].xx)]);
    }
    const rms = (k) => Math.sqrt(rows.reduce((s, r) => s + r[k] ** 2, 0) / rows.length);
    return { rows, observations, raw: rms(11), filtered: rms(12), max: Math.max(...rows.map((r) => r[12])) };
  }
  return { drift };
})();
