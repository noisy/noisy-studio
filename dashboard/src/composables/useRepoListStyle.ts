import { readonly, ref } from 'vue';

/* How a conversation row shows the repositories its thread entered
 * (Settings > Appearance). An experiment, both kept so they can be tried on
 * real work (2026-12-03):
 *   hover  the row keeps its fixed height and names the repository it is in
 *          now; the full list, one per line, opens on hover;
 *   lines  every repository on its own line in the row, so the row grows
 *          when the thread enters another one.
 */
export type RepoListStyle = 'hover' | 'lines';
export const REPO_LIST_STYLES: readonly RepoListStyle[] = ['hover', 'lines'];
export const DEFAULT_REPO_LIST_STYLE: RepoListStyle = 'hover';
export const REPO_LIST_STYLE_KEY = 'noisy-studio.repo-list-style';

const isStyle = (value: unknown): value is RepoListStyle => REPO_LIST_STYLES.includes(value as RepoListStyle);

function readPreference(): RepoListStyle {
  try {
    const saved = localStorage.getItem(REPO_LIST_STYLE_KEY);
    return isStyle(saved) ? saved : DEFAULT_REPO_LIST_STYLE;
  } catch {
    return DEFAULT_REPO_LIST_STYLE;
  }
}
const selected = ref<RepoListStyle>(readPreference());
function receivePreference(event: StorageEvent) {
  if (event.key === REPO_LIST_STYLE_KEY || event.key === null) {
    selected.value = isStyle(event.newValue) ? event.newValue : DEFAULT_REPO_LIST_STYLE;
  }
}
// The dashboard and the companion window share this local preference.
if (typeof window !== 'undefined') window.addEventListener('storage', receivePreference);
if (import.meta.hot) import.meta.hot.dispose(() => window.removeEventListener('storage', receivePreference));

export function useRepoListStyle() {
  function selectRepoListStyle(value: RepoListStyle) {
    if (!isStyle(value)) return;
    selected.value = value;
    try { localStorage.setItem(REPO_LIST_STYLE_KEY, value); } catch { /* Still usable for this session. */ }
  }
  return { repoListStyle: readonly(selected), selectRepoListStyle };
}
