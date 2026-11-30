/* Entry point of the "Noisy Studio Dev" app in the Dock (npm run dist:dev).
 *
 * The bundle gives the dev app its identity (name, icon, app id, one Dock
 * tile) and carries no app code: it runs main.js from the checkout it was
 * built in. A Dock click therefore always shows the current code, and a
 * commit never needs a rebuild. A rebuild is needed only when the checkout
 * moves or the checkout's Electron version changes; both are reported here
 * instead of failing silently.
 *
 * A Dock launch passes no environment, and the checkout's package.json has
 * no baked-in mode, so local mode is set here, before main.js reads it.
 */
const { app, dialog } = require("electron");
const fs = require("node:fs");
const path = require("node:path");

const { noisyCheckout } = require("./package.json");
const REBUILD = "Rebuild it from the checkout: cd desktop && npm run dist:dev";

function checkoutElectronVersion() {
  try {
    return require(path.join(noisyCheckout, "node_modules", "electron", "package.json")).version;
  } catch {
    return null;
  }
}

if (!noisyCheckout || !fs.existsSync(path.join(noisyCheckout, "main.js"))) {
  app.whenReady().then(() => {
    dialog.showErrorBox("Noisy Studio Dev", `The checkout this app was built from has moved or is gone.\n\n${REBUILD}`);
    app.quit();
  });
} else {
  const wanted = checkoutElectronVersion();
  if (wanted && wanted !== process.versions.electron) {
    app.whenReady().then(() =>
      dialog.showMessageBox({
        type: "warning",
        message: "Noisy Studio Dev runs an older Electron than the checkout",
        detail: `This app has Electron ${process.versions.electron}, the checkout expects ${wanted}.\n\n${REBUILD}`,
      }),
    );
  }
  process.env.NOISY_MODE = "local";
  require(path.join(noisyCheckout, "main.js"));
}
