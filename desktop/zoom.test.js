const test = require("node:test");
const assert = require("node:assert/strict");
const { createZoom, nextZoom, zoomDirection } = require("./zoom");

const key = (keyName, mods = {}) => ({ type: "keyDown", key: keyName, control: false, meta: false, alt: false, ...mods });

test("only Control with = + - 0 zooms; Command does not", () => {
  assert.deepEqual(
    [key("=", { control: true }), key("+", { control: true }), key("-", { control: true }), key("0", { control: true }),
      key("=", { meta: true }), key("=", { control: true, meta: true }), key("="), { ...key("=", { control: true }), type: "keyUp" }]
      .map(zoomDirection),
    [1, 1, -1, 0, null, null, null, null]);
});

test("steps through the levels, stops at the ends, resets to actual size", () => {
  assert.deepEqual([nextZoom(1, 1), nextZoom(1, -1), nextZoom(2, 1), nextZoom(0.67, -1), nextZoom(1.5, 0)], [1.1, 0.9, 2, 0.67, 1]);
});

function fakeContents() {
  const handlers = {};
  return {
    zoom: 1, handlers,
    on(name, handler) { handlers[name] = handler; },
    isDestroyed: () => false,
    setZoomFactor(value) { this.zoom = value; },
  };
}

test("the dashboard and the widget zoom together and the level is remembered", () => {
  const files = {};
  const fs = { readFileSync: (f) => { if (!(f in files)) throw new Error("missing"); return files[f]; }, writeFileSync: (f, data) => { files[f] = data; } };
  const zoom = createZoom({ file: "/profile/zoom.json", fs });
  const dashboard = fakeContents(), widget = fakeContents();
  zoom.attach(dashboard);
  zoom.attach(widget);
  let prevented = 0;
  const press = (input) => dashboard.handlers["before-input-event"]({ preventDefault: () => (prevented += 1) }, input);

  press(key("-", { control: true }));
  press(key("-", { control: true }));
  press(key("-", { meta: true }));  // Command: left alone

  const reopened = createZoom({ file: "/profile/zoom.json", fs });
  assert.deepEqual([dashboard.zoom, widget.zoom, prevented, reopened.factor()], [0.8, 0.8, 2, 0.8]);
});
