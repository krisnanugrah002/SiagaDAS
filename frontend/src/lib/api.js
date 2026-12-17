const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';
const TOKEN_STORAGE_KEY = 'siagadas_access_token';

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearStoredToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

export async function apiFetch(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    ...(options.headers || {}),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  let payload = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    payload = await response.json();
  }

  if (!response.ok) {
    const message =
      payload?.error?.message ||
      payload?.detail ||
      `Permintaan gagal dengan status ${response.status}.`;
    const err = new Error(message);
    err.status = response.status;
    err.code = payload?.error?.code || 'REQUEST_FAILED';
    throw err;
  }

  return payload;
}

export function loginRequest({ username, password }) {
  return apiFetch('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
}

export function fetchMeRequest() {
  return apiFetch('/auth/me', {
    method: 'GET',
  });
}

export function fetchSensorsRequest() {
  return apiFetch('/sensors', {
    method: 'GET',
  });
}

export function fetchStationMaintenanceRequest(stationCode) {
  return apiFetch(`/sensors/${encodeURIComponent(stationCode)}/maintenance`, {
    method: 'GET',
  });
}

function buildQueryString(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value));
    }
  });
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

export function fetchAlertsRequest(params = {}) {
  return apiFetch(`/alerts${buildQueryString(params)}`, {
    method: 'GET',
  });
}

export function fetchAlertDetailRequest(alertId) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}`, {
    method: 'GET',
  });
}

export function confirmAlertRequest(alertId, payload = {}) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/confirm`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function rejectAlertRequest(alertId, payload = {}) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/reject`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function cancelFalseAlarmRequest(alertId, reason) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/cancel-false-alarm`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
}

export function fetchUpstreamReportsRequest(params = {}) {
  return apiFetch(`/upstream-reports${buildQueryString(params)}`, {
    method: 'GET',
  });
}

export function createUpstreamReportRequest(payload) {
  return apiFetch('/upstream-reports', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function verifyUpstreamReportRequest(reportId, reason = null) {
  return apiFetch(`/upstream-reports/${encodeURIComponent(reportId)}/verify`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {}),
  });
}

export function rejectUpstreamReportRequest(reportId, reason = null) {
  return apiFetch(`/upstream-reports/${encodeURIComponent(reportId)}/reject`, {
    method: 'POST',
    body: JSON.stringify(reason ? { reason } : {}),
  });
}

export function triggerManualAlertRequest(payload) {
  return apiFetch('/alerts/manual', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchAlertDeliveriesRequest(alertId, params = {}) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/deliveries${buildQueryString(params)}`, {
    method: 'GET',
  });
}

export function retryFailedDeliveriesRequest(alertId, deliveryIds = null) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/deliveries/retry-failed`, {
    method: 'POST',
    body: JSON.stringify(deliveryIds ? { delivery_ids: deliveryIds } : {}),
  });
}

export function sendFalseAlarmClarificationRequest(alertId) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/send-clarification`, {
    method: 'POST',
  });
}

export function fetchVolunteerAssistanceRequest(alertId) {
  return apiFetch(`/alerts/${encodeURIComponent(alertId)}/volunteer-assistance`, {
    method: 'GET',
  });
}

export function fetchMessageTemplatesRequest(params = {}) {
  return apiFetch(`/templates${buildQueryString(params)}`, {
    method: 'GET',
  });
}

export function createMessageTemplateRequest(payload) {
  return apiFetch('/templates', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateMessageTemplateRequest(templateId, payload) {
  return apiFetch(`/templates/${encodeURIComponent(templateId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}
