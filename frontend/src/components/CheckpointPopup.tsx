import { Popup } from "react-leaflet";
import type { Checkpoint } from "../api/types";
import { formatDateTime, formatDuration } from "../lib/format";
import { levelColor, levelLabel } from "../lib/risk";

interface Props {
  routeName: string;
  checkpoint: Checkpoint;
  onClose: () => void;
}

export function CheckpointPopup({ routeName, checkpoint: cp, onClose }: Props) {
  const wx = cp.weather;
  return (
    <Popup position={[cp.lat, cp.lon]} eventHandlers={{ remove: onClose }} autoPanPadding={[40, 40]}>
      <div className="cp-popup">
        <div className="cp-popup__head">
          <span className="level-chip" style={{ background: levelColor(cp.level) }}>
            {levelLabel(cp.level)}
          </span>
          <span>
            {routeName} &middot; mile {cp.mile.toLocaleString()}
          </span>
        </div>
        <table>
          <tbody>
            <tr>
              <th>ETA</th>
              <td>{formatDateTime(cp.eta)}</td>
            </tr>
            <tr>
              <th>Driving so far</th>
              <td>{formatDuration(cp.driving_s)}</td>
            </tr>
            {wx ? (
              <>
                <tr>
                  <th>Wind / gust</th>
                  <td>
                    {wx.wind_mph.toFixed(0)} / {wx.gust_mph.toFixed(0)} mph
                  </td>
                </tr>
                <tr>
                  <th>Rain</th>
                  <td>{wx.rain_in_hr.toFixed(2)} in/hr</td>
                </tr>
                <tr>
                  <th>Snow</th>
                  <td>{wx.snow_in_hr.toFixed(2)} in/hr</td>
                </tr>
                <tr>
                  <th>Forecast hour</th>
                  <td>ending {formatDateTime(wx.time)}</td>
                </tr>
              </>
            ) : null}
            <tr>
              <th>Counts for</th>
              <td>{cp.segment_mi.toFixed(1)} mi of route</td>
            </tr>
          </tbody>
        </table>
        {cp.reasons.length > 0 && (
          <p className="cp-popup__why">
            <b>Why:</b> {cp.reasons.join("; ")}
          </p>
        )}
      </div>
    </Popup>
  );
}
