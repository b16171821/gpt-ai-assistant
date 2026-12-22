'use strict';
// One request per JSON line. This process stays alive across symbols, but the
// production grader receives only the finite prefix ending on each decision day.
const { createInterface } = require('node:readline');
const { analyze } = require('./engine.js');
const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
input.on('line', line => {
  const signals = [];
  for (const [i, ma20, ma60, ma240, adx, plusDI, minusDI, turnover, avgTurnover20, data] of JSON.parse(line)) {
    const bars = data.map(([date, open, high, low, close, volume]) =>
      ({date, open, high, low, close, volume}));
    const row = { ...bars.at(-1), ma20, ma60, ma240, adx, plusDI, minusDI, turnover, avgTurnover20 };
    const r = analyze(row, bars);
    if (r.liquid && r.score === 5 && r.lights.every(l => l.pass === true)) {
      signals.push({i, lo:row.close * 0.99, hi:row.close * 1.01,
        stop:r.stop, target:r.target, hold:10, min_rr:2});
    }
  }
  process.stdout.write(JSON.stringify(signals) + '\n');
});
