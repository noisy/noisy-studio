import { beforeEach, describe, expect, it } from 'vitest';
import { DEFAULT_REPO_LIST_STYLE, REPO_LIST_STYLE_KEY, useRepoListStyle } from './useRepoListStyle';

const { repoListStyle, selectRepoListStyle } = useRepoListStyle();
beforeEach(() => { selectRepoListStyle(DEFAULT_REPO_LIST_STYLE); localStorage.clear(); });

describe('repository list style', () => {
  it('starts on hover, and a choice reaches every list and is remembered', () => {
    const otherList = useRepoListStyle();
    const before = repoListStyle.value;

    selectRepoListStyle('lines');

    expect([before, otherList.repoListStyle.value, localStorage.getItem(REPO_LIST_STYLE_KEY)]).toEqual(['hover', 'lines', 'lines']);
  });

  it('follows the other window, and an unknown value falls back to hover', () => {
    window.dispatchEvent(new StorageEvent('storage', { key: REPO_LIST_STYLE_KEY, newValue: 'lines' }));
    const followed = repoListStyle.value;
    window.dispatchEvent(new StorageEvent('storage', { key: REPO_LIST_STYLE_KEY, newValue: 'cards' }));

    expect([followed, repoListStyle.value]).toEqual(['lines', 'hover']);
  });
});
