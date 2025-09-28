"""Video seek bar widget for frame navigation."""

from PyQt6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QSlider, QLabel, QPushButton, QSpinBox
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont


class VideoSeekBar(QWidget):
    """Custom video seek bar with frame navigation controls."""

    frameChanged = pyqtSignal(int)  # Emitted when frame position changes
    playStateChanged = pyqtSignal(bool)  # Emitted when play/pause state changes

    def __init__(self, parent=None):
        super().__init__(parent)
        self.total_frames = 1000
        self.current_frame = 0
        self.fps = 30.0
        self.is_playing = False

        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Frame slider
        slider_layout = QHBoxLayout()

        self.frame_slider = QSlider(Qt.Orientation.Horizontal)
        self.frame_slider.setMinimum(0)
        self.frame_slider.setMaximum(self.total_frames - 1)
        self.frame_slider.setValue(0)
        self.frame_slider.valueChanged.connect(self.on_slider_changed)

        slider_layout.addWidget(self.frame_slider)

        # Controls
        controls_layout = QHBoxLayout()

        # Play/Pause button
        self.play_button = QPushButton("▶")
        self.play_button.setFixedSize(40, 30)
        self.play_button.clicked.connect(self.toggle_play)
        controls_layout.addWidget(self.play_button)

        # Previous frame
        prev_button = QPushButton("◀")
        prev_button.setFixedSize(30, 30)
        prev_button.clicked.connect(self.previous_frame)
        controls_layout.addWidget(prev_button)

        # Next frame
        next_button = QPushButton("▶")
        next_button.setFixedSize(30, 30)
        next_button.clicked.connect(self.next_frame)
        controls_layout.addWidget(next_button)

        # Frame input
        controls_layout.addWidget(QLabel("Frame:"))
        self.frame_spinbox = QSpinBox()
        self.frame_spinbox.setMinimum(0)
        self.frame_spinbox.setMaximum(self.total_frames - 1)
        self.frame_spinbox.valueChanged.connect(self.on_spinbox_changed)
        controls_layout.addWidget(self.frame_spinbox)

        # Time display
        self.time_label = QLabel("00:00.000")
        self.time_label.setFont(QFont("monospace"))
        controls_layout.addWidget(self.time_label)

        controls_layout.addStretch()

        layout.addLayout(slider_layout)
        layout.addLayout(controls_layout)

        self.setLayout(layout)
        self.update_time_display()

    def set_video_info(self, total_frames: int, fps: float):
        """Set video information."""
        self.total_frames = total_frames
        self.fps = fps

        self.frame_slider.setMaximum(total_frames - 1)
        self.frame_spinbox.setMaximum(total_frames - 1)

        self.update_time_display()

    def set_frame(self, frame: int):
        """Set current frame position."""
        frame = max(0, min(frame, self.total_frames - 1))
        if frame != self.current_frame:
            self.current_frame = frame

            # Update controls without triggering signals
            self.frame_slider.blockSignals(True)
            self.frame_spinbox.blockSignals(True)

            self.frame_slider.setValue(frame)
            self.frame_spinbox.setValue(frame)

            self.frame_slider.blockSignals(False)
            self.frame_spinbox.blockSignals(False)

            self.update_time_display()

    def on_slider_changed(self, frame: int):
        """Handle slider value change."""
        self.set_frame(frame)
        self.frameChanged.emit(frame)

    def on_spinbox_changed(self, frame: int):
        """Handle spinbox value change."""
        self.set_frame(frame)
        self.frameChanged.emit(frame)

    def toggle_play(self):
        """Toggle play/pause state."""
        self.is_playing = not self.is_playing
        self.play_button.setText("⏸" if self.is_playing else "▶")
        self.playStateChanged.emit(self.is_playing)

    def previous_frame(self):
        """Go to previous frame."""
        self.set_frame(self.current_frame - 1)
        self.frameChanged.emit(self.current_frame)

    def next_frame(self):
        """Go to next frame."""
        self.set_frame(self.current_frame + 1)
        self.frameChanged.emit(self.current_frame)

    def update_time_display(self):
        """Update time display."""
        if self.fps > 0:
            time_seconds = self.current_frame / self.fps
            minutes = int(time_seconds // 60)
            seconds = time_seconds % 60
            self.time_label.setText(f"{minutes:02d}:{seconds:06.3f}")
        else:
            self.time_label.setText("00:00.000")