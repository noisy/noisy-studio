const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// A module main.js loads but the build leaves out crashes only the packaged
// app - zoom.js nearly shipped that way. Every local file main.js requires
// or hands to Electron by name must be in the build's file list.
test("every local file main.js loads is packaged", () => {
  const main = fs.readFileSync(path.join(__dirname, "main.js"), "utf8");
  const { files } = require("./package.json").build;
  const loaded = new Set([
    ...[...main.matchAll(/require\(["']\.\/([\w.-]+)["']\)/g)].map((m) => (/\.(js|json)$/.test(m[1]) ? m[1] : `${m[1]}.js`)),
    ...[...main.matchAll(/path\.join\(__dirname, "([\w.-]+\.(?:js|html))"\)/g)].map((m) => m[1]),
  ]);

  assert.deepEqual([...loaded].filter((file) => !files.includes(file)), []);
});
