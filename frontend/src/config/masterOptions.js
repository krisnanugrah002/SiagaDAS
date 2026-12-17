export const DAS_OPTIONS = [
  { das_id: 'DAS1', das_name: 'DAS Batang Arau', shortLabel: 'DAS 1' },
  { das_id: 'DAS2', das_name: 'DAS Batang Kuranji', shortLabel: 'DAS 2' },
  { das_id: 'DAS3', das_name: 'DAS Batang Anai', shortLabel: 'DAS 3' },
];

export const NAGARI_LABELS = {
  'NGR-01': 'Nagari Indarung',
  'NGR-02': 'Nagari Banda Buat',
  'NGR-03': 'Nagari Lubuk Begalung Nan XX',
  'NGR-04': 'Nagari Mata Air',
  'NGR-05': 'Nagari Seberang Palinggam',
  'NGR-06': 'Nagari Batang Arau',
  'NGR-07': 'Nagari Lambung Bukit',
  'NGR-08': 'Nagari Limau Manis',
  'NGR-09': 'Nagari Gunung Sarik',
  'NGR-10': 'Nagari Kuranji',
  'NGR-11': 'Nagari Surau Gadang',
  'NGR-12': 'Nagari Ulak Karang Selatan',
  'NGR-13': 'Nagari Silaiang Bawah',
  'NGR-14': 'Nagari Singgalang',
  'NGR-15': 'Nagari Guguak',
  'NGR-16': 'Nagari Kayu Tanam',
  'NGR-17': 'Nagari Lubuk Alung',
  'NGR-18': 'Nagari Kataping',
};

export function extractNagariOptionsFromStations(stations = [], selectedDasId = '') {
  if (!stations || stations.length === 0) {
    return Object.entries(NAGARI_LABELS).map(([nagari_id, nagari_name]) => ({
      nagari_id,
      das_id: '',
      nagari_name,
    }));
  }
  const seen = new Map();
  stations.forEach((st) => {
    if (selectedDasId && st.das_id !== selectedDasId) return;
    if (!st.nagari_id || seen.has(st.nagari_id)) return;
    seen.set(st.nagari_id, {
      nagari_id: st.nagari_id,
      das_id: st.das_id,
      nagari_name: st.nagari_name || NAGARI_LABELS[st.nagari_id] || st.nagari_id,
    });
  });
  return Array.from(seen.values()).sort((a, b) => a.nagari_id.localeCompare(b.nagari_id));
}
