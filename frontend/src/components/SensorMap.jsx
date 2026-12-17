import { useEffect, useRef } from 'react';
import L from 'leaflet';

const HEALTH_MARKER_COLORS = {
  ONLINE: '#2A9D8F',
  MAINTENANCE: '#E9C46A',
  FLATLINE: '#EE8959',
  OFFLINE: '#E76F51',
};

export function SensorMap({ stations, selectedStationCode, onSelectStation }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerGroupRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) {
      return;
    }

    const map = L.map(containerRef.current, {
      center: [-0.955, 100.41],
      zoom: 12,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layerGroup = layerGroupRef.current;
    if (!map || !layerGroup) {
      return;
    }

    layerGroup.clearLayers();
    if (!stations || stations.length === 0) {
      return;
    }

    const bounds = [];

    stations.forEach((station) => {
      const latLng = [station.latitude, station.longitude];
      bounds.push(latLng);

      const isSelected = station.station_code === selectedStationCode;
      const fillColor = HEALTH_MARKER_COLORS[station.health_status] || '#E76F51';

      const marker = L.circleMarker(latLng, {
        radius: isSelected ? 10 : 8,
        fillColor,
        color: isSelected ? '#264653' : '#FFFFFF',
        weight: isSelected ? 3 : 2,
        opacity: 1,
        fillOpacity: 1,
      });

      marker.bindTooltip(
        `${station.station_code} · ${station.station_name} (${station.health_status})`,
        {
          direction: 'top',
          offset: [0, -6],
        }
      );

      marker.on('click', () => {
        if (onSelectStation) {
          onSelectStation(station.station_code);
        }
      });

      marker.addTo(layerGroup);
    });

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [32, 32], maxZoom: 13 });
    }
  }, [stations, selectedStationCode, onSelectStation]);

  return (
    <div
      ref={containerRef}
      className="w-full h-[320px] bg-canvas"
      aria-label="Peta sebaran titik sensor OpenStreetMap"
    />
  );
}
