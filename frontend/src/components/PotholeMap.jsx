// Dark map with one coloured circle per pothole. Colour = severity; detected / rejected / fixed = grey-ish.
import { useEffect } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import { Link } from "react-router-dom";
import { SEVERITY_HEX, STATUS_HEX } from "../colors";
import { STATUS_LABEL } from "./Badges";

function colour(p) {
  if (["detected", "rejected", "fixed"].includes(p.status)) return STATUS_HEX[p.status];
  return SEVERITY_HEX[p.severity_level] ?? STATUS_HEX[p.status];
}

// Move the map only when the centre really changes (not on every reload: the user may have dragged it).
function Recenter({ center }) {
  const map = useMap();
  const [lat, lon] = center;
  useEffect(() => {
    map.setView([lat, lon]);
  }, [map, lat, lon]);
  return null;
}

export default function PotholeMap({ potholes = [], center, zoom = 13, me = null, linkTo, className = "h-80" }) {
  return (
    <div className={`overflow-hidden rounded-xl border border-slate-800 ${className}`}>
      <MapContainer center={center} zoom={zoom} className="h-full w-full" scrollWheelZoom>
        {/* Free OSM tiles (no API key), turned dark with a CSS filter (.dark-tiles in index.css) */}
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          className="dark-tiles"
          maxZoom={19}
        />
        <Recenter center={center} />
        {me && <CircleMarker center={me} radius={7} pathOptions={{ color: "#fff", fillColor: "#3b82f6", fillOpacity: 1, weight: 2 }} />}
        {potholes.map((p) => (
          <CircleMarker
            key={p.id}
            center={[p.lat, p.lon]}
            radius={p.status === "detected" ? 6 : 9}
            pathOptions={{ color: "#0f172a", weight: 1.5, fillColor: colour(p), fillOpacity: p.status === "detected" ? 0.6 : 0.95 }}
          >
            <Popup>
              <b>Pothole #{p.id}</b>
              <br />
              {STATUS_LABEL[p.status]} · {p.severity_level ?? "-"} severity · {p.vehicle_count} vehicles
              {linkTo && (
                <>
                  <br />
                  <Link to={linkTo(p)}>Open</Link>
                </>
              )}
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
