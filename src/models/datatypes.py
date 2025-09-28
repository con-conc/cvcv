"""
Data types and structures for the vibration table marker tracking system.

This module defines the core data classes used throughout the tracking system,
including marker detections, tracks, camera parameters, and time series data.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any
import numpy as np


@dataclass
class MarkerDetection:
    """Single marker detection in a frame."""
    id: int                                    # Unique marker identifier
    frame_idx: int                            # Frame number
    cam_id: str                               # Camera identifier (e.g., "cam1")
    center_xy: Tuple[float, float]            # Center coordinates (x, y)
    corners_xy: List[Tuple[float, float]]     # 4 corner coordinates [(x1,y1), (x2,y2), ...]
    outer_len_px: float                       # Outer square side length in pixels
    scale_cm_per_px: float                    # Scale factor from pixels to cm
    confidence: float = 1.0                   # Detection confidence score
    area_px: float = 0.0                      # Marker area in pixels
    inner_outer_ratio: float = 0.0            # Actual inner/outer size ratio


@dataclass
class Track2D:
    """2D tracking data for a single marker in one camera."""
    marker_id: int                            # Marker identifier
    cam_id: str                               # Camera identifier
    frames: List[int] = field(default_factory=list)          # Frame numbers
    xy: List[Tuple[float, float]] = field(default_factory=list)  # (x, y) coordinates
    confidence: List[float] = field(default_factory=list)    # Tracking confidence per frame
    lost_frames: List[int] = field(default_factory=list)     # Frames where tracking was lost

    def add_detection(self, frame_idx: int, center: Tuple[float, float], conf: float = 1.0):
        """Add a detection to this track."""
        self.frames.append(frame_idx)
        self.xy.append(center)
        self.confidence.append(conf)

    def get_last_position(self) -> Optional[Tuple[float, float]]:
        """Get the last known position."""
        return self.xy[-1] if self.xy else None


@dataclass
class Track3D:
    """3D tracking data for a single marker."""
    marker_id: int                            # Marker identifier
    frames: List[int] = field(default_factory=list)          # Frame numbers
    XYZ: List[Tuple[float, float, float]] = field(default_factory=list)  # 3D coordinates
    confidence: List[float] = field(default_factory=list)    # Triangulation confidence
    reprojection_error: List[float] = field(default_factory=list)  # Reprojection errors

    def add_point(self, frame_idx: int, point_3d: Tuple[float, float, float],
                  conf: float = 1.0, reproj_err: float = 0.0):
        """Add a 3D point to this track."""
        self.frames.append(frame_idx)
        self.XYZ.append(point_3d)
        self.confidence.append(conf)
        self.reprojection_error.append(reproj_err)


@dataclass
class CameraParameters:
    """Camera calibration parameters."""
    cam_id: str                               # Camera identifier
    intrinsic_matrix: np.ndarray              # 3x3 intrinsic matrix (K)
    distortion_coeffs: np.ndarray             # Distortion coefficients
    rotation_matrix: Optional[np.ndarray] = None      # 3x3 rotation matrix (R)
    translation_vector: Optional[np.ndarray] = None   # 3x1 translation vector (t)
    image_size: Tuple[int, int] = (0, 0)      # (width, height)

    def is_calibrated(self) -> bool:
        """Check if camera has full calibration (intrinsic + extrinsic)."""
        return (self.intrinsic_matrix is not None and
                self.distortion_coeffs is not None and
                self.rotation_matrix is not None and
                self.translation_vector is not None)


@dataclass
class StereoPair:
    """Stereo camera pair configuration."""
    cam1_id: str                              # First camera ID
    cam2_id: str                              # Second camera ID
    fundamental_matrix: Optional[np.ndarray] = None   # 3x3 fundamental matrix
    essential_matrix: Optional[np.ndarray] = None     # 3x3 essential matrix
    baseline_cm: float = 0.0                  # Baseline distance in cm

    def get_pair_name(self) -> str:
        """Get a string identifier for this stereo pair."""
        return f"{self.cam1_id}_{self.cam2_id}"


@dataclass
class LayerAssignment:
    """Layer (story) assignment for markers."""
    n_layers: int                             # Total number of layers
    assignments: Dict[int, int] = field(default_factory=dict)  # {marker_id: layer_index}
    layer_names: List[str] = field(default_factory=list)       # Layer display names

    def assign_marker(self, marker_id: int, layer_idx: int):
        """Assign a marker to a layer."""
        if 0 <= layer_idx < self.n_layers:
            self.assignments[marker_id] = layer_idx

    def get_layer(self, marker_id: int) -> Optional[int]:
        """Get the layer assignment for a marker."""
        return self.assignments.get(marker_id)

    def get_markers_in_layer(self, layer_idx: int) -> List[int]:
        """Get all marker IDs in a specific layer."""
        return [mid for mid, lid in self.assignments.items() if lid == layer_idx]


@dataclass
class FrameResult:
    """Results for a single frame across all cameras."""
    frame_idx: int                            # Frame number (synchronized)
    timestamp: float                          # Time in seconds
    detections_2d: Dict[str, List[MarkerDetection]] = field(default_factory=dict)  # {cam_id: [detections]}
    points_3d: Dict[int, Tuple[float, float, float]] = field(default_factory=dict)  # {marker_id: (x,y,z)}
    quality_score: float = 0.0                # Overall frame quality score

    def get_detection_count(self) -> int:
        """Get total number of detections in this frame."""
        return sum(len(dets) for dets in self.detections_2d.values())


@dataclass
class TimeSeries:
    """Time series data for displacement, velocity, and acceleration."""
    t: np.ndarray = field(default_factory=lambda: np.array([]))              # Time vector
    disp: np.ndarray = field(default_factory=lambda: np.array([]))           # Displacement (x, y, z)
    vel: Optional[np.ndarray] = None          # Velocity (dx/dt, dy/dt, dz/dt)
    acc: Optional[np.ndarray] = None          # Acceleration (d²x/dt², d²y/dt², d²z/dt²)
    disp_magnitude: Optional[np.ndarray] = None  # Displacement magnitude
    filtered: bool = False                    # Whether data has been filtered

    def compute_magnitude(self):
        """Compute displacement magnitude from x,y,z components."""
        if self.disp.ndim == 2 and self.disp.shape[1] >= 2:
            self.disp_magnitude = np.linalg.norm(self.disp, axis=1)
        elif self.disp.ndim == 1:
            self.disp_magnitude = np.abs(self.disp)

    def has_derivatives(self) -> bool:
        """Check if velocity and acceleration are computed."""
        return self.vel is not None and self.acc is not None


@dataclass
class ProcessingResults:
    """Complete processing results for the tracking session."""
    config: Dict[str, Any]                    # Configuration used
    cameras: Dict[str, CameraParameters]      # Camera parameters
    tracks_2d: Dict[Tuple[int, str], Track2D] # {(marker_id, cam_id): Track2D}
    tracks_3d: Dict[int, Track3D]             # {marker_id: Track3D}
    layer_assignment: LayerAssignment         # Layer assignments
    time_series: Dict[int, TimeSeries]        # {marker_id: TimeSeries}
    frame_results: List[FrameResult]          # Per-frame results
    processing_time: float = 0.0              # Total processing time

    def get_marker_ids(self) -> List[int]:
        """Get all marker IDs found in the session."""
        return list(self.tracks_3d.keys())

    def get_camera_ids(self) -> List[str]:
        """Get all camera IDs."""
        return list(self.cameras.keys())

    def get_layer_markers(self, layer_idx: int) -> List[int]:
        """Get marker IDs for a specific layer."""
        return self.layer_assignment.get_markers_in_layer(layer_idx)


@dataclass
class TrackingState:
    """Current state of the tracking system."""
    current_frame: int = 0                    # Current frame being processed
    is_tracking: bool = False                 # Whether tracking is active
    frame_rate: float = 30.0                  # Video frame rate
    total_frames: int = 0                     # Total frames to process

    # Real-time tracking data
    active_tracks: Dict[Tuple[int, str], Track2D] = field(default_factory=dict)
    lost_tracks: Dict[Tuple[int, str], Track2D] = field(default_factory=dict)

    def get_progress(self) -> float:
        """Get processing progress as a fraction (0.0 to 1.0)."""
        if self.total_frames == 0:
            return 0.0
        return min(self.current_frame / self.total_frames, 1.0)

    def get_active_marker_count(self) -> int:
        """Get number of currently active markers."""
        unique_markers = set(track_key[0] for track_key in self.active_tracks.keys())
        return len(unique_markers)


# Type aliases for convenience
Point2D = Tuple[float, float]
Point3D = Tuple[float, float, float]
MarkerID = int
CameraID = str
FrameIndex = int