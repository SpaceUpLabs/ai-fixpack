#!/usr/bin/env node
// ImageLock — strict PNG subset, raw RGBA comparison, no network or dependencies.
import { closeSync, constants, fstatSync, openSync, readSync, writeFileSync } from 'node:fs';
import { parseArgs } from 'node:util';
import { deflateSync, inflateSync } from 'node:zlib';

const MAX_FILE = 80 * 1024 * 1024;
const MAX_EDGE = 8192;
const MAX_PIXELS = 4096 * 4096;
const PNG = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
const CHANNELS = new Map([[0, 1], [2, 3], [4, 2], [6, 4]]);
const args = process.argv.slice(2);
let ru = args.includes('--lang=ru') || (args.includes('--lang') && args[args.indexOf('--lang') + 1] === 'ru');
let json = args.includes('--json');
const tr = (en, russian) => ru ? russian : en;
class InputError extends Error {}
function check(ok, en, russian) {
  if (!ok) throw new InputError(tr(en, russian));
}

function help() {
  const cmd = 'node plugins/ai-fixpack/scripts/imagelock.mjs --original original.png --edited revised.png --out protected.png';
  console.log([
    tr('ImageLock copies only the allowed pixels from a revised PNG.',
       'ImageLock копирует из изменённого PNG только разрешённые пиксели.'),
    '', cmd + ' --rect 10,20,100,80', cmd + ' --mask allowed.png', '',
    tr('--rect x,y,width,height   Integer pixels from the top left. Repeat for more areas.',
       '--rect x,y,width,height   Целые пиксели от левого верхнего угла. Можно указать несколько областей.'),
    tr('--mask file.png          Opaque white allows edits. Opaque black locks pixels.',
       '--mask file.png          Непрозрачный белый разрешает правки, непрозрачный чёрный защищает.'),
    tr('--lang en|ru             Message language. English by default.',
       '--lang en|ru             Язык сообщений. По умолчанию английский.'),
    tr('--json                   Print a machine-readable report.', '--json                   Отчёт в формате JSON.'),
    tr('--help, -h               Show this help.', '--help, -h               Показать справку.'), '',
    tr('Choose rectangles or a mask. All inputs must be same-sized 8-bit non-interlaced PNGs',
       'Выберите прямоугольники или маску. Нужны PNG одного размера, 8 бит на канал,'),
    tr('(RGB or grayscale, with optional alpha). The output must be a new .png file.',
       'без чересстрочной развёртки, RGB или серые, с альфа-каналом или без. Выходной .png должен быть новым.')
  ].join('\n'));
}

function options() {
  let values, tokens;
  try {
    ({ values, tokens } = parseArgs({ args, tokens: true, options: {
      original: { type: 'string' }, edited: { type: 'string' }, out: { type: 'string' },
      rect: { type: 'string', multiple: true }, mask: { type: 'string' },
      lang: { type: 'string', default: 'en' }, json: { type: 'boolean' },
      help: { type: 'boolean', short: 'h' }
    }}));
  } catch {
    throw new InputError(tr('Invalid arguments. See --help.', 'Ошибка в аргументах. См. --help.'));
  }
  check(['en', 'ru'].includes(values.lang), 'Use --lang en or --lang ru.', 'Укажите --lang en или --lang ru.');
  ru = values.lang === 'ru';
  json = !!values.json;
  if (values.help || !args.length) return;
  const flags = tokens.filter(t => t.kind === 'option' && t.name !== 'rect').map(t => t.name);
  check(new Set(flags).size === flags.length, 'Only --rect may be repeated.', 'Повторять можно только --rect.');
  check(values.original && values.edited && values.out && /\.png$/i.test(values.out),
    'Specify --original, --edited and --out ending in .png.', 'Укажите --original, --edited и --out с расширением .png.');
  check((values.rect && values.mask === undefined) || (!values.rect && values.mask), 'Choose --rect or --mask, never both.',
    'Укажите только один способ выделения, --rect или --mask.');
  check(!values.rect || values.rect.length <= 128, 'Maximum 128 rectangles.', 'Допускается до 128 прямоугольников.');
  return values;
}

// Node 20 has no zlib.crc32. Compute the PNG checksum over chunk type and data.
const TABLE = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = (n >>> 1) ^ ((n & 1) ? 0xedb88320 : 0);
  return n;
});
function checksum(buf, start, end) {
  let crc = 0xffffffff;
  for (let i = start; i < end; i++) crc = (crc >>> 8) ^ TABLE[(crc ^ buf[i]) & 255];
  return (crc ^ 0xffffffff) >>> 0;
}

function readBounded(path) {
  // Avoid allocating from an unchecked file size or blocking on a named pipe.
  const fd = openSync(path, constants.O_RDONLY | constants.O_NONBLOCK);
  try {
    const stat = fstatSync(fd);
    check(stat.isFile() && stat.size <= MAX_FILE, 'Expected a regular file up to 80 MiB.',
      'Нужен обычный файл размером до 80 МиБ.');
    const buf = Buffer.allocUnsafe(stat.size);
    for (let pos = 0; pos < buf.length;) {
      const n = readSync(fd, buf, pos, buf.length - pos, pos);
      check(n > 0, 'File changed during reading.', 'Файл изменился во время чтения.');
      pos += n;
    }
    return buf;
  } finally { closeSync(fd); }
}

function paeth(a, b, c) {
  const pa = Math.abs(b - c), pb = Math.abs(a - c), pc = Math.abs(a + b - 2 * c);
  return pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
}

// Never pass an unbounded compressed color profile on to another image reader.
function checkProfile(bytes) {
  const cap = 4 * 1024 * 1024;
  let ok = false;
  if (bytes.length <= cap) {
    try {
      const { buffer, engine } = inflateSync(bytes, { maxOutputLength: cap, info: true });
      ok = engine.bytesWritten === bytes.length && buffer.length >= 132 &&
        buffer.readUInt32BE(0) === buffer.length && buffer.toString('latin1', 36, 40) === 'acsp' &&
        buffer.toString('latin1', 16, 20) === 'RGB ';
    } catch { /* Invalid ICC stream. */ }
  }
  check(ok, 'Invalid RGB ICC profile or profile over 4 MiB.', 'Некорректный профиль RGB ICC или размер больше 4 МиБ.');
}

function unpack(compressed, width, height, type, key) {
  const channels = CHANNELS.get(type);
  const stride = 1 + width * channels;
  let raw;
  try {
    const { buffer, engine } = inflateSync(compressed, { maxOutputLength: stride * height, info: true });
    if (engine.bytesWritten === compressed.length && buffer.length === stride * height) raw = buffer;
  } catch { /* Invalid or oversized zlib stream. */ }
  check(raw, 'Invalid compressed PNG data.', 'Некорректные сжатые данные PNG.');
  const rgba = Buffer.allocUnsafe(width * height * 4);
  let p = 0;
  for (let y = 0; y < height; y++) {
    const start = y * stride + 1;
    const filter = raw[start - 1];
    check(filter <= 4, 'Invalid PNG row filter.', 'Неверный фильтр строки PNG.');
    // Reconstruct source samples in place, keeping the previous row intact.
    for (let i = start; filter && i < start + stride - 1; i++) {
      const a = i >= start + channels ? raw[i - channels] : 0;
      const b = y ? raw[i - stride] : 0;
      const c = y && i >= start + channels ? raw[i - stride - channels] : 0;
      raw[i] += filter === 1 ? a : filter === 2 ? b : filter === 3 ? (a + b) >>> 1 : paeth(a, b, c);
    }
    if (type === 6) {
      raw.copy(rgba, p, start, start + stride - 1);
      p += stride - 1;
      continue;
    }
    for (let i = start; i < start + stride - 1; i += channels) {
      const r = raw[i], g = type === 2 ? raw[i + 1] : r, b = type === 2 ? raw[i + 2] : r;
      const transparent = key && r === key[0] && g === key[1] && b === key[2];
      rgba[p++] = r;
      rgba[p++] = g;
      rgba[p++] = b;
      rgba[p++] = type === 4 ? raw[i + 1] : transparent ? 0 : 255;
    }
  }
  return rgba;
}

function decode(buf, expected) {
  const valid = ok => check(ok, 'Malformed PNG or failed CRC.', 'Повреждён PNG или не совпадает CRC.');
  check(buf.subarray(0, 8).equals(PNG), 'Expected a PNG file.', 'Нужен файл PNG.');
  let width, height, type, key, palette = false, ended = false, dataClosed = false;
  const blocks = [], color = new Map();
  let end = 8, count = 0;
  while (end < buf.length) {
    const pos = end;
    valid(pos + 12 <= buf.length && ++count <= 16384);
    const length = buf.readUInt32BE(pos);
    end = pos + 12 + length;
    valid(end <= buf.length);
    const name = buf.toString('latin1', pos + 4, pos + 8);
    valid(/^[a-zA-Z]{2}[A-Z][a-zA-Z]$/.test(name) && checksum(buf, pos + 4, end - 4) === buf.readUInt32BE(end - 4));
    const data = buf.subarray(pos + 8, end - 4);
    valid(count === 1 ? name === 'IHDR' : name !== 'IHDR');
    if (blocks.length && name !== 'IDAT') dataClosed = true;
    if (name === 'IHDR') {
      valid(length === 13);
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      type = data[9];
      check(width && height && width <= MAX_EDGE && height <= MAX_EDGE && width * height <= MAX_PIXELS,
        'Invalid size. Max 8192 per side and 16,777,216 pixels.', 'Недопустимый размер. До 8192 по стороне и до 16 777 216 пикселей.');
      check(!expected || (width === expected.width && height === expected.height),
        'Image dimensions differ from the original.', 'Размеры отличаются от оригинала.');
      check(data[8] === 8 && CHANNELS.has(type) && !data[10] && !data[11] && !data[12],
        'Use 8-bit, non-interlaced RGB or grayscale PNG with optional alpha.',
        'Нужен PNG без чересстрочной развёртки, RGB или серый, 8 бит на канал, с альфа-каналом или без.');
    } else if (name === 'IDAT') {
      valid(!dataClosed);
      blocks.push(data);
    } else if (name === 'IEND') {
      valid(!length && blocks.length && end === buf.length);
      ended = true;
    } else if (name === 'PLTE') {
      valid(!blocks.length && !palette && !key && (type === 2 || type === 6) && length > 0 && length <= 768 && length % 3 === 0);
      palette = true;
    } else if (name === 'tRNS') {
      valid(!key && !blocks.length && ((type === 0 && length === 2) || (type === 2 && length === 6)));
      key = [0, 1, 2].map(i => data.readUInt16BE(type === 0 ? 0 : i * 2));
      valid(key.every(sample => sample < 256));
    } else if (['gAMA', 'cHRM', 'sRGB', 'iCCP'].includes(name)) {
      valid(!color.has(name) && !palette && !blocks.length);
      if (name === 'gAMA') valid(length === 4 && data.readUInt32BE(0) > 0);
      if (name === 'cHRM') valid(length === 32);
      if (name === 'sRGB') valid(!color.has('iCCP') && length === 1 && data[0] < 4);
      if (name === 'iCCP') {
        const nul = data.indexOf(0);
        valid(!color.has('sRGB') && nul > 0 && nul < 80 && length > nul + 2 && data[nul + 1] === 0);
        check(type === 2 || type === 6, 'Convert grayscale ICC images to RGB first.',
          'Сначала преобразуйте серое изображение с профилем ICC в RGB.');
        checkProfile(data.subarray(nul + 2));
      }
      color.set(name, Buffer.from(buf.subarray(pos, end)));
    } else {
      check(!['acTL', 'fcTL', 'fdAT'].includes(name) && (buf[pos + 4] & 32),
        'Unsupported PNG feature or animation.', 'Неподдерживаемая функция PNG или анимация.');
    }
  }
  valid(ended);
  return { width, height, color, rgba: unpack(Buffer.concat(blocks), width, height, type, key) };
}

function load(path, expected) {
  try { return decode(readBounded(path), expected); }
  catch (err) {
    throw new InputError(path + ' — ' + (err instanceof InputError ? err.message :
      tr('Cannot read input', 'Не удалось прочитать файл') + ' (' + (err.code || 'I/O') + ').'));
  }
}

function selection(opts, original) {
  const { width, height } = original;
  const allow = new Uint8Array(width * height);
  if (opts.mask) {
    const { rgba } = load(opts.mask, original);
    for (let i = 0, p = 0; i < allow.length; i++, p += 4) {
      const val = rgba[p];
      check((val === 0 || val === 255) && val === rgba[p + 1] && val === rgba[p + 2] && rgba[p + 3] === 255,
        'The mask must contain only opaque black or white pixels.', 'Маска должна содержать только непрозрачные чёрные или белые пиксели.');
      allow[i] = val === 255 ? 1 : 0;
    }
  } else {
    for (const rect of opts.rect) {
      check(/^\d+,\d+,\d+,\d+$/.test(rect), 'Use --rect x,y,width,height.', 'Формат --rect x,y,width,height.');
      const [x, y, w, h] = rect.split(',').map(Number);
      check(w && h && x + w <= width && y + h <= height,
        'Each rectangle must have positive area and fit inside the image.',
        'Каждый прямоугольник должен иметь положительную площадь и помещаться в изображение.');
      for (let row = y; row < y + h; row++) allow.fill(1, row * width + x, row * width + x + w);
    }
  }
  return allow;
}

function chunk(name, data) {
  const buf = Buffer.allocUnsafe(12 + data.length);
  buf.writeUInt32BE(data.length, 0);
  buf.write(name, 4, 4, 'latin1');
  data.copy(buf, 8);
  buf.writeUInt32BE(checksum(buf, 4, buf.length - 4), buf.length - 4);
  return buf;
}

function encode(original, edited, allow) {
  const { width, height, rgba, color } = original;
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header[8] = 8;
  header[9] = 6;
  const stride = 1 + 4 * width;
  const rows = Buffer.allocUnsafe(stride * height);
  let p = 0, dst = 0;
  for (let row = 0; row < height; row++) {
    rows[dst++] = 0;
    for (let x = 0; x < width; x++, p += 4, dst += 4) {
      const src = allow[p / 4] ? edited.rgba : rgba;
      rows.writeUInt32LE(src.readUInt32LE(p), dst);
    }
  }
  return Buffer.concat([PNG, chunk('IHDR', header), ...color.values(), chunk('IDAT', deflateSync(rows)), chunk('IEND', Buffer.alloc(0))]);
}

function run(opts) {
  const original = load(opts.original);
  const edited = load(opts.edited, original);
  const allow = selection(opts, original);
  const result = encode(original, edited, allow);
  const actual = decode(result, original).rgba;
  let allowedPixels = 0, changedInside = 0, discardedOutside = 0, changedOutside = 0;
  for (let i = 0, p = 0; i < allow.length; i++, p += 4) {
    const before = original.rgba.readUInt32LE(p);
    const after = edited.rgba.readUInt32LE(p);
    const output = actual.readUInt32LE(p);
    if (allow[i]) {
      allowedPixels++;
      if (before !== after) changedInside++;
      check(output === after, 'Allowed pixel verification failed.', 'Ошибка проверки разрешённых пикселей.');
    } else {
      if (before !== after) discardedOutside++;
      if (before !== output) changedOutside++;
    }
  }
  check(!changedOutside, 'Protected pixel verification failed.', 'Ошибка проверки защищённых пикселей.');
  try { writeFileSync(opts.out, result, { flag: 'wx', mode: 0o600 }); }
  catch (err) {
    check(err.code !== 'EEXIST', 'Output exists. Choose a new filename.', 'Файл уже существует. Выберите другое имя.');
    throw new InputError(tr('Cannot create output', 'Не удалось записать результат') + ' (' + (err.code || 'I/O') + ').');
  }
  return { output: opts.out, width: original.width, height: original.height, allowedPixels,
    protectedPixels: allow.length - allowedPixels, changedInside, discardedOutside, changedOutside, verified: true };
}

try {
  const opts = options();
  if (!opts) help();
  else {
    const r = run(opts);
    console.log(json ? JSON.stringify(r) : [
      'ImageLock — ' + r.output + ' (' + r.width + ' × ' + r.height + ')',
      tr('Allowed pixels', 'Разрешено пикселей') + ' ' + r.allowedPixels,
      tr('Protected pixels', 'Защищено пикселей') + ' ' + r.protectedPixels,
      tr('Changed inside', 'Изменено внутри') + ' ' + r.changedInside,
      tr('Discarded outside', 'Отклонено снаружи') + ' ' + r.discardedOutside,
      tr('Changed outside', 'Изменено снаружи') + ' ' + r.changedOutside,
      tr('Pixel verification passed.', 'Проверка пикселей пройдена.')
    ].join('\n'));
  }
} catch (err) {
  const error = err instanceof InputError ? err.message : tr('Processing failed.', 'Не удалось обработать изображение.');
  console.error(json ? JSON.stringify({ error }) : 'ImageLock — ' + error);
  process.exitCode = 1;
}
