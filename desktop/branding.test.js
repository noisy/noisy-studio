const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Packaged builds all report the product name "Noisy Studio", so the profile
// must follow the mode (environment or baked into package.json), not the name.
for (const { launch, env, builtMode, profile } of [
  { launch: 'a release', env: {}, builtMode: undefined, profile: 'Noisy Studio' },
  { launch: 'a source run in local mode', env: { NOISY_MODE: 'local' }, builtMode: undefined, profile: 'Noisy Studio Dev' },
  { launch: 'a packaged dev build', env: {}, builtMode: 'local', profile: 'Noisy Studio Dev' },
]) {
  test(`${launch} selects the ${profile} profile before Electron becomes ready`, () => {
    const configuredPaths = {};
    const app = {
      getName: () => 'Noisy Studio',
      getPath: key => { assert.equal(key, 'appData'); return '/application-data'; },
      setPath: (key, value) => { configuredPaths[key] = value; },
      whenReady: () => {
        assert.deepEqual(configuredPaths, { userData: `/application-data/${profile}` });
        return { then() {} };
      },
      on() {},
    };
    const packageJson = { ...require('./package.json'), noisyMode: builtMode };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'main.js'), 'utf8'), {
      require: id => {
        if (id === 'electron') return { app };
        if (id === './package.json') return packageJson;
        return require(id);
      },
      process: { env },
      __dirname,
    });
  });
}
