"""
Main execution script for the vibration table marker tracking system.

This script provides the entry point for the application, handles configuration
loading, and launches the appropriate UI windows based on the processing stage.
"""

import sys
import os
import logging
import argparse
from pathlib import Path

# Add src directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import Qt

from src.core.io_utils import load_config, check_video_files, check_calibration_files
from src.ui.marker_preview_window import MarkerPreviewWindow


def setup_logging(log_level: str = "INFO"):
    """Setup logging configuration."""
    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("tracking_system.log")
        ]
    )


def validate_configuration(config: dict) -> bool:
    """
    Validate configuration and check file availability.

    Args:
        config: Configuration dictionary

    Returns:
        True if configuration is valid, False otherwise
    """
    logger = logging.getLogger(__name__)

    # Check required sections
    required_sections = ['paths', 'marker', 'tracking', 'triangulation', 'sync']
    for section in required_sections:
        if section not in config:
            logger.error(f"Missing required configuration section: {section}")
            return False

    # Check video files
    video_paths = config['paths']['videos']
    video_status = check_video_files(video_paths)

    missing_videos = [cam_id for cam_id, exists in video_status.items() if not exists]
    if missing_videos:
        logger.warning(f"Missing video files for cameras: {missing_videos}")
        logger.warning("The system will show warnings but continue to run for demonstration purposes")

    # Check calibration files (optional)
    if 'calibration' in config['paths']:
        calib_paths = {}
        calib_config = config['paths']['calibration']

        for cam_id in video_paths.keys():
            intrinsic_key = f"{cam_id}_intrinsics"
            if intrinsic_key in calib_config:
                calib_paths[intrinsic_key] = calib_config[intrinsic_key]

        if calib_paths:
            calib_status = check_calibration_files(calib_paths)
            missing_calib = [key for key, exists in calib_status.items() if not exists]
            if missing_calib:
                logger.warning(f"Missing calibration files: {missing_calib}")
                logger.warning("3D reconstruction will be disabled")

    return True


def create_sample_calibration_files():
    """Create sample calibration files if they don't exist."""
    logger = logging.getLogger(__name__)

    calib_dir = Path("calib")
    calib_dir.mkdir(exist_ok=True)

    # Sample calibration data (these are placeholder values)
    sample_intrinsics = {
        'camera_id': 'cam1',
        'image_size': [1920, 1080],
        'camera_matrix': [
            [1000.0, 0.0, 960.0],
            [0.0, 1000.0, 540.0],
            [0.0, 0.0, 1.0]
        ],
        'distortion_coefficients': [0.1, -0.2, 0.0, 0.0, 0.0],
        'rotation_matrix': [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0]
        ],
        'translation_vector': [0.0, 0.0, 0.0]
    }

    for cam_id in ['cam1', 'cam2', 'cam3']:
        calib_file = calib_dir / f"{cam_id}_intrinsics.yaml"
        if not calib_file.exists():
            import yaml

            sample_data = sample_intrinsics.copy()
            sample_data['camera_id'] = cam_id

            # Add some variation for different cameras
            if cam_id == 'cam2':
                sample_data['translation_vector'] = [10.0, 0.0, 0.0]
            elif cam_id == 'cam3':
                sample_data['translation_vector'] = [5.0, 5.0, 0.0]

            with open(calib_file, 'w') as f:
                yaml.dump(sample_data, f, default_flow_style=False, indent=2)

            logger.info(f"Created sample calibration file: {calib_file}")


def show_file_warnings(parent=None):
    """Show warnings about missing files."""
    msg = QMessageBox(parent)
    msg.setWindowTitle("File Availability Warning")
    msg.setIcon(QMessageBox.Icon.Warning)
    msg.setText("Some video or calibration files are missing.")
    msg.setInformativeText(
        "The application will run in demonstration mode.\n\n"
        "To use with real data:\n"
        "1. Place your video files in the 'data/' directory\n"
        "2. Update the paths in config.yaml\n"
        "3. Ensure calibration files are in 'calib/' directory\n\n"
        "Sample calibration files have been created for reference."
    )
    msg.setStandardButtons(QMessageBox.StandardButton.Ok)
    msg.exec()


def main():
    """Main application entry point."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description="Vibration Table Marker Tracking System")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Configuration file path (default: config.yaml)"
    )
    parser.add_argument(
        "--log-level",
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help="Logging level (default: INFO)"
    )
    parser.add_argument(
        "--window",
        choices=['preview', 'tracking', 'results'],
        default='preview',
        help="Window to open (default: preview)"
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging(args.log_level)
    logger = logging.getLogger(__name__)

    logger.info("Starting Vibration Table Marker Tracking System")
    logger.info(f"Configuration file: {args.config}")

    # Load configuration
    try:
        config = load_config(args.config)
    except Exception as e:
        logger.error(f"Failed to load configuration: {e}")
        sys.exit(1)

    # Validate configuration
    config_valid = validate_configuration(config)
    if not config_valid:
        logger.error("Configuration validation failed")
        sys.exit(1)

    # Create sample calibration files if needed
    create_sample_calibration_files()

    # Initialize Qt application
    app = QApplication(sys.argv)
    app.setApplicationName("Vibration Table Marker Tracking")
    app.setApplicationVersion("1.0.0")

    # Set application style
    app.setStyle('Fusion')  # Modern look

    # Show file warnings if necessary
    video_status = check_video_files(config['paths']['videos'])
    if not all(video_status.values()):
        show_file_warnings()

    # Launch appropriate window
    try:
        if args.window == 'preview':
            window = MarkerPreviewWindow(args.config)
            window.show()
            logger.info("Launched marker preview window")

        elif args.window == 'tracking':
            # Import and create tracking monitor window
            # from src.ui.tracking_monitor_window import TrackingMonitorWindow
            # window = TrackingMonitorWindow(args.config)
            # window.show()
            logger.warning("Tracking monitor window not yet fully implemented")
            logger.info("Falling back to preview window")
            window = MarkerPreviewWindow(args.config)
            window.show()

        elif args.window == 'results':
            # Import and create results viewer window
            # from src.ui.results_viewer_window import ResultsViewerWindow
            # window = ResultsViewerWindow(args.config)
            # window.show()
            logger.warning("Results viewer window not yet fully implemented")
            logger.info("Falling back to preview window")
            window = MarkerPreviewWindow(args.config)
            window.show()

    except Exception as e:
        logger.error(f"Failed to launch window: {e}")

        # Show error dialog
        error_msg = QMessageBox()
        error_msg.setWindowTitle("Application Error")
        error_msg.setIcon(QMessageBox.Icon.Critical)
        error_msg.setText("Failed to launch the application window.")
        error_msg.setInformativeText(str(e))
        error_msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        error_msg.exec()

        sys.exit(1)

    # Run application event loop
    try:
        exit_code = app.exec()
        logger.info(f"Application exited with code: {exit_code}")
        sys.exit(exit_code)

    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
        sys.exit(0)

    except Exception as e:
        logger.error(f"Application error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()