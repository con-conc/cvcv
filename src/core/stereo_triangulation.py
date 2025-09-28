"""
Stereo triangulation module for 3D point reconstruction.

This module handles 3D reconstruction of marker positions using multiple camera views,
including stereo pair management, epipolar geometry, and multi-view triangulation.
"""

import cv2
import numpy as np
from typing import List, Dict, Tuple, Optional, Any
import logging

from ..models.datatypes import (
    MarkerDetection, Track2D, Track3D, CameraParameters, StereoPair, Point2D, Point3D
)


logger = logging.getLogger(__name__)


class StereoTriangulator:
    """3D point reconstruction using stereo vision and multi-view geometry."""

    def __init__(self, config: Dict):
        """Initialize triangulator with configuration parameters."""
        self.config = config['triangulation']

        # Triangulation parameters
        self.prefer_pair = self.config['prefer_pair']
        self.ransac_thresh = self.config['ransac_reproj_thresh_px']
        self.min_views = self.config['min_views']

        # Camera parameters and stereo pairs
        self.cameras: Dict[str, CameraParameters] = {}
        self.stereo_pairs: List[StereoPair] = []

        # Internal state
        self.last_triangulations: Dict[int, Point3D] = {}  # {marker_id: (x,y,z)}

    def load_camera_parameters(self, camera_params: Dict[str, CameraParameters]):
        """Load camera calibration parameters."""
        self.cameras = camera_params.copy()

        # Initialize stereo pairs
        self._initialize_stereo_pairs()

        logger.info(f"Loaded {len(self.cameras)} cameras and {len(self.stereo_pairs)} stereo pairs")

    def _initialize_stereo_pairs(self):
        """Initialize stereo pairs from camera parameters."""
        stereo_config = self.config.get('stereo_pairs', [])

        if not stereo_config:
            # Auto-generate all possible pairs
            cam_ids = list(self.cameras.keys())
            stereo_config = []
            for i in range(len(cam_ids)):
                for j in range(i + 1, len(cam_ids)):
                    stereo_config.append([cam_ids[i], cam_ids[j]])

        for pair_config in stereo_config:
            if len(pair_config) >= 2:
                cam1_id, cam2_id = pair_config[0], pair_config[1]

                if cam1_id in self.cameras and cam2_id in self.cameras:
                    stereo_pair = StereoPair(cam1_id=cam1_id, cam2_id=cam2_id)

                    # Compute fundamental and essential matrices if both cameras are calibrated
                    if (self.cameras[cam1_id].is_calibrated() and
                        self.cameras[cam2_id].is_calibrated()):

                        F_matrix, E_matrix, baseline = self._compute_stereo_geometry(cam1_id, cam2_id)
                        stereo_pair.fundamental_matrix = F_matrix
                        stereo_pair.essential_matrix = E_matrix
                        stereo_pair.baseline_cm = baseline

                    self.stereo_pairs.append(stereo_pair)

    def _compute_stereo_geometry(self, cam1_id: str, cam2_id: str) -> Tuple[np.ndarray, np.ndarray, float]:
        """Compute fundamental matrix, essential matrix, and baseline for a stereo pair."""
        cam1 = self.cameras[cam1_id]
        cam2 = self.cameras[cam2_id]

        # Get relative pose
        R1, t1 = cam1.rotation_matrix, cam1.translation_vector
        R2, t2 = cam2.rotation_matrix, cam2.translation_vector

        # Relative rotation and translation
        R_rel = R2 @ R1.T
        t_rel = t2 - R_rel @ t1

        # Essential matrix
        t_skew = self._skew_symmetric(t_rel.flatten())
        E_matrix = t_skew @ R_rel

        # Fundamental matrix
        K1_inv = np.linalg.inv(cam1.intrinsic_matrix)
        K2_inv = np.linalg.inv(cam2.intrinsic_matrix)
        F_matrix = K2_inv.T @ E_matrix @ K1_inv

        # Baseline distance
        baseline = np.linalg.norm(t_rel)

        return F_matrix, E_matrix, baseline

    def _skew_symmetric(self, v: np.ndarray) -> np.ndarray:
        """Create skew-symmetric matrix from 3D vector."""
        return np.array([
            [0, -v[2], v[1]],
            [v[2], 0, -v[0]],
            [-v[1], v[0], 0]
        ])

    def triangulate_points(self, detections_2d: Dict[str, List[MarkerDetection]]) -> Dict[int, Point3D]:
        """
        Triangulate 3D points from 2D detections across multiple cameras.

        Args:
            detections_2d: {cam_id: [MarkerDetection]}

        Returns:
            {marker_id: (x, y, z)}
        """
        # Group detections by marker ID
        marker_detections = self._group_detections_by_marker(detections_2d)

        triangulated_points = {}

        for marker_id, cam_detections in marker_detections.items():
            if len(cam_detections) < self.min_views:
                continue

            # Try triangulation with different stereo pairs
            point_3d = self._triangulate_single_marker(marker_id, cam_detections)

            if point_3d is not None:
                triangulated_points[marker_id] = point_3d

        return triangulated_points

    def _group_detections_by_marker(self, detections_2d: Dict[str, List[MarkerDetection]]) -> Dict[int, Dict[str, MarkerDetection]]:
        """Group detections by marker ID."""
        marker_detections = {}

        for cam_id, detections in detections_2d.items():
            for detection in detections:
                marker_id = detection.id

                if marker_id not in marker_detections:
                    marker_detections[marker_id] = {}

                marker_detections[marker_id][cam_id] = detection

        return marker_detections

    def _triangulate_single_marker(self, marker_id: int, cam_detections: Dict[str, MarkerDetection]) -> Optional[Point3D]:
        """Triangulate a single marker from multiple camera views."""
        # Try preferred stereo pair first
        if len(self.prefer_pair) == 2:
            cam1_id, cam2_id = self.prefer_pair
            if cam1_id in cam_detections and cam2_id in cam_detections:
                point_3d = self._triangulate_stereo_pair(
                    cam_detections[cam1_id], cam_detections[cam2_id],
                    cam1_id, cam2_id
                )
                if point_3d is not None:
                    return point_3d

        # Try other stereo pairs
        for stereo_pair in self.stereo_pairs:
            cam1_id, cam2_id = stereo_pair.cam1_id, stereo_pair.cam2_id

            if cam1_id in cam_detections and cam2_id in cam_detections:
                # Skip if this is the preferred pair (already tried)
                if [cam1_id, cam2_id] == self.prefer_pair or [cam2_id, cam1_id] == self.prefer_pair:
                    continue

                point_3d = self._triangulate_stereo_pair(
                    cam_detections[cam1_id], cam_detections[cam2_id],
                    cam1_id, cam2_id
                )
                if point_3d is not None:
                    return point_3d

        # If we have more than 2 views, try multi-view triangulation
        if len(cam_detections) > 2:
            return self._triangulate_multi_view(marker_id, cam_detections)

        return None

    def _triangulate_stereo_pair(self, det1: MarkerDetection, det2: MarkerDetection,
                                cam1_id: str, cam2_id: str) -> Optional[Point3D]:
        """Triangulate a point using a stereo pair."""
        cam1 = self.cameras[cam1_id]
        cam2 = self.cameras[cam2_id]

        if not (cam1.is_calibrated() and cam2.is_calibrated()):
            return None

        # Undistort points
        point1 = np.array([[det1.center_xy]], dtype=np.float32)
        point2 = np.array([[det2.center_xy]], dtype=np.float32)

        point1_undist = cv2.undistortPoints(point1, cam1.intrinsic_matrix, cam1.distortion_coeffs)
        point2_undist = cv2.undistortPoints(point2, cam2.intrinsic_matrix, cam2.distortion_coeffs)

        # Create projection matrices
        P1 = cam1.intrinsic_matrix @ np.hstack([cam1.rotation_matrix, cam1.translation_vector])
        P2 = cam2.intrinsic_matrix @ np.hstack([cam2.rotation_matrix, cam2.translation_vector])

        # Triangulate
        points_4d = cv2.triangulatePoints(P1, P2, point1_undist, point2_undist)

        # Convert from homogeneous coordinates
        if points_4d[3, 0] != 0:
            point_3d = points_4d[:3, 0] / points_4d[3, 0]

            # Validate triangulation
            if self._validate_triangulation(point_3d, det1, det2, cam1_id, cam2_id):
                return tuple(point_3d)

        return None

    def _triangulate_multi_view(self, marker_id: int, cam_detections: Dict[str, MarkerDetection]) -> Optional[Point3D]:
        """Triangulate using multiple views with least squares."""
        # Collect all valid camera pairs
        valid_results = []

        cam_ids = list(cam_detections.keys())
        for i in range(len(cam_ids)):
            for j in range(i + 1, len(cam_ids)):
                cam1_id, cam2_id = cam_ids[i], cam_ids[j]

                point_3d = self._triangulate_stereo_pair(
                    cam_detections[cam1_id], cam_detections[cam2_id],
                    cam1_id, cam2_id
                )

                if point_3d is not None:
                    # Calculate reprojection error for weighting
                    error = self._calculate_reprojection_error(
                        point_3d, cam_detections, [cam1_id, cam2_id]
                    )
                    valid_results.append((point_3d, error))

        if not valid_results:
            return None

        # Weight results by inverse of reprojection error
        weights = []
        points = []

        for point_3d, error in valid_results:
            weight = 1.0 / (error + 1e-6)  # Avoid division by zero
            weights.append(weight)
            points.append(point_3d)

        # Weighted average
        weights = np.array(weights)
        weights /= np.sum(weights)

        final_point = np.zeros(3)
        for i, point_3d in enumerate(points):
            final_point += weights[i] * np.array(point_3d)

        return tuple(final_point)

    def _validate_triangulation(self, point_3d: np.ndarray, det1: MarkerDetection, det2: MarkerDetection,
                               cam1_id: str, cam2_id: str) -> bool:
        """Validate triangulated point using reprojection error."""
        # Calculate reprojection error
        error1 = self._reproject_point(point_3d, cam1_id, det1.center_xy)
        error2 = self._reproject_point(point_3d, cam2_id, det2.center_xy)

        avg_error = (error1 + error2) / 2

        # Check if error is within threshold
        return avg_error < self.ransac_thresh

    def _reproject_point(self, point_3d: np.ndarray, cam_id: str, observed_point: Point2D) -> float:
        """Calculate reprojection error for a 3D point."""
        if cam_id not in self.cameras:
            return float('inf')

        cam = self.cameras[cam_id]

        # Project 3D point to 2D
        point_3d_hom = np.array([point_3d[0], point_3d[1], point_3d[2], 1.0])
        projected_2d_hom = cam.intrinsic_matrix @ (cam.rotation_matrix @ point_3d[:3] + cam.translation_vector.flatten())

        if projected_2d_hom[2] == 0:
            return float('inf')

        projected_2d = projected_2d_hom[:2] / projected_2d_hom[2]

        # Calculate error
        observed = np.array(observed_point)
        error = np.linalg.norm(projected_2d - observed)

        return error

    def _calculate_reprojection_error(self, point_3d: Point3D, cam_detections: Dict[str, MarkerDetection],
                                     used_cams: List[str] = None) -> float:
        """Calculate average reprojection error across all cameras."""
        errors = []

        for cam_id, detection in cam_detections.items():
            if used_cams is None or cam_id in used_cams:
                error = self._reproject_point(np.array(point_3d), cam_id, detection.center_xy)
                errors.append(error)

        return np.mean(errors) if errors else float('inf')

    def triangulate_tracks(self, tracks_2d: Dict[Tuple[int, str], Track2D]) -> Dict[int, Track3D]:
        """
        Triangulate 3D tracks from 2D tracks across multiple cameras.

        Args:
            tracks_2d: {(marker_id, cam_id): Track2D}

        Returns:
            {marker_id: Track3D}
        """
        # Group tracks by marker ID
        marker_tracks = {}
        for (marker_id, cam_id), track in tracks_2d.items():
            if marker_id not in marker_tracks:
                marker_tracks[marker_id] = {}
            marker_tracks[marker_id][cam_id] = track

        tracks_3d = {}

        for marker_id, cam_tracks in marker_tracks.items():
            if len(cam_tracks) < self.min_views:
                continue

            # Find common frames
            all_frames = set()
            for track in cam_tracks.values():
                all_frames.update(track.frames)

            track_3d = Track3D(marker_id=marker_id)

            for frame_idx in sorted(all_frames):
                # Get detections for this frame
                frame_detections = {}

                for cam_id, track in cam_tracks.items():
                    if frame_idx in track.frames:
                        idx = track.frames.index(frame_idx)
                        center_xy = track.xy[idx]
                        confidence = track.confidence[idx] if idx < len(track.confidence) else 1.0

                        # Create a temporary detection for triangulation
                        detection = MarkerDetection(
                            id=marker_id,
                            frame_idx=frame_idx,
                            cam_id=cam_id,
                            center_xy=center_xy,
                            corners_xy=[],
                            outer_len_px=0,
                            scale_cm_per_px=1.0,
                            confidence=confidence
                        )
                        frame_detections[cam_id] = detection

                if len(frame_detections) >= self.min_views:
                    # Triangulate this frame
                    point_3d = self._triangulate_single_marker(marker_id, frame_detections)

                    if point_3d is not None:
                        # Calculate overall confidence
                        confidences = [det.confidence for det in frame_detections.values()]
                        avg_confidence = np.mean(confidences)

                        # Calculate reprojection error
                        reproj_error = self._calculate_reprojection_error(point_3d, frame_detections)

                        track_3d.add_point(frame_idx, point_3d, avg_confidence, reproj_error)

            if track_3d.frames:  # Only add if we have valid points
                tracks_3d[marker_id] = track_3d

        logger.info(f"Triangulated {len(tracks_3d)} 3D tracks from {len(marker_tracks)} marker groups")
        return tracks_3d

    def get_triangulation_quality(self, point_3d: Point3D, detections: Dict[str, MarkerDetection]) -> float:
        """Get quality score for a triangulated point."""
        if len(detections) < 2:
            return 0.0

        # Base quality on reprojection error and number of views
        reproj_error = self._calculate_reprojection_error(point_3d, detections)
        error_score = max(0.0, 1.0 - reproj_error / (2 * self.ransac_thresh))

        # Bonus for more views
        view_score = min(1.0, len(detections) / 3.0)

        # Bonus for good stereo geometry (if we have baseline information)
        geometry_score = 1.0  # Default

        return (error_score + view_score + geometry_score) / 3.0

    def estimate_depth_uncertainty(self, point_3d: Point3D, cam_detections: Dict[str, MarkerDetection]) -> float:
        """Estimate uncertainty in depth (Z coordinate) for a triangulated point."""
        if len(cam_detections) < 2:
            return float('inf')

        # Use stereo geometry to estimate depth uncertainty
        # This is a simplified calculation - in practice, could be more sophisticated
        uncertainties = []

        cam_ids = list(cam_detections.keys())
        for i in range(len(cam_ids)):
            for j in range(i + 1, len(cam_ids)):
                cam1_id, cam2_id = cam_ids[i], cam_ids[j]

                if cam1_id in self.cameras and cam2_id in self.cameras:
                    # Find baseline
                    baseline = 0.0
                    for stereo_pair in self.stereo_pairs:
                        if ((stereo_pair.cam1_id == cam1_id and stereo_pair.cam2_id == cam2_id) or
                            (stereo_pair.cam1_id == cam2_id and stereo_pair.cam2_id == cam1_id)):
                            baseline = stereo_pair.baseline_cm
                            break

                    if baseline > 0:
                        # Simplified depth uncertainty calculation
                        # σ_z ≈ z² * σ_pixel / (focal_length * baseline)
                        focal_length = self.cameras[cam1_id].intrinsic_matrix[0, 0]  # fx
                        sigma_pixel = 1.0  # Assume 1 pixel uncertainty

                        z = point_3d[2]
                        depth_uncertainty = (z ** 2 * sigma_pixel) / (focal_length * baseline)
                        uncertainties.append(depth_uncertainty)

        return np.mean(uncertainties) if uncertainties else float('inf')

    def reset_triangulation_state(self):
        """Reset triangulator state."""
        self.last_triangulations.clear()