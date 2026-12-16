import type { HeatmapResponse } from "../api/types";
import { LEVELS } from "./risk";

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

const RGBA = LEVELS.map((l) => [...hexToRgb(l.color), Math.round(l.heatAlpha * 255)] as const);

/**
 * One PNG data URL per forecast hour, one pixel per grid cell.
 * Built once per heatmap response so moving the time slider only swaps an image URL.
 */
export function renderFrames(data: HeatmapResponse): string[] {
  const canvas = document.createElement("canvas");
  canvas.width = data.cols;
  canvas.height = data.rows;
  const ctx = canvas.getContext("2d");
  if (!ctx) return [];
  const image = ctx.createImageData(data.cols, data.rows);
  const frames: string[] = [];
  for (let h = 0; h < data.hours; h++) {
    data.levels.forEach((cell, i) => {
      const rgba = RGBA[cell[h] ?? -1];
      const o = i * 4;
      image.data[o] = rgba?.[0] ?? 0;
      image.data[o + 1] = rgba?.[1] ?? 0;
      image.data[o + 2] = rgba?.[2] ?? 0;
      image.data[o + 3] = rgba?.[3] ?? 0;
    });
    ctx.putImageData(image, 0, 0);
    frames.push(canvas.toDataURL("image/png"));
  }
  return frames;
}

function mercatorY(lat: number): number {
  return Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
}

/** Index of the grid cell under a point, or -1 outside the grid. Rows are even in Web Mercator. */
export function cellAt(data: HeatmapResponse, lat: number, lon: number): number {
  const { south, west, north, east } = data.bounds;
  if (lat < south || lat > north || lon < west || lon > east) return -1;
  const yN = mercatorY(north);
  const yS = mercatorY(south);
  const row = Math.min(data.rows - 1, Math.floor(((yN - mercatorY(lat)) / (yN - yS)) * data.rows));
  const col = Math.min(data.cols - 1, Math.floor(((lon - west) / (east - west)) * data.cols));
  return row * data.cols + col;
}

export function hourTime(data: HeatmapResponse, hour: number): Date {
  return new Date(new Date(data.start).getTime() + hour * 3_600_000);
}
