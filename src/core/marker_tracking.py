"""
Marker tracking module using KLT optical flow and CSRT trackers.

This module handles the tracking of detected markers across video frames,
including tracking failure detection, re-initialization, and interpolation
of lost tracks.
"""

import cv2
import numpy as np
from typing import List, Dict, Tuple, Optional, Any
import logging

from ..models.datatypes import MarkerDetection, Track2D, TrackingState


logger = logging.getLogger(__name__)


class MarkerTracker:
    """Multi-marker tracking system with KLT and CSRT support."""

    def __init__(self, config: Dict):
        """Initialize tracker with configuration parameters."""
        self.config = config['tracking']

        # Tracking method
        self.method = self.config['method']  # 'KLT' or 'CSRT'
        self.max_lost_frames = self.config['max_lost_frames']
        self.reinit_on_drop = self.config['reinit_on_drop']
        self.show_ids = self.config['show_ids']

        # KLT parameters
        self.klt_params = dict(
            winSize=(self.config['klt']['win_size'], self.config['klt']['win_size']),
            maxLevel=self.config['klt']['max_level'],
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
                     self.config['klt']['criteria_max_iter'],
                     self.config['klt']['criteria_eps'])
        )

        # Internal state
        self.active_tracks: Dict[Tuple[int, str], Track2D] = {}  # {(marker_id, cam_id): Track2D}
        self.lost_tracks: Dict[Tuple[int, str], Track2D] = {}
        self.klt_trackers: Dict[Tuple[int, str], Dict] = {}  # KLT tracking state
        self.csrt_trackers: Dict[Tuple[int, str], cv2.Tracker] = {}  # CSRT tracker objects

        self.prev_frames: Dict[str, np.ndarray] = {}  # Previous frames for each camera
        self.tracking_state = TrackingState()

    def initialize_tracks(self, detections: List[MarkerDetection], frame: np.ndarray):
        """Initialize tracking from initial detections."""
        cam_id = detections[0].cam_id if detections else None
        if cam_id is None:
            return

        # Convert to grayscale if needed
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame.copy()

        self.prev_frames[cam_id] = gray

        for detection in detections:
            track_key = (detection.id, detection.cam_id)

            # Create new track
            track = Track2D(
                marker_id=detection.id,
                cam_id=detection.cam_id
            )
            track.add_detection(detection.frame_idx, detection.center_xy, detection.confidence)

            self.active_tracks[track_key] = track

            # Initialize tracker based on method
            if self.method == 'KLT':
                self._initialize_klt_tracker(track_key, detection, gray)
            elif self.method == 'CSRT':
                self._initialize_csrt_tracker(track_key, detection, frame)

        logger.info(f"Initialized {len(detections)} tracks for camera {cam_id}")

    def _initialize_klt_tracker(self, track_key: Tuple[int, str], detection: MarkerDetection, gray: np.ndarray):
        """Initialize KLT tracker for a marker."""
        # Use corner points for tracking
        corners = np.array([detection.center_xy], dtype=np.float32).reshape(-1, 1, 2)

        self.klt_trackers[track_key] = {
            'points': corners,
            'last_good_points': corners.copy(),
            'quality': 1.0
        }

    def _initialize_csrt_tracker(self, track_key: Tuple[int, str], detection: MarkerDetection, frame: np.ndarray):
        """Initialize CSRT tracker for a marker."""
        # Create bounding box around marker
        center_x, center_y = detection.center_xy
        size = detection.outer_len_px * 1.2  # Add some margin

        bbox = (
            int(center_x - size / 2),
            int(center_y - size / 2),
            int(size),
            int(size)
        )

        tracker = cv2.TrackerCSRT_create()
        tracker.init(frame, bbox)
        self.csrt_trackers[track_key] = tracker

    def update_tracks(self, frame: np.ndarray, frame_idx: int, cam_id: str) -> List[Track2D]:
        """
        Update all active tracks for a given frame.

        Args:
            frame: Current frame
            frame_idx: Frame number
            cam_id: Camera identifier

        Returns:
            List of updated tracks for this camera
        """
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame.copy()

        # Get tracks for this camera
        camera_tracks = [(k, v) for k, v in self.active_tracks.items() if k[1] == cam_id]

        if not camera_tracks:
            self.prev_frames[cam_id] = gray
            return []

        # Update tracks based on method
        if self.method == 'KLT':
            updated_tracks = self._update_klt_tracks(camera_tracks, gray, frame_idx, cam_id)
        elif self.method == 'CSRT':
            updated_tracks = self._update_csrt_tracks(camera_tracks, frame, frame_idx, cam_id)
        else:
            raise ValueError(f"Unknown tracking method: {self.method}")

        # Handle lost tracks
        self._handle_lost_tracks(frame_idx, cam_id)

        # Update previous frame
        self.prev_frames[cam_id] = gray

        return updated_tracks

    def _update_klt_tracks(self, camera_tracks: List[Tuple], gray: np.ndarray,
                          frame_idx: int, cam_id: str) -> List[Track2D]:
        """Update KLT-based tracks."""
        if cam_id not in self.prev_frames:
            return []

        prev_gray = self.prev_frames[cam_id]
        updated_tracks = []

        for track_key, track in camera_tracks:
            if track_key not in self.klt_trackers:
                continue

            klt_data = self.klt_trackers[track_key]
            prev_points = klt_data['points']

            # Track points using Lucas-Kanade optical flow
            next_points, status, error = cv2.calcOpticalFlowPyrLK(
                prev_gray, gray, prev_points, None, **self.klt_params
            )

            # Check tracking quality
            good_points = next_points[status == 1]
            good_errors = error[status == 1]

            if len(good_points) > 0:
                # Tracking successful
                avg_error = np.mean(good_errors)
                quality = max(0.0, 1.0 - avg_error / 50.0)  # Normalize error to quality

                # Update track
                center = tuple(good_points[0])
                track.add_detection(frame_idx, center, quality)

                # Update KLT state
                klt_data['points'] = good_points.reshape(-1, 1, 2)
                klt_data['last_good_points'] = klt_data['points'].copy()
                klt_data['quality'] = quality

                updated_tracks.append(track)
            else:
                # Tracking failed
                self._handle_tracking_failure(track_key, track, frame_idx)

        return updated_tracks

    def _update_csrt_tracks(self, camera_tracks: List[Tuple], frame: np.ndarray,
                           frame_idx: int, cam_id: str) -> List[Track2D]:
        """Update CSRT-based tracks."""
        updated_tracks = []

        for track_key, track in camera_tracks:
            if track_key not in self.csrt_trackers:
                continue

            tracker = self.csrt_trackers[track_key]

            # Update tracker
            success, bbox = tracker.update(frame)

            if success:
                # Extract center from bounding box
                x, y, w, h = bbox
                center = (x + w / 2, y + h / 2)

                # Estimate confidence based on bounding box properties
                confidence = self._estimate_csrt_confidence(bbox, frame.shape[:2])

                # Update track
                track.add_detection(frame_idx, center, confidence)
                updated_tracks.append(track)
            else:
                # Tracking failed
                self._handle_tracking_failure(track_key, track, frame_idx)

        return updated_tracks

    def _estimate_csrt_confidence(self, bbox: Tuple[float, float, float, float],
                                 frame_shape: Tuple[int, int]) -> float:
        """Estimate tracking confidence for CSRT based on bounding box."""
        x, y, w, h = bbox
        frame_h, frame_w = frame_shape

        # Check if bbox is within frame boundaries
        if x < 0 or y < 0 or x + w > frame_w or y + h > frame_h:
            return 0.5  # Reduced confidence for out-of-bounds

        # Check aspect ratio (should be close to 1 for square markers)
        aspect_ratio = w / h if h > 0 else 0
        aspect_score = max(0.0, 1.0 - abs(aspect_ratio - 1.0))

        # Check size reasonableness (should not be too small or too large)
        area = w * h
        frame_area = frame_w * frame_h
        area_ratio = area / frame_area

        if area_ratio < 0.0001 or area_ratio > 0.25:  # Too small or too large
            size_score = 0.5
        else:
            size_score = 1.0

        return min(1.0, (aspect_score + size_score) / 2.0)

    def _handle_tracking_failure(self, track_key: Tuple[int, str], track: Track2D, frame_idx: int):
        """Handle when tracking fails for a marker."""
        # Add to lost frames
        track.lost_frames.append(frame_idx)

        # Check if we should give up on this track
        recent_lost = sum(1 for f in track.lost_frames if frame_idx - f <= self.max_lost_frames)

        if recent_lost >= self.max_lost_frames:
            # Move to lost tracks
            self.lost_tracks[track_key] = self.active_tracks.pop(track_key)

            # Clean up tracker state
            if track_key in self.klt_trackers:
                del self.klt_trackers[track_key]
            if track_key in self.csrt_trackers:
                del self.csrt_trackers[track_key]

            logger.warning(f"Track {track_key} lost after {self.max_lost_frames} frames")
        else:
            # Try to interpolate or wait for re-detection
            if len(track.frames) >= 2:
                # Simple linear interpolation
                last_pos = track.xy[-1]
                second_last_pos = track.xy[-2] if len(track.xy) >= 2 else last_pos

                # Predict next position
                dx = last_pos[0] - second_last_pos[0]
                dy = last_pos[1] - second_last_pos[1]
                predicted_pos = (last_pos[0] + dx, last_pos[1] + dy)

                # Add interpolated point with low confidence
                track.add_detection(frame_idx, predicted_pos, 0.1)

    def _handle_lost_tracks(self, frame_idx: int, cam_id: str):
        """Handle re-initialization of lost tracks if enabled."""
        if not self.reinit_on_drop:
            return

        # This would involve re-running detection in the vicinity of lost tracks
        # For now, we just clean up very old lost tracks
        keys_to_remove = []
        for track_key, track in self.lost_tracks.items():
            if track_key[1] == cam_id:  # Same camera
                last_frame = track.frames[-1] if track.frames else 0
                if frame_idx - last_frame > self.max_lost_frames * 2:
                    keys_to_remove.append(track_key)

        for key in keys_to_remove:
            del self.lost_tracks[key]

    def reinitialize_track(self, detection: MarkerDetection, frame: np.ndarray):
        """Reinitialize a specific track from a new detection."""
        track_key = (detection.id, detection.cam_id)

        # Remove from lost tracks if present
        if track_key in self.lost_tracks:
            old_track = self.lost_tracks.pop(track_key)
            # Merge with old track
            track = old_track
            track.add_detection(detection.frame_idx, detection.center_xy, detection.confidence)
        else:
            # Create new track
            track = Track2D(
                marker_id=detection.id,
                cam_id=detection.cam_id
            )
            track.add_detection(detection.frame_idx, detection.center_xy, detection.confidence)

        self.active_tracks[track_key] = track

        # Initialize tracker
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame.copy()

        if self.method == 'KLT':
            self._initialize_klt_tracker(track_key, detection, gray)
        elif self.method == 'CSRT':
            self._initialize_csrt_tracker(track_key, detection, frame)

        logger.info(f"Reinitialized track for marker {detection.id} in camera {detection.cam_id}")

    def get_track_quality(self, track_key: Tuple[int, str]) -> float:
        """Get tracking quality for a specific track."""
        if track_key in self.active_tracks:
            track = self.active_tracks[track_key]
            if track.confidence:
                return np.mean(track.confidence[-10:])  # Average of last 10 frames
        return 0.0

    def get_all_tracks(self) -> Dict[Tuple[int, str], Track2D]:
        """Get all tracks (active and lost)."""
        all_tracks = {}
        all_tracks.update(self.active_tracks)
        all_tracks.update(self.lost_tracks)
        return all_tracks

    def get_active_tracks_for_camera(self, cam_id: str) -> List[Track2D]:
        """Get all active tracks for a specific camera."""
        return [track for (mid, cid), track in self.active_tracks.items() if cid == cam_id]

    def reset_tracking(self):
        """Reset all tracking state."""
        self.active_tracks.clear()
        self.lost_tracks.clear()
        self.klt_trackers.clear()
        self.csrt_trackers.clear()
        self.prev_frames.clear()
        self.tracking_state = TrackingState()

    def update_tracking_state(self, frame_idx: int, total_frames: int, frame_rate: float):
        """Update the tracking state for UI display."""
        self.tracking_state.current_frame = frame_idx
        self.tracking_state.total_frames = total_frames
        self.tracking_state.frame_rate = frame_rate
        self.tracking_state.is_tracking = len(self.active_tracks) > 0

    def get_tracking_statistics(self) -> Dict[str, Any]:
        """Get tracking statistics for monitoring."""
        stats = {
            'active_tracks': len(self.active_tracks),
            'lost_tracks': len(self.lost_tracks),
            'total_tracks': len(self.active_tracks) + len(self.lost_tracks),
            'cameras': list(set(key[1] for key in self.active_tracks.keys())),
            'markers': list(set(key[0] for key in self.active_tracks.keys())),
            'average_quality': 0.0
        }

        # Calculate average tracking quality
        qualities = []
        for track_key in self.active_tracks.keys():
            quality = self.get_track_quality(track_key)
            qualities.append(quality)

        if qualities:
            stats['average_quality'] = np.mean(qualities)

        return stats

    def interpolate_missing_frames(self, track: Track2D, start_frame: int, end_frame: int) -> Track2D:
        """Interpolate missing frames in a track using linear interpolation."""
        if len(track.frames) < 2:
            return track

        # Find nearest valid points
        frames = np.array(track.frames)
        positions = np.array(track.xy)

        # Create interpolated track
        interpolated_track = Track2D(
            marker_id=track.marker_id,
            cam_id=track.cam_id
        )

        for frame_idx in range(start_frame, end_frame + 1):
            if frame_idx in frames:
                # Use existing data
                idx = np.where(frames == frame_idx)[0][0]
                interpolated_track.add_detection(frame_idx, tuple(positions[idx]), track.confidence[idx])
            else:
                # Interpolate
                if frame_idx < frames[0] or frame_idx > frames[-1]:
                    continue  # Outside range

                # Find surrounding frames
                before_idx = np.where(frames < frame_idx)[0]
                after_idx = np.where(frames > frame_idx)[0]

                if len(before_idx) > 0 and len(after_idx) > 0:
                    before_frame = frames[before_idx[-1]]
                    after_frame = frames[after_idx[0]]
                    before_pos = positions[before_idx[-1]]
                    after_pos = positions[after_idx[0]]

                    # Linear interpolation
                    alpha = (frame_idx - before_frame) / (after_frame - before_frame)
                    interp_pos = before_pos + alpha * (after_pos - before_pos)

                    interpolated_track.add_detection(frame_idx, tuple(interp_pos), 0.5)  # Lower confidence

        return interpolated_track