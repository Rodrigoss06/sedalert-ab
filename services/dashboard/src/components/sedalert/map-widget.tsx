"use client";
import { useRef, useCallback, useState } from "react";
import Map, { Layer, Source, Popup, type MapRef, NavigationControl } from "react-map-gl/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import type { MapMouseEvent } from "maplibre-gl";
import type { FeatureCollection, Feature, Point } from "geojson";

const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const DEFAULT_BOUNDS: [[number, number], [number, number]] = [[-71.2, -16.0], [-70.4, -15.0]];

interface ZoneFeature {
  subbasin_id: number;
  name: string;
  zone_class: 1 | 2 | 3 | 4;
  rusle_tha_year: number;
  lat: number;
  lng: number;
}

interface MapWidgetProps {
  zones?: ZoneFeature[];
  onZoneClick?: (zone: ZoneFeature) => void;
  selectedZoneId?: number | null;
  height?: string;
  interactive?: boolean;
}

const ZONE_COLORS: Record<number, string> = {
  1: "#2E8B57",
  2: "#D4A017",
  3: "#B22222",
  4: "#6B46C1",
};

export function MapWidget({
  zones = [],
  onZoneClick,
  selectedZoneId,
  height = "400px",
  interactive = true,
}: MapWidgetProps) {
  const mapRef = useRef<MapRef>(null);
  const [popup, setPopup] = useState<ZoneFeature | null>(null);

  const geojson: FeatureCollection<Point> = {
    type: "FeatureCollection",
    features: zones.map((z): Feature<Point> => ({
      type: "Feature",
      id: z.subbasin_id,
      geometry: { type: "Point", coordinates: [z.lng, z.lat] },
      properties: { ...z },
    })),
  };

  const handleClick = useCallback(
    (e: MapMouseEvent) => {
      const features = mapRef.current?.queryRenderedFeatures(e.point, { layers: ["zones-circles"] });
      if (features?.length) {
        const props = features[0].properties as ZoneFeature;
        setPopup(props);
        onZoneClick?.(props);
      }
    },
    [onZoneClick]
  );

  return (
    <div style={{ height }} className="rounded-lg overflow-hidden border border-border">
      <Map
        ref={mapRef}
        mapStyle={STYLE_URL}
        initialViewState={{ bounds: DEFAULT_BOUNDS, fitBoundsOptions: { padding: 20 } }}
        interactive={interactive}
        onClick={handleClick}
        attributionControl={false}
      >
        <NavigationControl position="top-right" />

        <Source id="zones" type="geojson" data={geojson}>
          {/* Halo for selected */}
          <Layer
            id="zones-halo"
            type="circle"
            paint={{
              "circle-radius": 20,
              "circle-color": [
                "case",
                ["==", ["get", "subbasin_id"], selectedZoneId ?? -1],
                "#FFFFFF",
                "transparent",
              ],
              "circle-opacity": 0.3,
            }}
          />
          {/* Main circles colored by zone_class */}
          <Layer
            id="zones-circles"
            type="circle"
            paint={{
              "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 8, 12, 14],
              "circle-color": [
                "match",
                ["get", "zone_class"],
                1, ZONE_COLORS[1],
                2, ZONE_COLORS[2],
                3, ZONE_COLORS[3],
                4, ZONE_COLORS[4],
                "#6B7280",
              ],
              "circle-stroke-width": ["case", ["==", ["get", "subbasin_id"], selectedZoneId ?? -1], 3, 1],
              "circle-stroke-color": "#FFFFFF",
            }}
          />
        </Source>

        {popup && (
          <Popup
            longitude={popup.lng}
            latitude={popup.lat}
            anchor="bottom"
            onClose={() => setPopup(null)}
            closeButton
            closeOnClick={false}
          >
            <div className="text-xs p-1 min-w-32">
              <p className="font-semibold">{popup.name}</p>
              <p>RUSLE: {popup.rusle_tha_year?.toFixed(1)} t/ha/año</p>
              <p>Clase: {["", "Bajo", "Medio", "Alto", "Crítico"][popup.zone_class]}</p>
            </div>
          </Popup>
        )}
      </Map>
    </div>
  );
}
