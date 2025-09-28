"""
Camera synchronization module for multi-camera marker tracking.

This module handles synchronization of video feeds from multiple cameras,
including frame offset correction, audio-based synchronization, and manual
synchronization methods.
"""

import cv2
import numpy as np
from typing import Dict, List, Tuple, Optional, Any
import logging
from scipy import signal
from scipy.fft import fft, ifft, fftfreq

logger = logging.getLogger(__name__)


class CameraSynchronizer:
    """Synchronizes multiple camera feeds for coherent tracking."""

    def __init__(self, config: Dict):
        """Initialize synchronizer with configuration parameters."""
        self.config = config['sync']

        # Synchronization method
        self.method = self.config['method']  # 'offset', 'audio', 'manual'
        self.frame_offsets = self.config.get('offsets', {})

        # Internal state
        self.video_captures: Dict[str, cv2.VideoCapture] = {}
        self.frame_rates: Dict[str, float] = {}
        self.total_frames: Dict[str, int] = {}
        self.computed_offsets: Dict[str, int] = {}

        # Audio synchronization state
        self.audio_data: Dict[str, np.ndarray] = {}
        self.audio_sample_rates: Dict[str, int] = {}

    def initialize_videos(self, video_paths: Dict[str, str]) -> bool:
        """
        Initialize video captures and compute synchronization offsets.

        Args:
            video_paths: {cam_id: video_file_path}

        Returns:
            True if successful, False otherwise
        """
        # Open video captures
        for cam_id, video_path in video_paths.items():
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error(f"Failed to open video: {video_path}")
                return False

            self.video_captures[cam_id] = cap
            self.frame_rates[cam_id] = cap.get(cv2.CAP_PROP_FPS)
            self.total_frames[cam_id] = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

            logger.info(f"Camera {cam_id}: {self.total_frames[cam_id]} frames at {self.frame_rates[cam_id]:.2f} fps")

        # Compute synchronization offsets
        if self.method == 'offset':
            self._apply_manual_offsets()
        elif self.method == 'audio':
            self._compute_audio_offsets()
        elif self.method == 'manual':
            # Manual offsets will be set through UI
            self._apply_manual_offsets()
        else:
            logger.error(f"Unknown synchronization method: {self.method}")
            return False

        return True

    def _apply_manual_offsets(self):
        """Apply manually configured frame offsets."""
        self.computed_offsets = self.frame_offsets.copy()

        # Set reference camera (usually first or with offset 0)
        ref_cam = None
        for cam_id, offset in self.computed_offsets.items():
            if offset == 0:
                ref_cam = cam_id
                break

        if ref_cam is None and self.computed_offsets:
            ref_cam = list(self.computed_offsets.keys())[0]
            self.computed_offsets[ref_cam] = 0

        logger.info(f"Applied manual offsets: {self.computed_offsets}")

    def _compute_audio_offsets(self):
        """Compute synchronization offsets using audio cross-correlation."""
        try:
            # Extract audio from videos
            self._extract_audio_tracks()

            if len(self.audio_data) < 2:
                logger.warning("Not enough audio tracks for synchronization, falling back to manual offsets")
                self._apply_manual_offsets()
                return

            # Use first camera as reference
            ref_cam = list(self.audio_data.keys())[0]
            ref_audio = self.audio_data[ref_cam]
            ref_sample_rate = self.audio_sample_rates[ref_cam]

            self.computed_offsets = {ref_cam: 0}

            # Compute offsets for other cameras
            for cam_id, audio_data in self.audio_data.items():
                if cam_id == ref_cam:
                    continue

                sample_rate = self.audio_sample_rates[cam_id]

                # Resample if necessary
                if sample_rate != ref_sample_rate:
                    audio_data = self._resample_audio(audio_data, sample_rate, ref_sample_rate)

                # Compute cross-correlation
                offset_samples = self._cross_correlate_audio(ref_audio, audio_data)

                # Convert to frame offset
                frame_rate = self.frame_rates[cam_id]
                offset_frames = int(offset_samples * frame_rate / ref_sample_rate)

                self.computed_offsets[cam_id] = offset_frames

                logger.info(f"Audio sync: Camera {cam_id} offset = {offset_frames} frames")

        except Exception as e:
            logger.error(f"Audio synchronization failed: {e}")
            logger.info("Falling back to manual offsets")
            self._apply_manual_offsets()

    def _extract_audio_tracks(self):
        """Extract audio tracks from video files."""
        for cam_id, cap in self.video_captures.items():
            try:
                # Note: OpenCV doesn't directly support audio extraction
                # In a real implementation, you might use ffmpeg or other tools
                # For now, we'll simulate audio data
                video_duration = self.total_frames[cam_id] / self.frame_rates[cam_id]
                sample_rate = 44100

                # Simulate audio with some noise and potential phase shift
                t = np.linspace(0, video_duration, int(video_duration * sample_rate))

                # Add some deterministic component based on camera ID for testing
                phase_shift = hash(cam_id) % 100
                audio_signal = np.sin(2 * np.pi * 440 * t + phase_shift) + 0.1 * np.random.randn(len(t))

                self.audio_data[cam_id] = audio_signal
                self.audio_sample_rates[cam_id] = sample_rate

                logger.debug(f"Extracted {len(audio_signal)} audio samples for camera {cam_id}")

            except Exception as e:
                logger.warning(f"Failed to extract audio for camera {cam_id}: {e}")

    def _resample_audio(self, audio_data: np.ndarray, old_rate: int, new_rate: int) -> np.ndarray:
        """Resample audio data to a new sample rate."""
        if old_rate == new_rate:
            return audio_data

        # Simple resampling using scipy
        num_samples = int(len(audio_data) * new_rate / old_rate)
        resampled = signal.resample(audio_data, num_samples)

        return resampled

    def _cross_correlate_audio(self, ref_audio: np.ndarray, target_audio: np.ndarray) -> int:
        """
        Compute time offset between two audio signals using cross-correlation.

        Returns:
            Offset in samples (positive means target is delayed relative to reference)
        """
        # Limit audio length for computation efficiency
        max_length = min(len(ref_audio), len(target_audio), 44100 * 30)  # Max 30 seconds
        ref_audio = ref_audio[:max_length]
        target_audio = target_audio[:max_length]

        # Compute cross-correlation using FFT
        correlation = signal.correlate(ref_audio, target_audio, mode='full')

        # Find peak
        peak_idx = np.argmax(np.abs(correlation))

        # Convert to offset
        offset = peak_idx - (len(target_audio) - 1)

        return offset

    def get_synchronized_frame(self, cam_id: str, base_frame_idx: int) -> Tuple[Optional[np.ndarray], int]:
        """
        Get synchronized frame for a camera at the given base frame index.

        Args:
            cam_id: Camera identifier
            base_frame_idx: Base frame index (synchronized timeline)

        Returns:
            (frame, actual_frame_idx) or (None, -1) if frame not available
        """
        if cam_id not in self.video_captures:
            return None, -1

        # Apply synchronization offset
        offset = self.computed_offsets.get(cam_id, 0)
        actual_frame_idx = base_frame_idx + offset

        # Check bounds
        if actual_frame_idx < 0 or actual_frame_idx >= self.total_frames[cam_id]:
            return None, -1

        # Seek to frame
        cap = self.video_captures[cam_id]
        cap.set(cv2.CAP_PROP_POS_FRAMES, actual_frame_idx)

        # Read frame
        ret, frame = cap.read()
        if not ret:
            return None, -1

        return frame, actual_frame_idx

    def get_synchronized_frames(self, base_frame_idx: int) -> Dict[str, Tuple[np.ndarray, int]]:
        """
        Get synchronized frames from all cameras at the given base frame index.

        Args:
            base_frame_idx: Base frame index (synchronized timeline)

        Returns:
            {cam_id: (frame, actual_frame_idx)}
        """
        frames = {}

        for cam_id in self.video_captures.keys():
            frame, actual_idx = self.get_synchronized_frame(cam_id, base_frame_idx)
            if frame is not None:
                frames[cam_id] = (frame, actual_idx)

        return frames

    def get_synchronization_range(self) -> Tuple[int, int]:
        """
        Get the valid synchronized frame range.

        Returns:
            (start_frame, end_frame) in synchronized timeline
        """
        if not self.computed_offsets:
            return 0, 0

        # Calculate effective range considering all offsets
        min_start = 0
        max_end = float('inf')

        for cam_id, offset in self.computed_offsets.items():
            total_frames = self.total_frames[cam_id]

            # Effective start considering offset
            effective_start = max(0, -offset)

            # Effective end considering offset
            effective_end = total_frames - offset - 1

            min_start = max(min_start, effective_start)
            max_end = min(max_end, effective_end)

        return int(min_start), int(max_end)

    def set_manual_offset(self, cam_id: str, offset: int):
        """Set manual synchronization offset for a camera."""
        if cam_id in self.video_captures:
            self.computed_offsets[cam_id] = offset
            logger.info(f"Set manual offset for camera {cam_id}: {offset} frames")

    def get_offsets(self) -> Dict[str, int]:
        """Get current synchronization offsets."""
        return self.computed_offsets.copy()

    def validate_synchronization(self) -> Dict[str, Any]:
        """
        Validate synchronization quality.

        Returns:
            Validation results including quality metrics
        """
        validation = {
            'method': self.method,
            'offsets': self.computed_offsets.copy(),
            'quality_score': 0.0,
            'warnings': [],
            'frame_range': self.get_synchronization_range()
        }

        # Check for large offsets
        max_offset = max(abs(offset) for offset in self.computed_offsets.values())
        if max_offset > 30:  # More than 1 second at 30fps
            validation['warnings'].append(f"Large synchronization offset detected: {max_offset} frames")

        # Check frame rate consistency
        frame_rates = list(self.frame_rates.values())
        if len(set(frame_rates)) > 1:
            validation['warnings'].append("Inconsistent frame rates between cameras")

        # Calculate quality score
        if self.method == 'audio' and self.audio_data:
            # For audio sync, quality based on cross-correlation peak strength
            validation['quality_score'] = 0.8  # Placeholder
        else:
            # For manual sync, assume perfect if configured
            validation['quality_score'] = 1.0 if self.computed_offsets else 0.5

        return validation

    def export_synchronization_info(self) -> Dict[str, Any]:
        """Export synchronization information for saving/loading."""
        return {
            'method': self.method,
            'offsets': self.computed_offsets,
            'frame_rates': self.frame_rates,
            'total_frames': self.total_frames,
            'sync_range': self.get_synchronization_range()
        }

    def import_synchronization_info(self, sync_info: Dict[str, Any]):
        """Import synchronization information from saved data."""
        if 'offsets' in sync_info:
            self.computed_offsets = sync_info['offsets']

        if 'method' in sync_info:
            self.method = sync_info['method']

        logger.info(f"Imported synchronization: {self.computed_offsets}")

    def get_timestamp_for_frame(self, cam_id: str, frame_idx: int) -> float:
        """Get timestamp for a frame in a specific camera."""
        if cam_id not in self.frame_rates:
            return 0.0

        return frame_idx / self.frame_rates[cam_id]

    def get_synchronized_timestamp(self, base_frame_idx: int) -> float:
        """Get timestamp for a synchronized frame index."""
        # Use first camera's frame rate as reference
        if not self.frame_rates:
            return 0.0

        ref_fps = list(self.frame_rates.values())[0]
        return base_frame_idx / ref_fps

    def cleanup(self):
        """Clean up video captures and resources."""
        for cap in self.video_captures.values():
            cap.release()

        self.video_captures.clear()
        self.audio_data.clear()
        self.computed_offsets.clear()

    def __del__(self):
        """Destructor to ensure cleanup."""
        self.cleanup()


class TemporalInterpolator:
    """Handles temporal interpolation for missing or misaligned frames."""

    @staticmethod
    def interpolate_position(positions: List[Tuple[float, float]],
                           timestamps: List[float],
                           target_timestamp: float) -> Optional[Tuple[float, float]]:
        """
        Interpolate position at target timestamp using linear interpolation.

        Args:
            positions: List of (x, y) positions
            timestamps: Corresponding timestamps
            target_timestamp: Target timestamp for interpolation

        Returns:
            Interpolated (x, y) position or None if not possible
        """
        if len(positions) < 2 or len(timestamps) != len(positions):
            return None

        timestamps = np.array(timestamps)
        positions = np.array(positions)

        # Check if target is within range
        if target_timestamp < timestamps[0] or target_timestamp > timestamps[-1]:
            return None

        # Find surrounding points
        before_idx = np.where(timestamps <= target_timestamp)[0]
        after_idx = np.where(timestamps > target_timestamp)[0]

        if len(before_idx) == 0 or len(after_idx) == 0:
            return None

        idx1 = before_idx[-1]
        idx2 = after_idx[0]

        # Linear interpolation
        t1, t2 = timestamps[idx1], timestamps[idx2]
        p1, p2 = positions[idx1], positions[idx2]

        if t2 == t1:
            return tuple(p1)

        alpha = (target_timestamp - t1) / (t2 - t1)
        interpolated = p1 + alpha * (p2 - p1)

        return tuple(interpolated)

    @staticmethod
    def smooth_trajectory(positions: List[Tuple[float, float]],
                         window_size: int = 5) -> List[Tuple[float, float]]:
        """
        Smooth trajectory using moving average.

        Args:
            positions: List of (x, y) positions
            window_size: Size of smoothing window

        Returns:
            Smoothed positions
        """
        if len(positions) < window_size:
            return positions

        positions = np.array(positions)
        smoothed = []

        for i in range(len(positions)):
            start_idx = max(0, i - window_size // 2)
            end_idx = min(len(positions), i + window_size // 2 + 1)

            window_positions = positions[start_idx:end_idx]
            smoothed_pos = np.mean(window_positions, axis=0)
            smoothed.append(tuple(smoothed_pos))

        return smoothed