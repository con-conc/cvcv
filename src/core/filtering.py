"""
Signal filtering and anti-aliasing module for displacement time series.

This module provides various filtering techniques to process displacement data,
including resampling, low-pass filtering, outlier removal, and anti-aliasing measures.
"""

import numpy as np
from scipy import signal, interpolate
from scipy.signal import butter, filtfilt, savgol_filter
from typing import Dict, List, Tuple, Optional, Any
import logging

from ..models.datatypes import TimeSeries

logger = logging.getLogger(__name__)


class SignalProcessor:
    """Signal processing and filtering for displacement time series."""

    def __init__(self, config: Dict):
        """Initialize with filtering configuration."""
        self.config = config['filtering']
        self.resample_config = self.config.get('resample', {})
        self.lowpass_config = self.config.get('lowpass', {})
        self.sg_config = self.config.get('sg', {})
        self.outlier_config = self.config.get('outlier', {})

        # Anti-aliasing configuration
        self.alias_config = config.get('aliasing_mitigation', {})

    def process_displacement_series(self, time_series: TimeSeries, fps: float) -> TimeSeries:
        """
        Process a displacement time series with full filtering pipeline.

        Args:
            time_series: Input time series data
            fps: Original sampling rate

        Returns:
            Processed time series
        """
        if len(time_series.t) < 2:
            return time_series

        processed_series = TimeSeries(
            t=time_series.t.copy(),
            disp=time_series.disp.copy()
        )

        logger.debug(f"Processing time series: {len(processed_series.t)} samples at {fps} fps")

        # Step 1: Remove outliers
        if self.outlier_config.get('zscore_thresh', 0) > 0:
            processed_series = self._remove_outliers(processed_series)

        # Step 2: Resample to higher frequency if requested
        if self.resample_config.get('enable', False):
            target_fps = self.resample_config.get('target_fps', fps)
            if target_fps > fps:
                processed_series = self._resample_series(processed_series, fps, target_fps)
                fps = target_fps  # Update fps for subsequent processing

        # Step 3: Pre-lowpass filtering (anti-aliasing)
        if self.alias_config.get('pre_lowpass', False) and self.lowpass_config.get('enable', False):
            processed_series = self._apply_lowpass_filter(processed_series, fps)

        # Step 4: Savitzky-Golay smoothing (alternative to lowpass)
        if self.sg_config.get('enable', False) and not self.lowpass_config.get('enable', False):
            processed_series = self._apply_savgol_filter(processed_series)

        # Step 5: Standard lowpass filtering
        elif self.lowpass_config.get('enable', False):
            processed_series = self._apply_lowpass_filter(processed_series, fps)

        processed_series.filtered = True
        processed_series.compute_magnitude()

        logger.debug(f"Filtered time series: {len(processed_series.t)} samples")
        return processed_series

    def _remove_outliers(self, time_series: TimeSeries) -> TimeSeries:
        """Remove outliers using z-score threshold."""
        thresh = self.outlier_config['zscore_thresh']

        if time_series.disp.ndim == 1:
            # 1D data
            z_scores = np.abs(signal.detrend(time_series.disp))
            z_scores = (z_scores - np.mean(z_scores)) / np.std(z_scores)
            valid_mask = z_scores < thresh
        else:
            # Multi-dimensional data - check magnitude
            disp_magnitude = np.linalg.norm(time_series.disp, axis=1)
            z_scores = np.abs(signal.detrend(disp_magnitude))
            z_scores = (z_scores - np.mean(z_scores)) / np.std(z_scores)
            valid_mask = z_scores < thresh

        if np.sum(valid_mask) < len(time_series.t) // 2:
            logger.warning("Too many outliers detected, skipping outlier removal")
            return time_series

        # Create cleaned series
        cleaned_series = TimeSeries(
            t=time_series.t[valid_mask],
            disp=time_series.disp[valid_mask]
        )

        logger.debug(f"Removed {np.sum(~valid_mask)} outliers")
        return cleaned_series

    def _resample_series(self, time_series: TimeSeries, old_fps: float, new_fps: float) -> TimeSeries:
        """Resample time series to new sampling rate using band-limited interpolation."""
        method = self.resample_config.get('method', 'cubic')

        # Create new time vector
        t_start, t_end = time_series.t[0], time_series.t[-1]
        new_sample_count = int((t_end - t_start) * new_fps) + 1
        new_t = np.linspace(t_start, t_end, new_sample_count)

        # Interpolate displacement data
        if time_series.disp.ndim == 1:
            # 1D interpolation
            if method == 'cubic':
                f = interpolate.interp1d(time_series.t, time_series.disp, kind='cubic', bounds_error=False, fill_value='extrapolate')
            else:
                f = interpolate.interp1d(time_series.t, time_series.disp, kind='linear', bounds_error=False, fill_value='extrapolate')

            new_disp = f(new_t)
        else:
            # Multi-dimensional interpolation
            new_disp = np.zeros((len(new_t), time_series.disp.shape[1]))
            for i in range(time_series.disp.shape[1]):
                if method == 'cubic':
                    f = interpolate.interp1d(time_series.t, time_series.disp[:, i], kind='cubic', bounds_error=False, fill_value='extrapolate')
                else:
                    f = interpolate.interp1d(time_series.t, time_series.disp[:, i], kind='linear', bounds_error=False, fill_value='extrapolate')

                new_disp[:, i] = f(new_t)

        resampled_series = TimeSeries(t=new_t, disp=new_disp)
        logger.debug(f"Resampled from {old_fps:.1f} to {new_fps:.1f} fps")
        return resampled_series

    def _apply_lowpass_filter(self, time_series: TimeSeries, fps: float) -> TimeSeries:
        """Apply Butterworth lowpass filter."""
        cutoff_hz = self.lowpass_config['cutoff_hz']
        order = self.lowpass_config.get('order', 4)
        zero_phase = self.lowpass_config.get('zero_phase', True)

        nyquist = fps / 2
        if cutoff_hz >= nyquist:
            logger.warning(f"Cutoff frequency {cutoff_hz} >= Nyquist {nyquist}, skipping lowpass")
            return time_series

        # Design filter
        sos = butter(order, cutoff_hz / nyquist, btype='low', output='sos')

        # Apply filter
        if time_series.disp.ndim == 1:
            if zero_phase:
                filtered_disp = signal.sosfiltfilt(sos, time_series.disp)
            else:
                filtered_disp = signal.sosfilt(sos, time_series.disp)
        else:
            filtered_disp = np.zeros_like(time_series.disp)
            for i in range(time_series.disp.shape[1]):
                if zero_phase:
                    filtered_disp[:, i] = signal.sosfiltfilt(sos, time_series.disp[:, i])
                else:
                    filtered_disp[:, i] = signal.sosfilt(sos, time_series.disp[:, i])

        filtered_series = TimeSeries(t=time_series.t.copy(), disp=filtered_disp)
        logger.debug(f"Applied lowpass filter: {cutoff_hz} Hz cutoff")
        return filtered_series

    def _apply_savgol_filter(self, time_series: TimeSeries) -> TimeSeries:
        """Apply Savitzky-Golay smoothing filter."""
        window_length = self.sg_config['window_length']
        polyorder = self.sg_config.get('polyorder', 3)

        # Ensure window length is valid
        if window_length >= len(time_series.t):
            window_length = len(time_series.t) - 1
            if window_length % 2 == 0:
                window_length -= 1

        if window_length < polyorder + 1:
            logger.warning("Savitzky-Golay window too small, skipping")
            return time_series

        # Apply filter
        if time_series.disp.ndim == 1:
            filtered_disp = savgol_filter(time_series.disp, window_length, polyorder)
        else:
            filtered_disp = np.zeros_like(time_series.disp)
            for i in range(time_series.disp.shape[1]):
                filtered_disp[:, i] = savgol_filter(time_series.disp[:, i], window_length, polyorder)

        filtered_series = TimeSeries(t=time_series.t.copy(), disp=filtered_disp)
        logger.debug(f"Applied Savitzky-Golay filter: window={window_length}, order={polyorder}")
        return filtered_series

    def apply_notch_filter(self, time_series: TimeSeries, fps: float, notch_freqs: List[float], Q: float = 30) -> TimeSeries:
        """Apply notch filters to remove specific frequencies."""
        if not notch_freqs:
            return time_series

        filtered_data = time_series.disp.copy()
        nyquist = fps / 2

        for freq in notch_freqs:
            if freq >= nyquist:
                continue

            # Design notch filter
            b, a = signal.iirnotch(freq, Q, fps)

            # Apply filter
            if filtered_data.ndim == 1:
                filtered_data = signal.filtfilt(b, a, filtered_data)
            else:
                for i in range(filtered_data.shape[1]):
                    filtered_data[:, i] = signal.filtfilt(b, a, filtered_data[:, i])

        filtered_series = TimeSeries(t=time_series.t.copy(), disp=filtered_data)
        logger.debug(f"Applied notch filters at {notch_freqs} Hz")
        return filtered_series

    def apply_band_reject(self, time_series: TimeSeries, fps: float, reject_bands: List[Tuple[float, float]]) -> TimeSeries:
        """Apply band-reject filters for harmonic rejection."""
        if not reject_bands:
            return time_series

        filtered_data = time_series.disp.copy()
        nyquist = fps / 2

        for low_freq, high_freq in reject_bands:
            if high_freq >= nyquist:
                continue

            # Design band-stop filter
            sos = butter(4, [low_freq / nyquist, high_freq / nyquist], btype='bandstop', output='sos')

            # Apply filter
            if filtered_data.ndim == 1:
                filtered_data = signal.sosfiltfilt(sos, filtered_data)
            else:
                for i in range(filtered_data.shape[1]):
                    filtered_data[:, i] = signal.sosfiltfilt(sos, filtered_data[:, i])

        filtered_series = TimeSeries(t=time_series.t.copy(), disp=filtered_data)
        logger.debug(f"Applied band-reject filters: {reject_bands}")
        return filtered_series