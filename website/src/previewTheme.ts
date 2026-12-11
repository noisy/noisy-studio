import { applyTheme } from '@dashboard/theme/tokens';
import { DEFAULT_PRESET, presetById } from '@dashboard/theme/presets';

// Local Storybook previews share one built-in theme across the page and the
// embedded dashboard: ?theme=daylight. The published site always shows the
// default (tokens.css).
const preset = presetById(new URLSearchParams(location.search).get('theme') ?? '') ?? presetById(DEFAULT_PRESET)!;
export const themePreviewQuery = import.meta.env.DEV ? `?theme=${preset.id}` : '';
export function applyPreviewTheme() {
  if (import.meta.env.DEV) applyTheme(document.documentElement, preset.values);
}
