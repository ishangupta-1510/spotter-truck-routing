import type { LevelIndex } from "../api/types";

export interface LevelStyle {
  index: LevelIndex;
  label: string;
  color: string;
  /** Alpha used on the heatmap: calm cells stay faint so risky ones stand out. */
  heatAlpha: number;
}

export const LEVELS: readonly LevelStyle[] = [
  { index: 0, label: "Low", color: "#2e9e5b", heatAlpha: 0.16 },
  { index: 1, label: "Moderate", color: "#e3b505", heatAlpha: 0.45 },
  { index: 2, label: "High", color: "#f07c1a", heatAlpha: 0.55 },
  { index: 3, label: "Severe", color: "#d7301f", heatAlpha: 0.62 },
  { index: 4, label: "No Travel", color: "#6a1b9a", heatAlpha: 0.7 },
];

export const UNKNOWN_COLOR = "#9aa3ad";

export function levelStyle(level: number | null): LevelStyle | null {
  return level === null || level < 0 ? null : (LEVELS[level] ?? null);
}

export function levelColor(level: number | null): string {
  return levelStyle(level)?.color ?? UNKNOWN_COLOR;
}

export function levelLabel(level: number | null): string {
  return levelStyle(level)?.label ?? "Unknown";
}
