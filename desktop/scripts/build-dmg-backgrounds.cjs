// Render the DMG window backgrounds (release and dev) from their SVG sources
// on macOS: `npm run build:dmg-backgrounds`, then commit the PNGs.
//
// Finder paints the background at the window's size, and electron-builder
// pairs name.png with name@2x.png into one Retina TIFF. An image of any other
// size is cropped or leaves a bare strip (#150), so the size comes from the
// build config and a PNG of another size is refused.
//
// Headless Chrome renders them because it draws the macOS system font;
// rsvg-convert (used for the icons) falls back to Helvetica. CHROME overrides
// the browser path.
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const desktop = path.resolve(__dirname, '..');
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

// Each flavour's dmg config, and the SVG its background is drawn from.
function backgrounds() {
  return [
    { dmg: require('../package.json').build.dmg, svg: 'build/dmg-background.svg' },
    { dmg: require('../electron-builder.dev.js').dmg, svg: 'build/dmg-background-dev.svg' },
  ].map(({ dmg, svg }) => ({
    svg,
    window: dmg.window,
    images: [
      { png: dmg.background, scale: 1 },
      { png: dmg.background.replace(/\.png$/, '@2x.png'), scale: 2 },
    ],
  }));
}

// Width and height from a PNG's IHDR chunk.
function pngSize(file) {
  const header = Buffer.alloc(24);
  const fd = fs.openSync(file, 'r');
  try { fs.readSync(fd, header, 0, 24, 0); } finally { fs.closeSync(fd); }
  return { width: header.readUInt32BE(16), height: header.readUInt32BE(20) };
}

function render(svg, png, { width, height }, scale) {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'dmg-background-'));
  const output = path.join(profile, 'out.png');
  try {
    execFileSync(CHROME, [
      '--headless', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
      `--user-data-dir=${profile}`,
      `--window-size=${width},${height}`,
      `--force-device-scale-factor=${scale}`,
      `--screenshot=${output}`,
      `file://${path.join(desktop, svg)}`,
    ], { stdio: 'ignore' });
    const size = pngSize(output);
    if (size.width !== width * scale || size.height !== height * scale) {
      throw new Error(`${png}: rendered ${size.width}x${size.height}, expected ${width * scale}x${height * scale}`);
    }
    fs.copyFileSync(output, path.join(desktop, png));
  } finally {
    fs.rmSync(profile, { recursive: true, force: true });
  }
}

if (require.main === module) {
  for (const { svg, window, images } of backgrounds()) {
    const source = fs.readFileSync(path.join(desktop, svg), 'utf8');
    if (!source.includes(`width="${window.width}" height="${window.height}"`)) {
      throw new Error(`${svg}: its width and height must be the dmg window's, ${window.width}x${window.height}`);
    }
    for (const { png, scale } of images) render(svg, png, window, scale);
    console.log(`Rendered ${images.map((image) => image.png).join(' and ')} at ${window.width}x${window.height}.`);
  }
}

module.exports = { backgrounds, pngSize };
