"""
Kinematics calculation module for computing velocity and acceleration from displacement.

This module implements various differentiation methods including central differences,
Savitzky-Golay derivatives, and band-limited FFT-based differentiation.
"""

import numpy as np
from scipy import signal
from scipy.signal import savgol_filter
from typing import Dict, List, Optional, Any
import logging

from ..models.datatypes import TimeSeries

logger = logging.getLogger(__name__)


class KinematicsCalculator:
    """Calculate velocity and acceleration from displacement time series."""

    def __init__(self, config: Dict):
        """Initialize with kinematics configuration."""
        self.config = config['derivatives']
        self.method = self.config.get('method', 'central')
        self.central_order = self.config.get('central_dt_order', 2)
        self.bandlimited_config = self.config.get('bandlimited', {})

        # Anti-aliasing settings
        self.alias_config = config.get('aliasing_mitigation', {})

    def compute_kinematics(self, displacement_series: TimeSeries, fps: float) -> TimeSeries:
        """
        Compute velocity and acceleration from displacement.

        Args:
            displacement_series: Input displacement time series
            fps: Sampling rate

        Returns:
            TimeSeries with velocity and acceleration computed
        """
        if len(displacement_series.t) < 3:
            logger.warning("Insufficient data points for derivative calculation")
            return displacement_series

        # Copy the input series
        result_series = TimeSeries(
            t=displacement_series.t.copy(),
            disp=displacement_series.disp.copy(),
            filtered=displacement_series.filtered
        )

        # Calculate derivatives based on method
        if self.method == 'central':
            vel, acc = self._central_differences(displacement_series, fps)
        elif self.method == 'savitzky_golay':
            vel, acc = self._savitzky_golay_derivatives(displacement_series, fps)
        elif self.method == 'bandlimited':
            vel, acc = self._bandlimited_derivatives(displacement_series, fps)
        else:
            logger.error(f"Unknown derivative method: {self.method}")
            return result_series

        result_series.vel = vel
        result_series.acc = acc

        # Apply post-processing anti-aliasing if enabled
        if self.alias_config.get('post_lowpass', False):
            result_series = self._apply_post_lowpass(result_series, fps)

        result_series.compute_magnitude()
        logger.debug(f"Computed kinematics using {self.method} method")
        return result_series

    def _central_differences(self, time_series: TimeSeries, fps: float) -> Tuple[np.ndarray, np.ndarray]:
        """Compute derivatives using central differences."""
        dt = 1.0 / fps
        disp = time_series.disp

        if disp.ndim == 1:
            # 1D case
            vel = np.gradient(disp, dt, edge_order=self.central_order)
            acc = np.gradient(vel, dt, edge_order=self.central_order)
        else:
            # Multi-dimensional case
            vel = np.zeros_like(disp)
            acc = np.zeros_like(disp)

            for i in range(disp.shape[1]):
                vel[:, i] = np.gradient(disp[:, i], dt, edge_order=self.central_order)
                acc[:, i] = np.gradient(vel[:, i], dt, edge_order=self.central_order)

        return vel, acc

    def _savitzky_golay_derivatives(self, time_series: TimeSeries, fps: float) -> Tuple[np.ndarray, np.ndarray]:
        """Compute derivatives using Savitzky-Golay filter derivatives."""
        # Use reasonable defaults for Savitzky-Golay
        window_length = min(21, len(time_series.t) // 4)
        if window_length % 2 == 0:
            window_length -= 1
        window_length = max(5, window_length)

        polyorder = min(3, window_length - 1)
        dt = 1.0 / fps

        disp = time_series.disp

        if disp.ndim == 1:
            # 1D case
            vel = savgol_filter(disp, window_length, polyorder, deriv=1, delta=dt)
            acc = savgol_filter(disp, window_length, polyorder, deriv=2, delta=dt)
        else:
            # Multi-dimensional case
            vel = np.zeros_like(disp)
            acc = np.zeros_like(disp)

            for i in range(disp.shape[1]):
                vel[:, i] = savgol_filter(disp[:, i], window_length, polyorder, deriv=1, delta=dt)
                acc[:, i] = savgol_filter(disp[:, i], window_length, polyorder, deriv=2, delta=dt)

        return vel, acc

    def _bandlimited_derivatives(self, time_series: TimeSeries, fps: float) -> Tuple[np.ndarray, np.ndarray]:
        """Compute derivatives using FFT-based band-limited differentiation."""
        dt = 1.0 / fps
        n = len(time_series.t)
        disp = time_series.disp

        # Frequency vector
        freqs = np.fft.fftfreq(n, dt)
        omega = 2 * np.pi * freqs

        # Apply tapering window
        taper = self.bandlimited_config.get('taper', 'hann')
        if taper == 'hann':
            window = np.hanning(n)
        elif taper == 'hamming':
            window = np.hamming(n)
        elif taper == 'blackman':
            window = np.blackman(n)
        else:
            window = np.ones(n)

        if disp.ndim == 1:
            # 1D case
            # Apply window
            windowed_disp = disp * window

            # FFT
            disp_fft = np.fft.fft(windowed_disp)

            # Differentiate in frequency domain
            vel_fft = 1j * omega * disp_fft
            acc_fft = (1j * omega) ** 2 * disp_fft

            # Apply notch filters if specified
            notch_freqs = self.bandlimited_config.get('notch_hz', [])
            if notch_freqs:
                mask = self._create_notch_mask(freqs, notch_freqs, fps)
                vel_fft *= mask
                acc_fft *= mask

            # IFFT back to time domain
            vel = np.real(np.fft.ifft(vel_fft))
            acc = np.real(np.fft.ifft(acc_fft))

        else:
            # Multi-dimensional case
            vel = np.zeros_like(disp)
            acc = np.zeros_like(disp)

            for i in range(disp.shape[1]):
                # Apply window
                windowed_disp = disp[:, i] * window

                # FFT
                disp_fft = np.fft.fft(windowed_disp)

                # Differentiate in frequency domain
                vel_fft = 1j * omega * disp_fft
                acc_fft = (1j * omega) ** 2 * disp_fft

                # Apply notch filters if specified
                notch_freqs = self.bandlimited_config.get('notch_hz', [])
                if notch_freqs:
                    mask = self._create_notch_mask(freqs, notch_freqs, fps)
                    vel_fft *= mask
                    acc_fft *= mask

                # IFFT back to time domain
                vel[:, i] = np.real(np.fft.ifft(vel_fft))
                acc[:, i] = np.real(np.fft.ifft(acc_fft))

        return vel, acc

    def _create_notch_mask(self, freqs: np.ndarray, notch_freqs: List[float], fps: float) -> np.ndarray:
        """Create frequency mask for notch filtering."""
        mask = np.ones_like(freqs)
        nyquist = fps / 2

        for notch_freq in notch_freqs:
            if notch_freq >= nyquist:
                continue

            # Create notch around the frequency
            notch_width = 0.5  # Hz
            mask_indices = np.abs(np.abs(freqs) - notch_freq) < notch_width
            mask[mask_indices] = 0.0

        return mask

    def _apply_post_lowpass(self, time_series: TimeSeries, fps: float) -> TimeSeries:
        """Apply lowpass filtering to computed derivatives."""
        from .filtering import SignalProcessor

        # Create a temporary config for post-processing
        post_config = {
            'filtering': {
                'lowpass': {
                    'enable': True,
                    'cutoff_hz': min(15.0, fps / 4),  # Conservative cutoff
                    'order': 2,
                    'zero_phase': True
                }
            }
        }

        processor = SignalProcessor(post_config)

        # Filter velocity
        if time_series.vel is not None:
            vel_series = TimeSeries(t=time_series.t.copy(), disp=time_series.vel.copy())
            filtered_vel_series = processor._apply_lowpass_filter(vel_series, fps)
            time_series.vel = filtered_vel_series.disp

        # Filter acceleration
        if time_series.acc is not None:
            acc_series = TimeSeries(t=time_series.t.copy(), disp=time_series.acc.copy())
            filtered_acc_series = processor._apply_lowpass_filter(acc_series, fps)
            time_series.acc = filtered_acc_series.disp

        return time_series

    def estimate_dominant_frequency(self, time_series: TimeSeries, fps: float) -> float:
        """Estimate dominant frequency in the displacement signal."""
        if time_series.disp.ndim == 1:
            signal_data = time_series.disp
        else:
            # Use magnitude for multi-dimensional data
            signal_data = np.linalg.norm(time_series.disp, axis=1)

        # Remove DC component
        signal_data = signal_data - np.mean(signal_data)

        # Apply window
        windowed_signal = signal_data * np.hanning(len(signal_data))

        # FFT
        fft_signal = np.fft.fft(windowed_signal)
        freqs = np.fft.fftfreq(len(signal_data), 1.0 / fps)

        # Find peak in positive frequencies
        positive_freqs = freqs[:len(freqs)//2]
        positive_fft = np.abs(fft_signal[:len(freqs)//2])

        # Ignore very low frequencies (< 0.1 Hz)
        valid_indices = positive_freqs > 0.1
        if np.any(valid_indices):
            peak_idx = np.argmax(positive_fft[valid_indices])
            dominant_freq = positive_freqs[valid_indices][peak_idx]
        else:
            dominant_freq = 1.0  # Default

        return dominant_freq

    def validate_sampling_rate(self, time_series: TimeSeries, fps: float) -> Dict[str, Any]:
        """Validate if sampling rate is adequate for the signal content."""
        dominant_freq = self.estimate_dominant_frequency(time_series, fps)
        nyquist = fps / 2

        validation = {
            'dominant_frequency_hz': dominant_freq,
            'nyquist_frequency_hz': nyquist,
            'sampling_adequate': dominant_freq < nyquist / 4,  # Conservative check
            'recommended_min_fps': dominant_freq * 10,  # 10x oversampling
            'warnings': []
        }

        if dominant_freq > nyquist / 4:
            validation['warnings'].append(
                f"Dominant frequency ({dominant_freq:.1f} Hz) may be too close to Nyquist ({nyquist:.1f} Hz)"
            )

        if dominant_freq > nyquist / 2:
            validation['warnings'].append(
                f"Potential aliasing: dominant frequency ({dominant_freq:.1f} Hz) > Nyquist/2"
            )

        return validation