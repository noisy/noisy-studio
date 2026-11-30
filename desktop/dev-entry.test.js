const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');

function launch({ checkout, checkoutElectron = '32.3.3' }) {
  const seen = { mainRequiredInMode: undefined, errors: [], warnings: [], quit: false };
  const env = {};
  const electron = {
    app: { whenReady: () => ({ then: fn => fn() }), quit: () => { seen.quit = true; } },
    dialog: {
      showErrorBox: (title, text) => seen.errors.push(text),
      showMessageBox: options => seen.warnings.push(options.detail),
    },
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'dev-entry.js'), 'utf8'), {
    require: id => {
      if (id === 'electron') return electron;
      if (id === './package.json') return { noisyCheckout: checkout };
      if (id === path.join(checkout, 'main.js')) { seen.mainRequiredInMode = env.NOISY_MODE; return {}; }
      if (id === path.join(checkout, 'node_modules', 'electron', 'package.json')) return { version: checkoutElectron };
      return require(id);
    },
    process: { env, versions: { electron: '32.3.3' } },
  });
  return seen;
}

function checkoutWithMain() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'noisy-checkout-'));
  fs.writeFileSync(path.join(dir, 'main.js'), '');
  return dir;
}

test('a Dock launch runs the checkout code in local mode, since the Dock passes no environment', () => {
  const seen = launch({ checkout: checkoutWithMain() });
  assert.deepEqual(seen, { mainRequiredInMode: 'local', errors: [], warnings: [], quit: false });
});

test('a moved checkout says how to rebuild instead of quitting silently', () => {
  const seen = launch({ checkout: path.join(os.tmpdir(), 'noisy-checkout-that-moved') });
  assert.equal(seen.mainRequiredInMode, undefined);
  assert.equal(seen.quit, true);
  assert.match(seen.errors.join(), /npm run dist:dev/);
});

test('a checkout on a newer Electron still starts, with a warning to rebuild', () => {
  const seen = launch({ checkout: checkoutWithMain(), checkoutElectron: '33.0.0' });
  assert.equal(seen.mainRequiredInMode, 'local');
  assert.match(seen.warnings.join(), /33\.0\.0/);
});
