import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";

const US_CENTER: [number, number] = [39.5, -98.35];
const TILES = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
const pin = L.divIcon({ className: "", html: '<div style="width:18px;height:18px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:#0b7a75;border:2px solid #fff;box-shadow:0 1px 4px #0006"></div>', iconSize: [18, 18], iconAnchor: [9, 18] });

function useMap(height: number, onReady: (map: L.Map) => void) {
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  useEffect(() => {
    if (!element.current) return;
    const instance = L.map(element.current, { zoomControl: true, attributionControl: true }).setView(US_CENTER, 4);
    L.tileLayer(TILES, { maxZoom: 19, attribution: ATTRIBUTION }).addTo(instance);
    map.current = instance;
    onReady(instance);
    return () => { instance.remove(); map.current = null; };
  }, []);
  return { element, map, style: { height } };
}

/** Click or drag to place the listing's pin. */
export function PinMap({ latitude, longitude, onPick, height = 220 }: { latitude: number | null; longitude: number | null; onPick: (lat: number, lng: number) => void; height?: number }) {
  const marker = useRef<L.Marker | null>(null);
  const pick = useRef(onPick);
  pick.current = onPick;
  const { element, map, style } = useMap(height, (m) => {
    m.on("click", (e: L.LeafletMouseEvent) => pick.current(e.latlng.lat, e.latlng.lng));
  });
  useEffect(() => {
    const m = map.current;
    if (!m) return;
    if (latitude == null || longitude == null) { marker.current?.remove(); marker.current = null; return; }
    const at: [number, number] = [latitude, longitude];
    if (!marker.current) {
      marker.current = L.marker(at, { icon: pin, draggable: true }).addTo(m);
      marker.current.on("dragend", () => { const p = marker.current!.getLatLng(); pick.current(p.lat, p.lng); });
    } else marker.current.setLatLng(at);
    m.setView(at, Math.max(m.getZoom(), 15));
  }, [latitude, longitude, map]);
  return <div ref={element} style={style} className="z-0 overflow-hidden rounded border border-line" role="application" aria-label="Map: click to place the pin" />;
}

export interface MapListing { id: number; title: string; address_line: string; latitude: number | null; longitude: number | null; price: number; status: string }

/** Every listing that has a pin; clicking one opens it. */
export function ListingsMap({ listings, onOpen, height = 520 }: { listings: MapListing[]; onOpen: (id: number) => void; height?: number }) {
  const layer = useRef<L.LayerGroup | null>(null);
  const open = useRef(onOpen);
  open.current = onOpen;
  const { element, map, style } = useMap(height, (m) => { layer.current = L.layerGroup().addTo(m); });
  useEffect(() => {
    const m = map.current, group = layer.current;
    if (!m || !group) return;
    group.clearLayers();
    const placed = listings.filter((l) => l.latitude != null && l.longitude != null);
    for (const l of placed) {
      const marker = L.marker([l.latitude!, l.longitude!], { icon: pin, title: l.title }).addTo(group);
      const card = document.createElement("div");
      card.innerHTML = `<b></b><br><span></span><br><a href="#" style="color:#8a6d1f">Open</a>`;
      card.querySelector("b")!.textContent = l.title;
      card.querySelector("span")!.textContent = `$${Math.round(l.price / 100).toLocaleString()} · ${l.address_line}`;
      card.querySelector("a")!.addEventListener("click", (e) => { e.preventDefault(); open.current(l.id); });
      marker.bindPopup(card);
    }
    if (placed.length) m.fitBounds(L.latLngBounds(placed.map((l) => [l.latitude!, l.longitude!] as [number, number])), { padding: [40, 40], maxZoom: 15 });
  }, [listings, map]);
  return <div ref={element} style={style} className="z-0 overflow-hidden rounded-lg border border-line" role="application" aria-label="Map of listings" />;
}
