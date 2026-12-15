// The macOS build the website offers. Set by hand to a published release:
// GitHub's /releases/latest skips prereleases (every 3.0 build is one, so
// "latest" is still 2.17.0, which has no app), and the asset names carry
// the version, so no link stays current on its own (#148).
export const MAC_VERSION = "3.0.0-beta.3";
export const MAC_RELEASE_URL = `https://github.com/noisy/noisy-studio/releases/download/v${MAC_VERSION}/Noisy.Studio-${MAC_VERSION}-arm64.dmg`;
export const MAC_RELEASE_LABEL = `Apple Silicon · ${MAC_VERSION}`;
