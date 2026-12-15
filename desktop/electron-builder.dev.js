/* electron-builder config for the "Noisy Studio Dev" app (npm run dist:dev).
 *
 * The release config, changed into a launcher with its own identity: dev name,
 * icon and app id, and no app code. dev-entry.js runs main.js from this
 * checkout, so the app always shows the current code. No engine either: local
 * mode attaches to the daemon from scripts/dev_daemon.sh.
 */
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const base = require("./package.json").build;

module.exports = {
  ...base,
  appId: "pl.noisy.studio.companion.dev",
  productName: "Noisy Studio Dev",
  directories: { ...base.directories, output: "dist-dev" },
  files: ["dev-entry.js", "package.json", "!node_modules/**"],
  extraFiles: [],
  extraMetadata: {
    main: "dev-entry.js",
    productName: "Noisy Studio Dev",
    noisyMode: "local",
    noisyCheckout: __dirname,
  },
  mac: {
    ...base.mac,
    icon: "build/icon-dev.icns",
    // Built on this Mac for this Mac: no Developer ID, not notarized.
    identity: null,
    notarize: false,
  },
  // The release's installer window in the dev icon's colours, so the two
  // disk images are not confused.
  dmg: { ...base.dmg, background: "build/dmg-background-dev.png" },
  // Sign ad hoc, so the bundle's seal matches its contents after the Info.plist
  // and resource changes (electron-builder has no ad hoc option of its own).
  afterSign: async (context) => {
    const bundle = path.join(context.appOutDir, `${context.packager.appInfo.productFilename}.app`);
    execFileSync("/usr/bin/codesign", ["--force", "--deep", "--sign", "-", bundle], { stdio: "inherit" });
  },
};
