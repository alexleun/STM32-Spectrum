# Design

## Peak selection

`find_next_peak(magnitudes, exclude_bins=(), ignore_dc=True, min_separation=3)`:

1. Exclude DC (`bin 0`) and bins within `min_separation` (default 3) of any
   marker already on the selected channel (suppresses Hann sidelobes around a
   previously marked main lobe).
2. Find strict local maxima (`value > left` and `value >= right`).
3. Return the candidate with the highest magnitude code (lowest bin on ties).
4. If no strict local maximum is unblocked (flat/noisy traces), fall back to
   the highest unblocked bin by magnitude.

GUI `_add_peak_marker` passes existing bins for the selected trace channel and
adds the next marker (up to 8). First click yields M1 at the global peak,
second click yields M2 at the second-highest distinct peak, etc. The status line
reports the new marker's frequency/dBFS.

## Tests

- `test_find_next_peak_returns_second_and_third_highest`: synthetic peaks at
  bins 100 (highest), 102 (close sidelobe, skipped), 110 (second-highest), 200
  (third-highest).
- `test_find_next_peak_flat_fallback`: flat spectrum still returns successive
  unmarked bins.
- GUI test: repeated Peak Marker clicks on a frame with peak at bin 205 and
  harmonic at bin 410 create M1=205, M2=410 with expected dB/delta.
