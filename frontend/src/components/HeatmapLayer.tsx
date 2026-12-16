import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { useMap } from "react-leaflet";
import type { HeatmapResponse } from "../api/types";
import { cellAt, renderFrames } from "../lib/heatmap";
import { levelColor, levelLabel } from "../lib/risk";

interface Props {
  data: HeatmapResponse;
  hour: number;
}

const PANE = "heatmap";

function describeCell(data: HeatmapResponse, cell: number, hour: number): string {
  const level = data.levels[cell]?.[hour] ?? -1;
  if (level < 0) return "No forecast";
  const wind = data.wind_mph[cell]?.[hour];
  const rain = data.rain_in_hr[cell]?.[hour];
  const snow = data.snow_in_hr[cell]?.[hour];
  return (
    `<b style="color:${levelColor(level)}">${levelLabel(level)}</b><br>` +
    `Wind ${wind?.toFixed(0)} mph &middot; Rain ${rain?.toFixed(2)} in/hr &middot; Snow ${snow?.toFixed(2)} in/hr`
  );
}

/**
 * Corridor risk grid as a single image overlay. All 49 hourly frames are drawn up front,
 * so a slider change is one `setUrl` call and never re-renders React map layers.
 */
export function HeatmapLayer({ data, hour }: Props) {
  const map = useMap();
  const frames = useMemo(() => renderFrames(data), [data]);
  const overlayRef = useRef<L.ImageOverlay | null>(null);
  const hourRef = useRef(hour);
  hourRef.current = hour;

  useEffect(() => {
    if (!map.getPane(PANE)) {
      const pane = map.createPane(PANE);
      pane.style.zIndex = "350"; // above tiles, below route lines and markers
      pane.style.pointerEvents = "none";
    }
    const bounds = L.latLngBounds(
      [data.bounds.south, data.bounds.west],
      [data.bounds.north, data.bounds.east],
    );
    const overlay = L.imageOverlay(frames[hourRef.current] ?? "", bounds, {
      pane: PANE,
      className: "heatmap-image",
      interactive: false,
    }).addTo(map);
    overlayRef.current = overlay;

    const tip = L.tooltip({ direction: "top", offset: [0, -10], className: "heat-tip", opacity: 0.95 });
    let frame = 0;
    // A checkpoint popup has the user's attention; keep the cell readout out of its way.
    let popupOpen = false;
    const onPopupOpen = () => {
      popupOpen = true;
      tip.remove();
    };
    const onPopupClose = () => {
      popupOpen = false;
    };
    const onMove = (e: L.LeafletMouseEvent) => {
      cancelAnimationFrame(frame);
      if (popupOpen) return;
      frame = requestAnimationFrame(() => {
        const cell = cellAt(data, e.latlng.lat, e.latlng.lng);
        if (cell < 0) {
          tip.remove();
          return;
        }
        tip.setLatLng(e.latlng).setContent(describeCell(data, cell, hourRef.current));
        if (!map.hasLayer(tip)) tip.addTo(map);
      });
    };
    const onOut = () => {
      cancelAnimationFrame(frame);
      tip.remove();
    };
    map.on("mousemove", onMove);
    map.on("mouseout", onOut);
    map.on("popupopen", onPopupOpen);
    map.on("popupclose", onPopupClose);

    return () => {
      cancelAnimationFrame(frame);
      map.off("mousemove", onMove);
      map.off("mouseout", onOut);
      map.off("popupopen", onPopupOpen);
      map.off("popupclose", onPopupClose);
      tip.remove();
      overlay.remove();
      overlayRef.current = null;
    };
  }, [map, data, frames]);

  useEffect(() => {
    const url = frames[hour];
    if (url) overlayRef.current?.setUrl(url);
  }, [hour, frames]);

  return null;
}
