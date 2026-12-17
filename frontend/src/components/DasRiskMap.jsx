import { useEffect, useRef } from 'react';
import L from 'leaflet';

function resolveStationMarkerColor(station) {
  if (station.health_status === 'OFFLINE') return '#E76F51';
  if (station.health_status === 'FLATLINE') return '#EE8959';
  if (station.health_status === 'MAINTENANCE') return '#E9C46A';
  if (station.latest_level === 'AWAS') return '#E76F51';
  if (station.latest_level === 'SIAGA') return '#F4A261';
  if (station.latest_level === 'WASPADA') return '#E9C46A';
  return '#2A9D8F';
}

export function DasRiskMap({
  stations = [],
  sirens = [],
  selectedStationCode = null,
  onSelectStation,
  heightClass = 'min-h-[320px]',
  resizeKey = null,
}) {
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
    if (!map) return;
    const timer = setTimeout(() => {
      map.invalidateSize();
    }, 60);
    return () => clearTimeout(timer);
  }, [resizeKey]);

  useEffect(() => {
    const map = mapRef.current;
    const layerGroup = layerGroupRef.current;
    if (!map || !layerGroup) return;

    layerGroup.clearLayers();
    const bounds = [];

    stations.forEach((station) => {
      if (station.latitude == null || station.longitude == null) return;
      const latLng = [station.latitude, station.longitude];
      bounds.push(latLng);

      const isSelected = station.station_code === selectedStationCode;
      const fillColor = resolveStationMarkerColor(station);

      const marker = L.circleMarker(latLng, {
        radius: isSelected ? 10 : 8,
        fillColor,
        color: isSelected ? '#264653' : '#FFFFFF',
        weight: isSelected ? 3 : 2,
        opacity: 1,
        fillOpacity: 1,
      });

      const statusTag =
        station.health_status !== 'ONLINE'
          ? station.health_status
          : station.latest_level || 'NORMAL';

      marker.bindTooltip(`${station.station_code} · ${station.station_name} (${statusTag})`, {
        direction: 'top',
        offset: [0, -6],
      });

      marker.on('click', () => {
        if (onSelectStation) {
          onSelectStation(station.station_code);
        }
      });

      marker.addTo(layerGroup);
    });

    sirens.forEach((siren) => {
      if (siren.latitude == null || siren.longitude == null) return;
      const latLng = [siren.latitude, siren.longitude];
      bounds.push(latLng);

      const sirenBg = siren.online_status === 'ONLINE' ? '#264653' : '#64748B';
      const sirenIcon = L.divIcon({
        className: 'siagadas-siren-marker',
        html: `<div style="width:12px;height:12px;background:${sirenBg};border:2px solid #FFFFFF;"></div>`,
        iconSize: [12, 12],
        iconAnchor: [6, 6],
      });

      const marker = L.marker(latLng, { icon: sirenIcon });
      marker.bindTooltip(
        `${siren.siren_id} · ${siren.siren_name} (${siren.online_status})`,
        {
          direction: 'top',
          offset: [0, -6],
        }
      );
      marker.addTo(layerGroup);
    });

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 13 });
    }
  }, [stations, sirens, selectedStationCode, onSelectStation]);

  return (
    <div
      ref={containerRef}
      className={`w-full h-full ${heightClass} z-0`}
      aria-label="Peta Status DAS OpenStreetMap"
    />
  );
}
