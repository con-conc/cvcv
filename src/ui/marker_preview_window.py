"""Marker detection preview window for parameter tuning."""

import sys
import cv2
import numpy as np
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                            QLabel, QSlider, QSpinBox, QDoubleSpinBox, QComboBox, QPushButton,
                            QGroupBox, QCheckBox, QSplitter, QSizePolicy)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap, QPainter, QPen, QColor
import yaml
import logging

from .widgets.video_seekbar import VideoSeekBar
from ..core.marker_detection import MarkerDetector
from ..core.sync import CameraSynchronizer

logger = logging.getLogger(__name__)


class MarkerPreviewWindow(QMainWindow):
    """Window for previewing marker detection and tuning parameters."""

    def __init__(self, config_path: str):
        super().__init__()

        # Load configuration
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        self.detector = MarkerDetector(self.config)
        self.synchronizer = CameraSynchronizer(self.config)

        self.current_frame = None
        self.current_detections = []
        self.current_cam_id = "cam1"

        self.init_ui()
        self.load_videos()

    def init_ui(self):
        self.setWindowTitle("Marker Detection Preview")
        self.setGeometry(100, 100, 1400, 900)  # Larger default size
        # Optionally start maximized for full screen usage
        # self.showMaximized()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout()

        # Left side: Image display
        left_widget = QWidget()
        left_layout = QVBoxLayout()

        # Camera selection
        cam_layout = QHBoxLayout()
        cam_layout.addWidget(QLabel("Camera:"))
        self.cam_combo = QComboBox()
        self.cam_combo.addItems(["cam1", "cam2", "cam3"])
        self.cam_combo.currentTextChanged.connect(self.on_camera_changed)
        cam_layout.addWidget(self.cam_combo)
        cam_layout.addStretch()
        left_layout.addLayout(cam_layout)

        # Image display that fills available height
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setScaledContents(False)  # Don't scale contents automatically
        self.image_label.setStyleSheet("border: 1px solid gray")
        self.image_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )
        left_layout.addWidget(self.image_label)

        left_widget.setLayout(left_layout)

        # Right side: Parameter controls
        right_widget = QWidget()
        right_layout = QVBoxLayout()

        # Video seekbar controls
        seekbar_group = QGroupBox("Video Controls")
        seekbar_layout = QVBoxLayout()

        self.seekbar = VideoSeekBar()
        self.seekbar.frameChanged.connect(self.on_frame_changed)
        seekbar_layout.addWidget(self.seekbar)

        seekbar_group.setLayout(seekbar_layout)
        right_layout.addWidget(seekbar_group)

        # Detection parameters
        detection_group = QGroupBox("Detection Parameters")
        detection_layout = QVBoxLayout()

        # Binarization method
        bin_layout = QHBoxLayout()
        bin_layout.addWidget(QLabel("Binarization:"))
        self.bin_combo = QComboBox()
        self.bin_combo.addItems(["adaptive", "otsu"])
        self.bin_combo.setCurrentText(self.config['marker']['binarization'])
        self.bin_combo.currentTextChanged.connect(self.update_detection)
        bin_layout.addWidget(self.bin_combo)
        detection_layout.addLayout(bin_layout)

        # Adaptive block size
        self.block_size_input_layout = self.create_param_input(
            "Block Size:", 3, 99, self.config['marker']['adaptive_block_size'],
            self.update_detection
        )
        detection_layout.addLayout(self.block_size_input_layout)

        # Adaptive C
        self.adaptive_c_input_layout = self.create_param_input(
            "Adaptive C:", 0, 20, self.config['marker']['adaptive_C'],
            self.update_detection
        )
        detection_layout.addLayout(self.adaptive_c_input_layout)

        # Min area
        self.min_area_input_layout = self.create_param_input(
            "Min Area:", 10, 5000, self.config['marker']['min_area_px'],
            self.update_detection
        )
        detection_layout.addLayout(self.min_area_input_layout)

        # Max area
        self.max_area_input_layout = self.create_param_input(
            "Max Area:", 100, 10000, self.config['marker']['max_area_px'],
            self.update_detection
        )
        detection_layout.addLayout(self.max_area_input_layout)

        # Aspect tolerance
        self.aspect_tol_input_layout = self.create_param_input(
            "Aspect Tol:", 0.01, 1.0, self.config['marker']['aspect_tolerance'],
            self.update_detection, is_integer=False
        )
        detection_layout.addLayout(self.aspect_tol_input_layout)

        # Ratio tolerance
        self.ratio_tol_input_layout = self.create_param_input(
            "Ratio Tol:", 0.01, 1.0, self.config['marker']['inner_outer_ratio_tol'],
            self.update_detection, is_integer=False
        )
        detection_layout.addLayout(self.ratio_tol_input_layout)

        # Sub-pixel refinement
        self.subpixel_check = QCheckBox("Sub-pixel Refinement")
        self.subpixel_check.setChecked(self.config['marker']['refine_subpixel'])
        self.subpixel_check.toggled.connect(self.update_detection)
        detection_layout.addWidget(self.subpixel_check)

        detection_group.setLayout(detection_layout)
        right_layout.addWidget(detection_group)

        # Detection results
        results_group = QGroupBox("Detection Results")
        results_layout = QVBoxLayout()

        self.results_label = QLabel("No detections")
        results_layout.addWidget(self.results_label)

        results_group.setLayout(results_layout)
        right_layout.addWidget(results_group)

        # Action buttons
        button_layout = QHBoxLayout()

        snapshot_btn = QPushButton("Save Snapshot")
        snapshot_btn.clicked.connect(self.save_snapshot)
        button_layout.addWidget(snapshot_btn)

        reset_btn = QPushButton("Reset Parameters")
        reset_btn.clicked.connect(self.reset_parameters)
        button_layout.addWidget(reset_btn)

        right_layout.addLayout(button_layout)
        right_layout.addStretch()

        right_widget.setLayout(right_layout)

        # Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([800, 400])

        main_layout.addWidget(splitter)
        central_widget.setLayout(main_layout)

    def create_param_slider(self, label: str, min_val: float, max_val: float,
                           current_val: float, callback, scale: int = 1, step: int = 1) -> QHBoxLayout:
        """Create a parameter slider with label and value display."""
        layout = QHBoxLayout()

        layout.addWidget(QLabel(label))

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(int(min_val * scale))
        slider.setMaximum(int(max_val * scale))
        slider.setValue(int(current_val * scale))
        slider.setSingleStep(step)

        value_label = QLabel(str(current_val))
        value_label.setMinimumWidth(50)

        def on_value_changed(value):
            actual_value = value / scale
            value_label.setText(f"{actual_value:.2f}" if scale > 1 else str(int(actual_value)))
            callback()

        slider.valueChanged.connect(on_value_changed)

        layout.addWidget(slider)
        layout.addWidget(value_label)

        # Store references for later access
        setattr(self, f"{label.lower().replace(' ', '_').replace(':', '')}_slider_obj", slider)
        setattr(self, f"{label.lower().replace(' ', '_').replace(':', '')}_scale", scale)

        return layout

    def create_param_input(self, label: str, min_val: float, max_val: float,
                          current_val: float, callback, is_integer: bool = True, decimals: int = 2) -> QHBoxLayout:
        """Create a parameter input field with label and direct number input."""
        layout = QHBoxLayout()

        layout.addWidget(QLabel(label))

        if is_integer:
            spinbox = QSpinBox()
            spinbox.setMinimum(int(min_val))
            spinbox.setMaximum(int(max_val))
            spinbox.setValue(int(current_val))
        else:
            spinbox = QDoubleSpinBox()
            spinbox.setMinimum(min_val)
            spinbox.setMaximum(max_val)
            spinbox.setValue(current_val)
            spinbox.setDecimals(decimals)
            spinbox.setSingleStep(0.01)

        spinbox.valueChanged.connect(callback)
        layout.addWidget(spinbox)

        # Store reference for later access
        param_name = label.lower().replace(' ', '_').replace(':', '')
        setattr(self, f"{param_name}_input", spinbox)

        return layout

    def load_videos(self):
        """Load video files and initialize synchronizer."""
        video_paths = self.config['paths']['videos']

        success = self.synchronizer.initialize_videos(video_paths)
        if not success:
            logger.error("Failed to load videos")
            return

        # Set video info for seekbar
        if self.current_cam_id in self.synchronizer.total_frames:
            total_frames = self.synchronizer.total_frames[self.current_cam_id]
            fps = self.synchronizer.frame_rates[self.current_cam_id]
            self.seekbar.set_video_info(total_frames, fps)

        # Load first frame
        self.load_frame(0)

    def on_camera_changed(self, cam_id: str):
        """Handle camera selection change."""
        self.current_cam_id = cam_id

        # Update seekbar for new camera
        if cam_id in self.synchronizer.total_frames:
            total_frames = self.synchronizer.total_frames[cam_id]
            fps = self.synchronizer.frame_rates[cam_id]
            self.seekbar.set_video_info(total_frames, fps)

        # Reload current frame
        self.load_frame(self.seekbar.current_frame)

    def on_frame_changed(self, frame_idx: int):
        """Handle frame change from seekbar."""
        self.load_frame(frame_idx)

    def load_frame(self, frame_idx: int):
        """Load and display a specific frame."""
        frame, _ = self.synchronizer.get_synchronized_frame(self.current_cam_id, frame_idx)

        if frame is not None:
            self.current_frame = frame
            self.update_detection()
        else:
            self.current_frame = None
            self.image_label.setText("Frame not available")

    def update_detection(self):
        """Update detection with current parameters."""
        if self.current_frame is None:
            return

        # Update detector parameters
        params = {
            'binarization': self.bin_combo.currentText(),
            'adaptive_block_size': self.get_input_value('block_size'),
            'adaptive_C': self.get_input_value('adaptive_c'),
            'min_area_px': self.get_input_value('min_area'),
            'max_area_px': self.get_input_value('max_area'),
            'aspect_tolerance': self.get_input_value('aspect_tol'),
            'ratio_tolerance': self.get_input_value('ratio_tol'),
            'refine_subpixel': self.subpixel_check.isChecked()
        }

        self.detector.update_parameters(params)

        # Run detection
        self.current_detections = self.detector.detect_markers(
            self.current_frame, self.seekbar.current_frame, self.current_cam_id
        )

        # Debug: Log detection results
        logger.info(f"Frame {self.seekbar.current_frame}: Detected {len(self.current_detections)} markers")
        if self.current_detections:
            for i, det in enumerate(self.current_detections):
                logger.info(f"  Marker {i}: center=({det.center_xy[0]:.1f}, {det.center_xy[1]:.1f}), "
                           f"size={det.outer_len_px:.1f}px, ratio={det.inner_outer_ratio:.2f}")

        # Update display
        self.display_frame_with_detections()
        self.update_results_display()

    def get_slider_value(self, param_name: str) -> float:
        """Get current value from a parameter slider."""
        slider = getattr(self, f"{param_name}_slider_obj")
        scale = getattr(self, f"{param_name}_scale")
        return slider.value() / scale

    def get_input_value(self, param_name: str) -> float:
        """Get current value from a parameter input field."""
        input_field = getattr(self, f"{param_name}_input")
        return input_field.value()

    def display_frame_with_detections(self):
        """Display frame with detection overlays."""
        if self.current_frame is None:
            return

        # Convert to RGB for Qt
        display_frame = cv2.cvtColor(self.current_frame, cv2.COLOR_BGR2RGB)

        # Calculate scale factor based on available widget space
        original_height, original_width = display_frame.shape[:2]

        # Get available space in the image label (subtract some padding)
        available_width = self.image_label.width() - 20 if self.image_label.width() > 20 else 800
        available_height = self.image_label.height() - 20 if self.image_label.height() > 20 else 600

        scale_x = available_width / original_width
        scale_y = available_height / original_height
        scale_factor = min(scale_x, scale_y, 1.0)  # Don't upscale, maintain aspect ratio

        # Draw detections on original resolution image first
        for detection in self.current_detections:
            # Draw outer corners
            corners = np.array(detection.corners_xy, dtype=np.int32)
            cv2.polylines(display_frame, [corners], True, (0, 255, 0), 2)

            # Draw center
            center = tuple(map(int, detection.center_xy))
            cv2.circle(display_frame, center, 5, (255, 0, 0), -1)

            # Draw ID
            cv2.putText(display_frame, str(detection.id),
                       (center[0] + 10, center[1] - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)

        # Convert to QPixmap and display
        h, w, ch = display_frame.shape
        bytes_per_line = ch * w
        qt_image = QImage(display_frame.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)

        # Create pixmap from original resolution image
        original_pixmap = QPixmap.fromImage(qt_image)

        # Scale for display while maintaining aspect ratio
        new_width = int(original_width * scale_factor)
        new_height = int(original_height * scale_factor)
        scaled_pixmap = original_pixmap.scaled(
            new_width, new_height,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        # Update image label
        self.image_label.setPixmap(scaled_pixmap)

    def update_results_display(self):
        """Update detection results display."""
        if not self.current_detections:
            self.results_label.setText("No detections")
            return

        result_text = f"Found {len(self.current_detections)} markers\n"

        for det in self.current_detections:
            result_text += f"ID {det.id}: ({det.center_xy[0]:.1f}, {det.center_xy[1]:.1f})\n"
            result_text += f"  Size: {det.outer_len_px:.1f}px\n"
            result_text += f"  Ratio: {det.inner_outer_ratio:.2f}\n"

        self.results_label.setText(result_text)

    def save_snapshot(self):
        """Save current frame with detections."""
        if self.current_frame is None:
            return

        # Save frame with overlays
        output_frame = self.current_frame.copy()

        for detection in self.current_detections:
            corners = np.array(detection.corners_xy, dtype=np.int32)
            cv2.polylines(output_frame, [corners], True, (0, 255, 0), 2)

            center = tuple(map(int, detection.center_xy))
            cv2.circle(output_frame, center, 5, (255, 0, 0), -1)

            cv2.putText(output_frame, str(detection.id),
                       (center[0] + 10, center[1] - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        filename = f"marker_detection_frame_{self.seekbar.current_frame:06d}.jpg"
        cv2.imwrite(filename, output_frame)
        logger.info(f"Snapshot saved: {filename}")

    def reset_parameters(self):
        """Reset all parameters to config defaults."""
        # Reset UI controls
        self.bin_combo.setCurrentText(self.config['marker']['binarization'])

        # Reset input fields to config defaults
        self.block_size_input.setValue(self.config['marker']['adaptive_block_size'])
        self.adaptive_c_input.setValue(self.config['marker']['adaptive_C'])
        self.min_area_input.setValue(self.config['marker']['min_area_px'])
        self.max_area_input.setValue(self.config['marker']['max_area_px'])
        self.aspect_tol_input.setValue(self.config['marker']['aspect_tolerance'])
        self.ratio_tol_input.setValue(self.config['marker']['inner_outer_ratio_tol'])

        self.subpixel_check.setChecked(self.config['marker']['refine_subpixel'])

        self.update_detection()

    def resizeEvent(self, event):
        """Handle window resize events to adjust video display."""
        super().resizeEvent(event)
        # Refresh the display when window is resized
        if hasattr(self, 'current_frame') and self.current_frame is not None:
            self.display_frame_with_detections()