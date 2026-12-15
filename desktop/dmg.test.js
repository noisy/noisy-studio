const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { backgrounds, pngSize } = require("./scripts/build-dmg-backgrounds.cjs");

// Finder paints the DMG background at the window's size; electron-builder
// pairs the 1x and 2x images into one Retina TIFF. An image of another size
// is cropped or leaves a bare strip, so a resized window needs re-rendered art
// (`npm run build:dmg-backgrounds`) (#150).
for (const { window, images } of backgrounds()) {
  for (const { png, scale } of images) {
    test(`${png} is the dmg window's size at ${scale}x`, () => {
      assert.deepEqual(pngSize(path.join(__dirname, png)), { width: window.width * scale, height: window.height * scale });
    });
  }
}

// An icon placed outside the window makes Finder open the window scrolled.
test("the installer's icons lie inside its window", () => {
  const { window, iconSize, contents } = require("./package.json").build.dmg;
  const half = iconSize / 2;
  const outside = contents.filter(({ x, y }) => x < half || y < half || x + half > window.width || y + half > window.height);
  assert.deepEqual(outside, []);
});

// The updater downloads the zip, not the disk image (#146).
test("the release keeps its zip next to the dmg", () => {
  assert.deepEqual(require("./package.json").build.mac.target.map(({ target }) => target), ["dmg", "zip"]);
});
