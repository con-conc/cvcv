"""Layer grouping module for automatic and manual marker clustering."""

import numpy as np
from sklearn.cluster import KMeans
from typing import Dict, List, Tuple, Optional
import logging

from ..models.datatypes import LayerAssignment, MarkerDetection, Track3D

logger = logging.getLogger(__name__)

class LayerGrouper:
    """Handles automatic and manual grouping of markers into structural layers."""

    def __init__(self, config: Dict):
        self.config = config['layers']
        self.n_layers = self.config['n_layers']
        self.assign_method = self.config['assign']
        self.axis = self.config['axis']
        self.manual_mapping = self.config.get('manual_mapping', {})

    def assign_layers_auto(self, detections: List[MarkerDetection] = None, 
                          tracks_3d: Dict[int, Track3D] = None) -> LayerAssignment:
        """Automatically assign markers to layers using clustering."""
        
        if self.axis == 'image_y' and detections:
            return self._cluster_by_image_y(detections)
        elif self.axis == 'world_z' and tracks_3d:
            return self._cluster_by_world_z(tracks_3d)
        else:
            logger.warning("Insufficient data for auto layer assignment")
            return LayerAssignment(self.n_layers)

    def _cluster_by_image_y(self, detections: List[MarkerDetection]) -> LayerAssignment:
        """Cluster markers by image Y coordinate."""
        if len(detections) < self.n_layers:
            assignment = LayerAssignment(self.n_layers)
            for i, det in enumerate(detections):
                assignment.assign_marker(det.id, i % self.n_layers)
            return assignment

        # Extract Y coordinates
        y_coords = [det.center_xy[1] for det in detections]
        marker_ids = [det.id for det in detections]
        
        # K-means clustering
        kmeans = KMeans(n_clusters=self.n_layers, random_state=42, n_init=10)
        labels = kmeans.fit_predict(np.array(y_coords).reshape(-1, 1))
        
        # Sort clusters by Y coordinate (top to bottom)
        cluster_centers = [(i, kmeans.cluster_centers_[i][0]) for i in range(self.n_layers)]
        cluster_centers.sort(key=lambda x: x[1])  # Sort by Y coordinate
        
        # Create mapping from old labels to sorted labels
        label_mapping = {old_label: new_label for new_label, (old_label, _) in enumerate(cluster_centers)}
        
        assignment = LayerAssignment(self.n_layers)
        for marker_id, label in zip(marker_ids, labels):
            assignment.assign_marker(marker_id, label_mapping[label])
            
        logger.info(f"Auto-assigned {len(marker_ids)} markers to {self.n_layers} layers by image Y")
        return assignment

    def _cluster_by_world_z(self, tracks_3d: Dict[int, Track3D]) -> LayerAssignment:
        """Cluster markers by world Z coordinate."""
        if len(tracks_3d) < self.n_layers:
            assignment = LayerAssignment(self.n_layers)
            for i, marker_id in enumerate(tracks_3d.keys()):
                assignment.assign_marker(marker_id, i % self.n_layers)
            return assignment

        # Extract average Z coordinates
        z_coords = []
        marker_ids = []
        
        for marker_id, track in tracks_3d.items():
            if track.XYZ:
                avg_z = np.mean([point[2] for point in track.XYZ])
                z_coords.append(avg_z)
                marker_ids.append(marker_id)
        
        if len(z_coords) < self.n_layers:
            assignment = LayerAssignment(self.n_layers)
            for i, marker_id in enumerate(marker_ids):
                assignment.assign_marker(marker_id, i % self.n_layers)
            return assignment

        # K-means clustering
        kmeans = KMeans(n_clusters=self.n_layers, random_state=42, n_init=10)
        labels = kmeans.fit_predict(np.array(z_coords).reshape(-1, 1))
        
        # Sort clusters by Z coordinate
        cluster_centers = [(i, kmeans.cluster_centers_[i][0]) for i in range(self.n_layers)]
        cluster_centers.sort(key=lambda x: x[1])
        
        label_mapping = {old_label: new_label for new_label, (old_label, _) in enumerate(cluster_centers)}
        
        assignment = LayerAssignment(self.n_layers)
        for marker_id, label in zip(marker_ids, labels):
            assignment.assign_marker(marker_id, label_mapping[label])
            
        logger.info(f"Auto-assigned {len(marker_ids)} markers to {self.n_layers} layers by world Z")
        return assignment

    def apply_manual_assignment(self, assignment: LayerAssignment) -> LayerAssignment:
        """Apply manual marker-to-layer mappings."""
        for marker_id, layer_idx in self.manual_mapping.items():
            assignment.assign_marker(int(marker_id), layer_idx)
        
        logger.info(f"Applied {len(self.manual_mapping)} manual layer assignments")
        return assignment

    def get_layer_statistics(self, assignment: LayerAssignment) -> Dict:
        """Get statistics about layer assignment."""
        stats = {
            'total_markers': len(assignment.assignments),
            'layers': {}
        }
        
        for layer_idx in range(assignment.n_layers):
            markers = assignment.get_markers_in_layer(layer_idx)
            stats['layers'][layer_idx] = {
                'marker_count': len(markers),
                'marker_ids': markers
            }
        
        return stats