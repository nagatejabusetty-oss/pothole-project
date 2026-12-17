// Dark map with one coloured circle per pothole. Colour = severity; detected / rejected / fixed = grey-ish.
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import { Link } from "react-router-dom";
import { SEVERITY_HEX, STATUS_HEX } from "../colors";
import { STATUS_LABEL } from "./Badges";

function colour(p) {
  if (["detected", "rejected", "fixed"].includes(p.status)) return STATUS_HEX[p.status];
  return SEVERITY_HEX[p.severity_level] ?? STATUS_HEX[p.status];
}

function Recenter({ center }) {
  const map = useMap();
  map.setView(center);
  return null;
}

export default function PotholeMap({ potholes = [], center, zoom = 13, me = null, linkTo, className = "h-80" }) {
  return (
    <div className={`overflow-hidden rounded-xl border border-slate-800 ${className}`}>
      <MapContainer center={center} zoom={zoom} className="h-full w-full" scrollWheelZoom>
        <TileLayer
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
          subdomains="abcd"
          maxZoom={20}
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
