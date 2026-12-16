import { ref } from "vue";

/** The voices this person starred, kept in this browser like the other view
 *  preferences. Shared by every picker on the page, and by other windows of
 *  the same browser through the storage event. */
export const FAVOURITE_VOICES_KEY = "noisy-studio.favourite-voices";

function read(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(FAVOURITE_VOICES_KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((name): name is string => typeof name === "string") : [];
  } catch {
    return [];
  }
}

const favourites = ref<string[]>(read());
if (typeof window !== "undefined") {
  window.addEventListener("storage", event => { if (event.key === FAVOURITE_VOICES_KEY || event.key === null) favourites.value = read(); });
}

export function useFavouriteVoices() {
  const isFavourite = (name: string) => favourites.value.includes(name);
  function toggleFavourite(name: string) {
    favourites.value = isFavourite(name) ? favourites.value.filter(other => other !== name) : [...favourites.value, name];
    try { localStorage.setItem(FAVOURITE_VOICES_KEY, JSON.stringify(favourites.value)); } catch { /* this session only */ }
  }
  return { favourites, isFavourite, toggleFavourite };
}
