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
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const headers = {
    Accept: 'application/json',
    ...(!isFormData ? { 'Content-Type': 'application/json' } : {}),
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

export function fetchResidentsRequest(params = {}) {
  return apiFetch(`/residents${buildQueryString(params)}`, { method: 'GET' });
}

export function createResidentRequest(payload) {
  return apiFetch('/residents', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateResidentRequest(residentId, payload) {
  return apiFetch(`/residents/${encodeURIComponent(residentId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteResidentRequest(residentId) {
  return apiFetch(`/residents/${encodeURIComponent(residentId)}`, {
    method: 'DELETE',
  });
}

export async function exportResidentsCsvRequest(params = {}) {
  const token = getStoredToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  const response = await fetch(`${API_BASE_URL}/residents/export.csv${buildQueryString(params)}`, {
    method: 'GET',
    headers,
  });
  if (!response.ok) {
    throw new Error(`Gagal mengekspor CSV penduduk (status ${response.status}).`);
  }
  return response.blob();
}

export function importResidentsCsvRequest(file) {
  const formData = new FormData();
  formData.append('file', file);
  return apiFetch('/residents/import', {
    method: 'POST',
    body: formData,
  });
}

export function fetchCriticalAssetsRequest(params = {}) {
  return apiFetch(`/critical-assets${buildQueryString(params)}`, { method: 'GET' });
}

export function createCriticalAssetRequest(payload) {
  return apiFetch('/critical-assets', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateCriticalAssetRequest(assetId, payload) {
  return apiFetch(`/critical-assets/${encodeURIComponent(assetId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteCriticalAssetRequest(assetId) {
  return apiFetch(`/critical-assets/${encodeURIComponent(assetId)}`, {
    method: 'DELETE',
  });
}

export function fetchEligibleVolunteersRequest(params = {}) {
  return apiFetch(`/volunteer-assignments/volunteers${buildQueryString(params)}`, { method: 'GET' });
}

export function fetchVolunteerAssignmentsRequest(params = {}) {
  return apiFetch(`/volunteer-assignments${buildQueryString(params)}`, { method: 'GET' });
}

export function createVolunteerAssignmentRequest(payload) {
  return apiFetch('/volunteer-assignments', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateVolunteerAssignmentRequest(assignmentId, payload) {
  return apiFetch(`/volunteer-assignments/${encodeURIComponent(assignmentId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteVolunteerAssignmentRequest(assignmentId) {
  return apiFetch(`/volunteer-assignments/${encodeURIComponent(assignmentId)}`, {
    method: 'DELETE',
  });
}

export function fetchAssemblyPointsRequest(params = {}) {
  return apiFetch(`/assembly-points${buildQueryString(params)}`, { method: 'GET' });
}

export function createAssemblyPointRequest(payload) {
  return apiFetch('/assembly-points', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateAssemblyPointRequest(assemblyPointId, payload) {
  return apiFetch(`/assembly-points/${encodeURIComponent(assemblyPointId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteAssemblyPointRequest(assemblyPointId) {
  return apiFetch(`/assembly-points/${encodeURIComponent(assemblyPointId)}`, {
    method: 'DELETE',
  });
}

export function fetchEvacuationRoutesRequest(params = {}) {
  return apiFetch(`/evacuation-routes${buildQueryString(params)}`, { method: 'GET' });
}

export function createEvacuationRouteRequest(payload) {
  return apiFetch('/evacuation-routes', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateEvacuationRouteRequest(routeId, payload) {
  return apiFetch(`/evacuation-routes/${encodeURIComponent(routeId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteEvacuationRouteRequest(routeId) {
  return apiFetch(`/evacuation-routes/${encodeURIComponent(routeId)}`, {
    method: 'DELETE',
  });
}

export async function fetchPublicNagariRequest(nagariSlug) {
  const response = await fetch(
    `${API_BASE_URL}/public/nagari/${encodeURIComponent(nagariSlug)}`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
    }
  );
  let payload = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    payload = await response.json();
  }
  if (!response.ok) {
    const message =
      payload?.error?.message ||
      payload?.detail ||
      `Informasi publik tidak ditemukan (status ${response.status}).`;
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }
  return payload;
}

export function fetchDrillsRequest(params = {}) {
  return apiFetch(`/drills${buildQueryString(params)}`, { method: 'GET' });
}

export function fetchDrillRecapRequest(params = {}) {
  return apiFetch(`/drills/recap${buildQueryString(params)}`, { method: 'GET' });
}

export function createDrillRequest(payload) {
  return apiFetch('/drills', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateDrillRequest(drillId, payload) {
  return apiFetch(`/drills/${encodeURIComponent(drillId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function fetchDrillAttendancesRequest(drillId) {
  return apiFetch(`/drills/${encodeURIComponent(drillId)}/attendances`, { method: 'GET' });
}

export function recordDrillAttendanceRequest(drillId, payload) {
  return apiFetch(`/drills/${encodeURIComponent(drillId)}/attendances`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchReadinessReportsRequest(params = {}) {
  return apiFetch(`/readiness-reports${buildQueryString(params)}`, { method: 'GET' });
}

export function createReadinessReportRequest(payload) {
  return apiFetch('/readiness-reports', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateReadinessReportRequest(reportId, payload) {
  return apiFetch(`/readiness-reports/${encodeURIComponent(reportId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------------
// Administrasi Akun, RBAC & Data Master Wilayah (FE-10 / FE-11)
// ---------------------------------------------------------------------------

export function fetchRolesRequest() {
  return apiFetch('/roles', { method: 'GET' });
}

export function updateRoleRequest(roleId, payload) {
  return apiFetch(`/roles/${encodeURIComponent(roleId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function fetchUsersRequest(params = {}) {
  return apiFetch(`/users${buildQueryString(params)}`, { method: 'GET' });
}

export function updateUserRequest(userId, payload) {
  return apiFetch(`/users/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function fetchDasListRequest(params = {}) {
  return apiFetch(`/das${buildQueryString(params)}`, { method: 'GET' });
}

export function fetchNagarisRequest(params = {}) {
  return apiFetch(`/nagaris${buildQueryString(params)}`, { method: 'GET' });
}

export function fetchDashboardSummaryRequest(params = {}) {
  return apiFetch(`/dashboard/summary${buildQueryString(params)}`, { method: 'GET' });
}

export function fetchDasSirensRequest(dasId) {
  return apiFetch(`/das/${encodeURIComponent(dasId)}/sirens`, { method: 'GET' });
}
