"""I/O utilities for loading/saving data and configurations."""

import yaml
import json
import csv
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict, List, Any, Optional
import logging

from ..models.datatypes import ProcessingResults, TimeSeries, CameraParameters

logger = logging.getLogger(__name__)


def load_config(config_path: str) -> Dict[str, Any]:
    """Load configuration from YAML file."""
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        logger.info(f"Loaded configuration from {config_path}")
        return config
    except Exception as e:
        logger.error(f"Failed to load config from {config_path}: {e}")
        raise


def save_config(config: Dict[str, Any], config_path: str):
    """Save configuration to YAML file."""
    try:
        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, indent=2)
        logger.info(f"Saved configuration to {config_path}")
    except Exception as e:
        logger.error(f"Failed to save config to {config_path}: {e}")
        raise


def load_camera_calibration(calib_path: str) -> CameraParameters:
    """Load camera calibration parameters."""
    try:
        with open(calib_path, 'r') as f:
            calib_data = yaml.safe_load(f)

        cam_params = CameraParameters(
            cam_id=calib_data.get('camera_id', 'unknown'),
            intrinsic_matrix=np.array(calib_data['camera_matrix']),
            distortion_coeffs=np.array(calib_data['distortion_coefficients']),
            image_size=tuple(calib_data.get('image_size', [0, 0]))
        )

        if 'rotation_matrix' in calib_data:
            cam_params.rotation_matrix = np.array(calib_data['rotation_matrix'])
        if 'translation_vector' in calib_data:
            cam_params.translation_vector = np.array(calib_data['translation_vector'])

        return cam_params
    except Exception as e:
        logger.warning(f"Failed to load calibration from {calib_path}: {e}")
        return None


def export_tracks_csv(results: ProcessingResults, output_path: str):
    """Export tracking results to CSV format."""
    try:
        data_rows = []

        for marker_id, time_series in results.time_series.items():
            layer_idx = results.layer_assignment.get_layer(marker_id)

            for i, t in enumerate(time_series.t):
                row = {
                    'marker_id': marker_id,
                    'layer': layer_idx if layer_idx is not None else -1,
                    'time_s': t,
                    'frame': int(t * 30),  # Assuming 30 fps
                }

                # Displacement data
                if time_series.disp.ndim == 1:
                    row['displacement'] = time_series.disp[i]
                else:
                    row['displacement_x'] = time_series.disp[i, 0]
                    row['displacement_y'] = time_series.disp[i, 1]
                    if time_series.disp.shape[1] > 2:
                        row['displacement_z'] = time_series.disp[i, 2]

                # Velocity data
                if time_series.vel is not None:
                    if time_series.vel.ndim == 1:
                        row['velocity'] = time_series.vel[i]
                    else:
                        row['velocity_x'] = time_series.vel[i, 0]
                        row['velocity_y'] = time_series.vel[i, 1]
                        if time_series.vel.shape[1] > 2:
                            row['velocity_z'] = time_series.vel[i, 2]

                # Acceleration data
                if time_series.acc is not None:
                    if time_series.acc.ndim == 1:
                        row['acceleration'] = time_series.acc[i]
                    else:
                        row['acceleration_x'] = time_series.acc[i, 0]
                        row['acceleration_y'] = time_series.acc[i, 1]
                        if time_series.acc.shape[1] > 2:
                            row['acceleration_z'] = time_series.acc[i, 2]

                data_rows.append(row)

        df = pd.DataFrame(data_rows)
        df.to_csv(output_path, index=False)
        logger.info(f"Exported {len(data_rows)} data points to {output_path}")

    except Exception as e:
        logger.error(f"Failed to export CSV to {output_path}: {e}")
        raise


def create_output_directory(base_path: str, session_name: str = None) -> str:
    """Create timestamped output directory."""
    from datetime import datetime

    if session_name is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_name = f"tracking_session_{timestamp}"

    output_dir = Path(base_path) / session_name
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Created output directory: {output_dir}")
    return str(output_dir)


def save_processing_results(results: ProcessingResults, output_dir: str):
    """Save complete processing results."""
    output_path = Path(output_dir)

    # Save configuration
    config_path = output_path / "processing_config.yaml"
    save_config(results.config, str(config_path))

    # Save tracking data
    csv_path = output_path / "tracking_data.csv"
    export_tracks_csv(results, str(csv_path))

    # Save processing summary
    summary = {
        'total_markers': len(results.get_marker_ids()),
        'total_cameras': len(results.get_camera_ids()),
        'processing_time_s': results.processing_time,
        'frame_count': len(results.frame_results),
        'layers': results.layer_assignment.n_layers
    }

    summary_path = output_path / "processing_summary.json"
    with open(summary_path, 'w') as f:
        json.dump(summary, f, indent=2)

    logger.info(f"Saved processing results to {output_dir}")


def check_video_files(video_paths: Dict[str, str]) -> Dict[str, bool]:
    """Check if video files exist and are accessible."""
    status = {}

    for cam_id, video_path in video_paths.items():
        path = Path(video_path)
        if path.exists() and path.is_file():
            status[cam_id] = True
            logger.info(f"Video file found: {cam_id} -> {video_path}")
        else:
            status[cam_id] = False
            logger.warning(f"Video file missing: {cam_id} -> {video_path}")

    return status


def check_calibration_files(calib_paths: Dict[str, str]) -> Dict[str, bool]:
    """Check if calibration files exist and are accessible."""
    status = {}

    for calib_type, calib_path in calib_paths.items():
        path = Path(calib_path)
        if path.exists() and path.is_file():
            status[calib_type] = True
            logger.info(f"Calibration file found: {calib_type} -> {calib_path}")
        else:
            status[calib_type] = False
            logger.warning(f"Calibration file missing: {calib_type} -> {calib_path}")

    return status