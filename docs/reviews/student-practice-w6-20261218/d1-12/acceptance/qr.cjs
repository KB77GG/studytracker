'use strict';
// Reads a QR code from its dark modules, as a phone would. Only what the sign-in draws:
// version 4, byte mode, no damage (ISO/IEC 18004). `path` is the shape the page has drawn.
const SIZE = 33, ALIGNMENT = 26;
const BLOCKS = [[2, 32], [1, 80], [4, 9], [2, 24]]; // correction level M, L, H, Q: blocks, data bytes of each
const MASKS = [(x, y) => (x + y) % 2, (x, y) => y % 2, x => x % 3, (x, y) => (x + y) % 3,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2, (x, y) => x * y % 2 + x * y % 3,
  (x, y) => (x * y % 2 + x * y % 3) % 2, (x, y) => ((x + y) % 2 + x * y % 3) % 2];
const fixed = (x, y) => (x <= 8 && y <= 8) || (x >= SIZE - 8 && y <= 8) || (x <= 8 && y >= SIZE - 8) ||
  x === 6 || y === 6 || (Math.abs(x - ALIGNMENT) <= 2 && Math.abs(y - ALIGNMENT) <= 2);

module.exports = path => {
  const modules = new Set([...path.matchAll(/M(\d+) (\d+)h1v1h-1z/g)].map(m => m[1] + ',' + m[2]));
  const dark = (x, y) => +modules.has(x + ',' + y);
  if (Math.max(...[...modules].flatMap(m => m.split(',').map(Number))) !== SIZE - 1) throw Error('unexpected version');
  const format = parseInt([0, 1, 2, 3, 4].map(x => dark(x, 8)).join(''), 2) ^ 0b10101;
  const mask = MASKS[format & 7], [blocks, length] = BLOCKS[format >> 3];
  const bits = [];
  for (let right = SIZE - 1; right > 0; right -= 2) {
    if (right === 6) right = 5;
    for (let row = 0; row < SIZE; row++) for (const x of [right, right - 1]) {
      const y = (right + 1) & 2 ? row : SIZE - 1 - row;
      if (!fixed(x, y)) bits.push(dark(x, y) ^ +(mask(x, y) === 0));
    }
  }
  const byte = i => parseInt(bits.slice(i * 8, i * 8 + 8).join(''), 2);
  const data = Array.from({length: blocks}, (_, b) => Array.from({length}, (_, i) => byte(i * blocks + b))).flat();
  const stream = data.map(b => b.toString(2).padStart(8, '0')).join('');
  if (!stream.startsWith('0100')) throw Error('no byte mode');
  const read = i => parseInt(stream.slice(4 + i * 8, 12 + i * 8), 2);
  return String.fromCharCode(...Array.from({length: read(0)}, (_, i) => read(i + 1)));
};
