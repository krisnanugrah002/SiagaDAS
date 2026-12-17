import { useEffect, useRef } from 'react';
import L from 'leaflet';

const ROUTE_STYLES = {
  LAYAK: { color: '#2A9D8F', dashArray: null },
  PERLU_PERBAIKAN: { color: '#E9C46A', dashArray: null },
  TERPUTUS: { color: '#E76F51', dashArray: '8 6' },
};

function geoJsonToLatLngs(geojsonGeom) {
  if (!geojsonGeom || !Array.isArray(geojsonGeom.coordinates)) return [];
  if (geojsonGeom.type === 'LineString') {
    return geojsonGeom.coordinates.map(([lng, lat]) => [lat, lng]);
  }
  if (geojsonGeom.type === 'MultiLineString') {
    return geojsonGeom.coordinates.map((seg) => seg.map(([lng, lat]) => [lat, lng]));
  }
  return [];
}

export function EvacuationMap({
  assemblyPoints = [],
  evacuationRoutes = [],
  stations = [],
  selectedAssemblyPointId = null,
  selectedRouteId = null,
  editorMode = null, // null | 'pin' | 'route'
  draftPinCoords = null, // [lat, lng]
  draftRouteCoords = [], // [[lng, lat], ...]
  isFullscreen = false,
  onSelectAssemblyPoint,
  onSelectRoute,
  onMapClick,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const staticLayerRef = useRef(null);
  const draftLayerRef = useRef(null);
  const onMapClickRef = useRef(onMapClick);
  const editorModeRef = useRef(editorMode);

  onMapClickRef.current = onMapClick;
  editorModeRef.current = editorMode;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [-0.953, 100.44],
      zoom: 12,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    staticLayerRef.current = L.layerGroup().addTo(map);
    draftLayerRef.current = L.layerGroup().addTo(map);

    map.on('click', (e) => {
      if (editorModeRef.current && onMapClickRef.current) {
        onMapClickRef.current(e.latlng.lat, e.latlng.lng);
      }
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      staticLayerRef.current = null;
      draftLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const timer = setTimeout(() => map.invalidateSize(), 120);
    return () => clearTimeout(timer);
  }, [isFullscreen]);

  // Render static layers (stations, routes, assembly points)
  useEffect(() => {
    const map = mapRef.current;
    const layer = staticLayerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    const bounds = [];

    // 1. Subtle sensor context dots
    stations.forEach((st) => {
      if (st.latitude == null || st.longitude == null) return;
      const latLng = [Number(st.latitude), Number(st.longitude)];
      L.circleMarker(latLng, {
        radius: 5,
        fillColor: '#5C6B73',
        color: '#FFFFFF',
        weight: 1.5,
        opacity: 0.9,
        fillOpacity: 0.8,
      })
        .bindTooltip(`Sensor ${st.station_code} · ${st.station_name}`, { direction: 'top' })
        .addTo(layer);
    });

    // 2. Evacuation Routes
    evacuationRoutes.forEach((route) => {
      const latLngs = geoJsonToLatLngs(route.geojson_geom);
      if (latLngs.length === 0) return;

      const styleCfg = ROUTE_STYLES[route.condition_status] || ROUTE_STYLES.LAYAK;
      const isSelected = route.route_id === selectedRouteId;

      const polyline = L.polyline(latLngs, {
        color: styleCfg.color,
        dashArray: styleCfg.dashArray,
        weight: isSelected ? 7 : 4.5,
        opacity: isSelected ? 1 : 0.88,
      });

      polyline.bindTooltip(
        `${route.route_name} (${route.condition_status}${route.estimated_minutes ? ` · ${route.estimated_minutes} mnt` : ''})`,
        { sticky: true }
      );
      polyline.on('click', (ev) => {
        if (editorModeRef.current) return;
        L.DomEvent.stopPropagation(ev);
        if (onSelectRoute) onSelectRoute(route.route_id);
      });
      polyline.addTo(layer);

      if (route.geojson_geom?.type === 'LineString') {
        latLngs.forEach((pt) => bounds.push(pt));
      } else {
        latLngs.forEach((seg) => seg.forEach((pt) => bounds.push(pt)));
      }
    });

    // 3. Assembly Points
    assemblyPoints.forEach((ap) => {
      const latLng = [Number(ap.latitude), Number(ap.longitude)];
      bounds.push(latLng);
      const isSelected = ap.assembly_point_id === selectedAssemblyPointId;

      const marker = L.circleMarker(latLng, {
        radius: isSelected ? 11 : 8,
        fillColor: '#2A9D8F',
        color: '#264653',
        weight: isSelected ? 3.5 : 2,
        opacity: 1,
        fillOpacity: 1,
      });

      marker.bindTooltip(
        `${ap.point_name}${ap.capacity != null ? ` (Kapasitas ${ap.capacity})` : ''}`,
        { direction: 'top', offset: [0, -6] }
      );
      marker.on('click', (ev) => {
        if (editorModeRef.current) return;
        L.DomEvent.stopPropagation(ev);
        if (onSelectAssemblyPoint) onSelectAssemblyPoint(ap.assembly_point_id);
      });
      marker.addTo(layer);
    });

    if (bounds.length > 0 && !editorModeRef.current) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 15 });
    }
  }, [
    assemblyPoints,
    evacuationRoutes,
    stations,
    selectedAssemblyPointId,
    selectedRouteId,
    onSelectAssemblyPoint,
    onSelectRoute,
  ]);

  // Render interactive editor draft layers
  useEffect(() => {
    const layer = draftLayerRef.current;
    if (!layer) return;
    layer.clearLayers();

    if (editorMode === 'pin' && draftPinCoords) {
      L.circleMarker(draftPinCoords, {
        radius: 10,
        fillColor: '#E76F51',
        color: '#264653',
        weight: 3,
        fillOpacity: 0.95,
      })
        .bindTooltip('Pin Titik Kumpul Baru', { permanent: true, direction: 'top' })
        .addTo(layer);
    }

    if (editorMode === 'route' && draftRouteCoords.length > 0) {
      const latLngs = draftRouteCoords.map(([lng, lat]) => [lat, lng]);
      if (latLngs.length >= 2) {
        L.polyline(latLngs, {
          color: '#264653',
          weight: 5,
          dashArray: '6 4',
        }).addTo(layer);
      }
      latLngs.forEach((pt, idx) => {
        L.circleMarker(pt, {
          radius: idx === 0 ? 7 : 5,
          fillColor: idx === 0 ? '#2A9D8F' : '#FFFFFF',
          color: '#264653',
          weight: 2,
          fillOpacity: 1,
        }).addTo(layer);
      });
    }
  }, [editorMode, draftPinCoords, draftRouteCoords]);

  return (
    <div
      ref={containerRef}
      className={`w-full bg-canvas ${
        isFullscreen ? 'h-[calc(100vh-140px)]' : 'h-[480px]'
      } ${editorMode ? 'cursor-crosshair' : ''}`}
      aria-label="Peta interaktif Leaflet OpenStreetMap jalur evakuasi dan titik kumpul"
    />
  );
}
