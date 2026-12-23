import { readFileSync } from "node:fs";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { percent, when } from "./api";
import { Effects, ScoreMeter } from "./ui";

afterEach(cleanup);

test("a score is never shown as certain", () => {
  expect([1, 0.9995, 0.999, 0.5, 0.025, 0.001, 0.0004, 0].map(percent)).toEqual([
    "over 99.9%", "over 99.9%", "99.9%", "50.0%", "2.5%", "0.1%", "under 0.1%", "under 0.1%",
  ]);
});

test("times are UTC wherever the visitor is", () => {
  expect(when("2013-06-24T22:07:00")).toBe("24 Jun 2013, 22:07");
  expect(when("2013-06-24T22:07:00Z")).toBe("24 Jun 2013, 22:07");
  expect(when("2013-06-25T03:37:00+05:30")).toBe("24 Jun 2013, 22:07");
  expect(when("2013-06-24", "day")).toBe("24 Jun");
});

test("a score exactly at the threshold is flagged, as in the scorer", () => {
  render(<ScoreMeter score={0.025} threshold={0.025} />);
  expect(screen.getByText("Flagged")).toBeTruthy();
});

test("effects say their direction in words, not only in colour", () => {
  render(<Effects effects={[
    { feature: "a", title: "A", text: "Large amount", effect: 2 },
    { feature: "b", title: "B", text: "Usual time", effect: -1 },
    { feature: "c", title: "C", text: "No effect", effect: 0.001 },
  ]} />);
  expect(screen.getByText("Large amount").textContent).toBe("Large amount, raised the score");
  expect(screen.getByText("Usual time").textContent).toBe("Usual time, lowered the score");
  expect(screen.queryByText("No effect")).toBeNull();
});

test("an alert without reasons says so", () => {
  render(<Effects effects={[]} />);
  expect(screen.getByText("No reasons are stored for this alert.")).toBeTruthy();
});

// WCAG asks for a contrast of 4.5 for text and 3 for marks.
const css = readFileSync("src/styles.css", "utf8");
test.each([["light", ":root {"], ["dark", ':root[data-theme="dark"] {']])("%s colours are readable", (_, start) => {
  const block = css.slice(css.indexOf(start)).split("}")[0];
  const colours = Object.fromEntries([...block.matchAll(/--([a-z]+): (#\w{6})/g)].map((m) => [m[1], m[2]]));
  const light = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a: string, b: string) => {
    const [low, high] = [light(colours[a]), light(colours[b])].sort((x, y) => x - y);
    return (high + 0.05) / (low + 0.05);
  };
  for (const back of ["page", "surface", "hover"]) {
    for (const text of ["ink", "muted", "accent", "danger", "ok"]) {
      expect(contrast(text, back), `${text} on ${back}`).toBeGreaterThanOrEqual(4.5);
    }
  }
  for (const mark of ["mark", "raise", "lower"]) {
    expect(contrast(mark, "surface"), mark).toBeGreaterThanOrEqual(3);
  }
});
