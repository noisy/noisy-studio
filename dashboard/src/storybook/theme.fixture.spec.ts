import { describe, expect, it } from "vitest";
import { checkTheme, errorsIn } from "../theme/checks";
import { activeValues, themeEntries } from "../theme/store";
import { THEME_STATES } from "./theme.fixture";

describe("theme states the stories show", () => {
  it.each(Object.keys(THEME_STATES))("%s: every theme in it is one the editor would accept", (key) => {
    const state = THEME_STATES[key];
    const shown = [activeValues(state), ...themeEntries(state).filter((t) => !t.builtIn).map((t) => t.values)];
    expect(shown.flatMap((v) => errorsIn(checkTheme(v)).map((i) => i.message))).toEqual([]);
  });
});
