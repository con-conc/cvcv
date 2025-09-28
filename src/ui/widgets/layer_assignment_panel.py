"""Layer assignment panel for manual marker grouping."""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                            QListWidget, QListWidgetItem, QPushButton, QGroupBox,
                            QSpinBox, QComboBox)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPalette
from typing import Dict, List

from ...models.datatypes import LayerAssignment


class LayerAssignmentPanel(QWidget):
    \"\"\"Panel for viewing and editing layer assignments.\"\"\"

    assignmentChanged = pyqtSignal()  # Emitted when assignment changes

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layer_assignment = LayerAssignment(3)
        self.marker_colors = {}  # {marker_id: color}

        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Controls
        controls_layout = QHBoxLayout()

        controls_layout.addWidget(QLabel(\"Layers:\"))
        self.layers_spinbox = QSpinBox()
        self.layers_spinbox.setMinimum(1)
        self.layers_spinbox.setMaximum(10)
        self.layers_spinbox.setValue(3)
        self.layers_spinbox.valueChanged.connect(self.on_layers_changed)
        controls_layout.addWidget(self.layers_spinbox)

        auto_button = QPushButton(\"Auto Assign\")
        auto_button.clicked.connect(self.auto_assign_requested)
        controls_layout.addWidget(auto_button)

        reset_button = QPushButton(\"Reset\")
        reset_button.clicked.connect(self.reset_assignment)
        controls_layout.addWidget(reset_button)

        controls_layout.addStretch()

        layout.addLayout(controls_layout)

        # Layer lists
        self.layer_lists = []
        self.layer_groups = []

        for i in range(3):  # Start with 3 layers
            group = QGroupBox(f\"Layer {i + 1}\")
            group_layout = QVBoxLayout()

            marker_list = QListWidget()
            marker_list.setAcceptDrops(True)
            marker_list.setDragDropMode(QListWidget.DragDropMode.DragDrop)
            marker_list.setDefaultDropAction(Qt.DropAction.MoveAction)
            marker_list.itemChanged.connect(self.on_item_changed)

            group_layout.addWidget(marker_list)
            group.setLayout(group_layout)

            self.layer_lists.append(marker_list)
            self.layer_groups.append(group)
            layout.addWidget(group)

        layout.addStretch()
        self.setLayout(layout)

    def set_layer_assignment(self, assignment: LayerAssignment):
        \"\"\"Set the layer assignment to display.\"\"\"
        self.layer_assignment = assignment

        # Update number of layers if needed
        if assignment.n_layers != len(self.layer_lists):
            self.layers_spinbox.setValue(assignment.n_layers)
            self.on_layers_changed(assignment.n_layers)

        self.update_display()

    def update_display(self):
        \"\"\"Update the display with current assignment.\"\"\"
        # Clear all lists
        for marker_list in self.layer_lists:
            marker_list.clear()

        # Populate lists
        for layer_idx in range(self.layer_assignment.n_layers):
            marker_ids = self.layer_assignment.get_markers_in_layer(layer_idx)
            marker_list = self.layer_lists[layer_idx]

            for marker_id in sorted(marker_ids):
                item = QListWidgetItem(f\"Marker {marker_id}\")
                item.setData(Qt.ItemDataRole.UserRole, marker_id)

                # Set color if available
                if marker_id in self.marker_colors:
                    color = self.marker_colors[marker_id]
                    item.setBackground(color)

                marker_list.addItem(item)

    def on_layers_changed(self, n_layers: int):
        \"\"\"Handle change in number of layers.\"\"\"
        # Hide/show layer groups as needed
        for i, group in enumerate(self.layer_groups):
            if i < n_layers:
                group.setVisible(True)
                group.setTitle(f\"Layer {i + 1}\")
            else:
                group.setVisible(False)

        # Update assignment
        old_assignment = self.layer_assignment.assignments.copy()
        self.layer_assignment = LayerAssignment(n_layers)

        # Reassign markers, wrapping around if fewer layers
        for marker_id, old_layer in old_assignment.items():
            new_layer = old_layer % n_layers
            self.layer_assignment.assign_marker(marker_id, new_layer)

        self.update_display()
        self.assignmentChanged.emit()

    def on_item_changed(self):
        \"\"\"Handle item changes (drag and drop).\"\"\"
        # Rebuild assignment from current UI state
        new_assignments = {}

        for layer_idx, marker_list in enumerate(self.layer_lists):
            for row in range(marker_list.count()):
                item = marker_list.item(row)
                marker_id = item.data(Qt.ItemDataRole.UserRole)
                new_assignments[marker_id] = layer_idx

        self.layer_assignment.assignments = new_assignments
        self.assignmentChanged.emit()

    def auto_assign_requested(self):
        \"\"\"Signal that auto assignment is requested.\"\"\"
        # This would be connected to the main application's auto-assignment logic
        pass

    def reset_assignment(self):
        \"\"\"Reset all assignments.\"\"\"
        self.layer_assignment = LayerAssignment(self.layer_assignment.n_layers)
        self.update_display()
        self.assignmentChanged.emit()

    def set_marker_colors(self, colors: Dict[int, QColor]):
        \"\"\"Set colors for markers.\"\"\"
        self.marker_colors = colors
        self.update_display()

    def add_marker(self, marker_id: int, layer_idx: int = 0):
        \"\"\"Add a new marker to the assignment.\"\"\"
        self.layer_assignment.assign_marker(marker_id, layer_idx)
        self.update_display()

    def remove_marker(self, marker_id: int):
        \"\"\"Remove a marker from the assignment.\"\"\"
        if marker_id in self.layer_assignment.assignments:
            del self.layer_assignment.assignments[marker_id]
            self.update_display()

    def get_assignment(self) -> LayerAssignment:
        \"\"\"Get current layer assignment.\"\"\"
        return self.layer_assignment"