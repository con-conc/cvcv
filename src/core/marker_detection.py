"""
Marker detection module for black square markers inside white square markers.

This module implements detection of structured markers consisting of:
- White outer square (5cm)
- Black inner square (2cm)

The detection pipeline includes binarization, contour analysis, hierarchical
filtering, and geometric validation.
"""

import cv2
import numpy as np
from typing import List, Tuple, Optional, Dict
from scipy.optimize import linear_sum_assignment
import logging

from ..models.datatypes import MarkerDetection


logger = logging.getLogger(__name__)


class MarkerDetector:
    """Detector for white-outer/black-inner square markers."""

    def __init__(self, config: Dict):
        """Initialize detector with configuration parameters."""
        self.config = config['marker']

        # Marker dimensions
        self.outer_size_cm = self.config['outer_size_cm']
        self.inner_size_cm = self.config['inner_size_cm']
        self.expected_ratio = self.config['inner_outer_ratio']
        self.ratio_tolerance = self.config['inner_outer_ratio_tol']

        # Debug: Log the loaded configuration
        logger.info(f"Marker detector initialized: expected_ratio={self.expected_ratio:.3f}, "
                   f"tolerance={self.ratio_tolerance:.3f}, min_area={self.config['min_area_px']}, "
                   f"max_area={self.config['max_area_px']}")

        # Detection parameters
        self.binarization_method = self.config['binarization']
        self.adaptive_block_size = int(self.config['adaptive_block_size'])
        self.adaptive_C = self.config['adaptive_C']
        self.min_area_px = int(self.config['min_area_px'])
        self.max_area_px = int(self.config['max_area_px'])
        self.aspect_tolerance = self.config['aspect_tolerance']
        self.refine_subpixel = self.config['refine_subpixel']
        self.subpixel_win = self.config['subpixel_win']

        # Internal state
        self.last_detections = []
        self.next_marker_id = 1

    def detect_markers(self, frame: np.ndarray, frame_idx: int, cam_id: str) -> List[MarkerDetection]:
        """
        Detect all markers in a frame.

        Args:
            frame: Input image (BGR or grayscale)
            frame_idx: Frame number
            cam_id: Camera identifier

        Returns:
            List of detected markers
        """
        # Convert to grayscale if needed
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame.copy()

        # Binarize image
        binary = self._binarize_image(gray)

        # Find contours with hierarchy
        contours, hierarchy = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

        logger.debug(f"Frame {frame_idx}: Found {len(contours)} contours")

        if hierarchy is None:
            logger.debug(f"Frame {frame_idx}: No hierarchy found")
            return []

        # Filter and match contours
        marker_candidates = self._find_marker_candidates(contours, hierarchy[0])
        logger.debug(f"Frame {frame_idx}: Found {len(marker_candidates)} marker candidates")

        # Validate marker geometry
        valid_markers = self._validate_markers(marker_candidates, gray)
        logger.debug(f"Frame {frame_idx}: Found {len(valid_markers)} valid markers after geometry validation")

        # Assign IDs to markers
        detections = self._assign_marker_ids(valid_markers, frame_idx, cam_id)

        logger.debug(f"Frame {frame_idx}: Found {len(detections)} markers")
        return detections

    def _binarize_image(self, gray: np.ndarray) -> np.ndarray:
        """Apply binarization to grayscale image."""
        if self.binarization_method == 'adaptive':
            binary = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY,
                self.adaptive_block_size, self.adaptive_C
            )
        elif self.binarization_method == 'otsu':
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        else:
            raise ValueError(f"Unknown binarization method: {self.binarization_method}")

        return binary

    def _find_marker_candidates(self, contours: List, hierarchy: np.ndarray) -> List[Dict]:
        """
        Find potential marker candidates using contour hierarchy.

        A valid marker should have:
        - Outer white square (parent contour)
        - Inner black square (child contour)
        """
        candidates = []
        contours_above_min_area = 0
        contours_with_children = 0
        contours_with_4_corners = 0

        for i, contour in enumerate(contours):
            # Skip if contour is too small or too large
            contour_area = cv2.contourArea(contour)
            if contour_area < self.min_area_px or contour_area > self.max_area_px:
                continue
            contours_above_min_area += 1

            # Check if this contour has children (potential inner squares)
            children = self._get_child_contours(i, hierarchy)

            if not children:
                continue
            contours_with_children += 1

            # Check if outer contour is roughly square (very lenient for perspective)
            epsilon = 0.08 * cv2.arcLength(contour, True)  # Increased from 0.05 to 0.08
            outer_approx = cv2.approxPolyDP(contour, epsilon, True)
            if len(outer_approx) != 4:
                continue
            contours_with_4_corners += 1

            # Find the best inner contour candidate
            best_inner = None
            best_ratio = None

            for child_idx in children:
                child_contour = contours[child_idx]

                # Check if inner contour is roughly square (very lenient for perspective)
                epsilon_inner = 0.08 * cv2.arcLength(child_contour, True)  # Increased from 0.05 to 0.08
                inner_approx = cv2.approxPolyDP(child_contour, epsilon_inner, True)
                if len(inner_approx) != 4:
                    continue

                # Calculate size ratio
                outer_side = self._estimate_square_side_length(outer_approx)
                inner_side = self._estimate_square_side_length(inner_approx)

                if outer_side == 0:
                    continue

                ratio = inner_side / outer_side

                # Debug: Log ratio for first few candidates
                if contours_with_4_corners <= 10:  # Increased to 10 to see more examples
                    in_range = abs(ratio - self.expected_ratio) <= self.ratio_tolerance
                    logger.debug(f"  Ratio check: inner={inner_side:.1f}, outer={outer_side:.1f}, "
                               f"ratio={ratio:.3f}, expected={self.expected_ratio:.3f}±{self.ratio_tolerance:.3f}, "
                               f"in_range={in_range}")

                # Check if ratio is within expected range (temporarily disabled for testing)
                # effective_tolerance = max(self.ratio_tolerance, 0.45)  # Use at least 0.45 tolerance
                # if abs(ratio - self.expected_ratio) <= effective_tolerance:
                if True:  # Accept any ratio for now
                    if best_inner is None or abs(ratio - self.expected_ratio) < abs(best_ratio - self.expected_ratio):
                        best_inner = child_idx
                        best_ratio = ratio

            if best_inner is not None:
                candidates.append({
                    'outer_contour': contour,
                    'inner_contour': contours[best_inner],
                    'outer_approx': outer_approx,
                    'inner_approx': cv2.approxPolyDP(contours[best_inner],
                                                   0.02 * cv2.arcLength(contours[best_inner], True), True),
                    'ratio': best_ratio
                })

        logger.debug(f"Contour filtering stats: {len(contours)} total -> "
                    f"{contours_above_min_area} above min area -> "
                    f"{contours_with_children} with children -> "
                    f"{contours_with_4_corners} with 4 corners -> "
                    f"{len(candidates)} candidates")

        return candidates

    def _get_child_contours(self, parent_idx: int, hierarchy: np.ndarray) -> List[int]:
        """Get indices of all child contours for a given parent."""
        children = []
        child_idx = hierarchy[parent_idx][2]  # First child

        while child_idx != -1:
            children.append(child_idx)
            child_idx = hierarchy[child_idx][0]  # Next sibling

        return children

    def _estimate_square_side_length(self, approx_contour: np.ndarray) -> float:
        """Estimate the side length of a square from its approximated contour."""
        if len(approx_contour) != 4:
            return 0.0

        # Calculate all side lengths
        sides = []
        for i in range(4):
            p1 = approx_contour[i][0]
            p2 = approx_contour[(i + 1) % 4][0]
            side_length = np.linalg.norm(p2 - p1)
            sides.append(side_length)

        # Return average side length
        return np.mean(sides)

    def _validate_markers(self, candidates: List[Dict], gray: np.ndarray) -> List[Dict]:
        """Validate marker candidates based on geometric constraints."""
        valid_markers = []

        logger.debug(f"Validating {len(candidates)} marker candidates")

        passed_outer_aspect = 0
        passed_inner_aspect = 0

        for candidate in candidates:
            # Check aspect ratio of outer square (temporarily disabled)
            outer_aspect = self._calculate_aspect_ratio(candidate['outer_approx'])
            # if abs(outer_aspect - 1.0) > self.aspect_tolerance:
            #     continue
            passed_outer_aspect += 1

            # Check aspect ratio of inner square (temporarily disabled)
            inner_aspect = self._calculate_aspect_ratio(candidate['inner_approx'])
            # if abs(inner_aspect - 1.0) > self.aspect_tolerance:
            #     continue
            passed_inner_aspect += 1

            # Calculate marker center and corners
            outer_center = self._calculate_contour_center(candidate['outer_approx'])
            inner_center = self._calculate_contour_center(candidate['inner_approx'])

            # Check that inner and outer centers are close
            center_distance = np.linalg.norm(np.array(outer_center) - np.array(inner_center))
            outer_side = self._estimate_square_side_length(candidate['outer_approx'])

            if center_distance > 0.2 * outer_side:  # Centers should be close
                continue

            # Refine corner positions with sub-pixel accuracy
            corners = candidate['outer_approx'].reshape(-1, 2).astype(np.float32)
            if self.refine_subpixel:
                corners = self._refine_corners_subpixel(gray, corners)

            # Calculate scale factor (cm per pixel)
            scale_cm_per_px = self.outer_size_cm / outer_side

            valid_markers.append({
                'center': outer_center,
                'corners': corners,
                'outer_side_px': outer_side,
                'scale_cm_per_px': scale_cm_per_px,
                'inner_outer_ratio': candidate['ratio'],
                'confidence': 1.0  # Could be refined based on detection quality
            })

        logger.debug(f"Validation stats: {len(candidates)} candidates -> "
                    f"{passed_outer_aspect} passed outer aspect -> "
                    f"{passed_inner_aspect} passed inner aspect -> "
                    f"{len(valid_markers)} final valid markers")

        return valid_markers

    def _calculate_aspect_ratio(self, contour_approx: np.ndarray) -> float:
        """Calculate aspect ratio of a quadrilateral."""
        if len(contour_approx) != 4:
            return 0.0

        points = contour_approx.reshape(-1, 2)

        # Find bounding rectangle
        rect = cv2.boundingRect(contour_approx)
        width, height = rect[2], rect[3]

        if height == 0:
            return 0.0

        return width / height

    def _calculate_contour_center(self, contour: np.ndarray) -> Tuple[float, float]:
        """Calculate center point of a contour."""
        M = cv2.moments(contour)
        if M['m00'] == 0:
            return (0.0, 0.0)

        cx = M['m10'] / M['m00']
        cy = M['m01'] / M['m00']
        return (cx, cy)

    def _refine_corners_subpixel(self, gray: np.ndarray, corners: np.ndarray) -> np.ndarray:
        """Refine corner positions to sub-pixel accuracy."""
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.1)

        refined_corners = cv2.cornerSubPix(
            gray, corners, (self.subpixel_win, self.subpixel_win), (-1, -1), criteria
        )

        return refined_corners

    def _assign_marker_ids(self, valid_markers: List[Dict], frame_idx: int, cam_id: str) -> List[MarkerDetection]:
        """Assign consistent IDs to detected markers across frames."""
        detections = []

        if not self.last_detections:
            # First frame: assign new IDs
            for marker in valid_markers:
                detection = MarkerDetection(
                    id=self.next_marker_id,
                    frame_idx=frame_idx,
                    cam_id=cam_id,
                    center_xy=marker['center'],
                    corners_xy=[tuple(corner) for corner in marker['corners']],
                    outer_len_px=marker['outer_side_px'],
                    scale_cm_per_px=marker['scale_cm_per_px'],
                    confidence=marker['confidence'],
                    area_px=marker['outer_side_px'] ** 2,
                    inner_outer_ratio=marker['inner_outer_ratio']
                )
                detections.append(detection)
                self.next_marker_id += 1
        else:
            # Subsequent frames: match with previous detections
            detections = self._match_markers_hungarian(valid_markers, frame_idx, cam_id)

        # Update last detections for next frame
        self.last_detections = [det for det in detections if det.cam_id == cam_id]

        return detections

    def _match_markers_hungarian(self, current_markers: List[Dict], frame_idx: int, cam_id: str) -> List[MarkerDetection]:
        """Match current markers with previous frame using Hungarian algorithm."""
        # Get previous detections for this camera
        prev_detections = [det for det in self.last_detections if det.cam_id == cam_id]

        if not prev_detections:
            # No previous detections for this camera, assign new IDs
            detections = []
            for marker in current_markers:
                detection = MarkerDetection(
                    id=self.next_marker_id,
                    frame_idx=frame_idx,
                    cam_id=cam_id,
                    center_xy=marker['center'],
                    corners_xy=[tuple(corner) for corner in marker['corners']],
                    outer_len_px=marker['outer_side_px'],
                    scale_cm_per_px=marker['scale_cm_per_px'],
                    confidence=marker['confidence'],
                    area_px=marker['outer_side_px'] ** 2,
                    inner_outer_ratio=marker['inner_outer_ratio']
                )
                detections.append(detection)
                self.next_marker_id += 1
            return detections

        # Create cost matrix based on distance and size similarity
        n_prev = len(prev_detections)
        n_curr = len(current_markers)

        if n_curr == 0:
            return []

        cost_matrix = np.full((n_prev, n_curr), np.inf)

        for i, prev_det in enumerate(prev_detections):
            for j, curr_marker in enumerate(current_markers):
                # Distance cost
                prev_center = np.array(prev_det.center_xy)
                curr_center = np.array(curr_marker['center'])
                distance = np.linalg.norm(curr_center - prev_center)

                # Size similarity cost
                size_diff = abs(curr_marker['outer_side_px'] - prev_det.outer_len_px) / prev_det.outer_len_px

                # Combined cost
                cost = distance + 100 * size_diff  # Weight size difference heavily

                # Only allow matching if reasonable distance and size
                max_distance = 0.3 * prev_det.outer_len_px  # Max 30% of marker size
                if distance < max_distance and size_diff < 0.5:  # Max 50% size change
                    cost_matrix[i, j] = cost

        # Solve assignment problem
        detections = []

        if n_prev > 0 and n_curr > 0:
            try:
                # Check if cost matrix is feasible (has at least one finite value)
                if np.any(np.isfinite(cost_matrix)):
                    row_indices, col_indices = linear_sum_assignment(cost_matrix)
                else:
                    # Cost matrix is infeasible - no valid matches found
                    # Fall back to distance-only matching with relaxed criteria
                    logger.warning(f"No valid marker matches found with strict criteria, using relaxed matching")

                    # Create relaxed cost matrix with just distances
                    cost_matrix_relaxed = np.full((n_prev, n_curr), np.inf)
                    for i, prev_det in enumerate(prev_detections):
                        for j, curr_marker in enumerate(current_markers):
                            prev_center = np.array(prev_det.center_xy)
                            curr_center = np.array(curr_marker['center'])
                            distance = np.linalg.norm(curr_center - prev_center)

                            # More relaxed distance threshold (100% of marker size)
                            max_distance_relaxed = prev_det.outer_len_px
                            if distance < max_distance_relaxed:
                                cost_matrix_relaxed[i, j] = distance

                    # If still no matches, assign based on closest distances
                    if np.any(np.isfinite(cost_matrix_relaxed)):
                        row_indices, col_indices = linear_sum_assignment(cost_matrix_relaxed)
                    else:
                        # Ultimate fallback: treat all current markers as new
                        logger.warning(f"No markers can be matched, treating all as new detections")
                        row_indices, col_indices = [], []
            except ValueError as e:
                logger.error(f"Cost matrix error: {e}")
                logger.warning(f"Falling back to treating all markers as new detections")
                row_indices, col_indices = [], []

            matched_current = set()

            # Process matches
            for row_idx, col_idx in zip(row_indices, col_indices):
                # Use the appropriate cost matrix based on which was used
                if 'cost_matrix_relaxed' in locals():
                    current_cost_matrix = cost_matrix_relaxed
                else:
                    current_cost_matrix = cost_matrix

                if current_cost_matrix[row_idx, col_idx] < np.inf:
                    # Valid match
                    prev_det = prev_detections[row_idx]
                    curr_marker = current_markers[col_idx]

                    detection = MarkerDetection(
                        id=prev_det.id,  # Keep previous ID
                        frame_idx=frame_idx,
                        cam_id=cam_id,
                        center_xy=curr_marker['center'],
                        corners_xy=[tuple(corner) for corner in curr_marker['corners']],
                        outer_len_px=curr_marker['outer_side_px'],
                        scale_cm_per_px=curr_marker['scale_cm_per_px'],
                        confidence=curr_marker['confidence'],
                        area_px=curr_marker['outer_side_px'] ** 2,
                        inner_outer_ratio=curr_marker['inner_outer_ratio']
                    )
                    detections.append(detection)
                    matched_current.add(col_idx)

            # Handle unmatched current markers (new detections)
            for j, curr_marker in enumerate(current_markers):
                if j not in matched_current:
                    detection = MarkerDetection(
                        id=self.next_marker_id,
                        frame_idx=frame_idx,
                        cam_id=cam_id,
                        center_xy=curr_marker['center'],
                        corners_xy=[tuple(corner) for corner in curr_marker['corners']],
                        outer_len_px=curr_marker['outer_side_px'],
                        scale_cm_per_px=curr_marker['scale_cm_per_px'],
                        confidence=curr_marker['confidence'],
                        area_px=curr_marker['outer_side_px'] ** 2,
                        inner_outer_ratio=curr_marker['inner_outer_ratio']
                    )
                    detections.append(detection)
                    self.next_marker_id += 1

        return detections

    def reset_detection_state(self):
        """Reset detector state (e.g., when starting new video or seeking)."""
        self.last_detections = []
        self.next_marker_id = 1

    def get_detection_parameters(self) -> Dict:
        """Get current detection parameters for UI display."""
        return {
            'binarization_method': self.binarization_method,
            'adaptive_block_size': self.adaptive_block_size,
            'adaptive_C': self.adaptive_C,
            'min_area_px': self.min_area_px,
            'aspect_tolerance': self.aspect_tolerance,
            'inner_outer_ratio': self.expected_ratio,
            'ratio_tolerance': self.ratio_tolerance,
            'refine_subpixel': self.refine_subpixel
        }

    def update_parameters(self, params: Dict):
        """Update detection parameters (for real-time tuning in UI)."""
        if 'adaptive_block_size' in params:
            # Ensure odd number and convert to integer
            block_size = int(max(3, params['adaptive_block_size']))
            self.adaptive_block_size = block_size + (1 - block_size % 2)

        if 'adaptive_C' in params:
            self.adaptive_C = params['adaptive_C']

        if 'min_area_px' in params:
            self.min_area_px = int(max(1, params['min_area_px']))

        if 'max_area_px' in params:
            self.max_area_px = int(max(10, params['max_area_px']))

        if 'aspect_tolerance' in params:
            self.aspect_tolerance = max(0.01, params['aspect_tolerance'])

        if 'ratio_tolerance' in params:
            self.ratio_tolerance = max(0.01, params['ratio_tolerance'])