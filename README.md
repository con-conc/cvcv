# Vibration Table Marker Tracking System

A comprehensive Python application for tracking black square markers inside white square markers on vibration table specimens using multi-camera stereo vision.

## Features

- **Marker Detection**: Detects structured markers (white 5cm outer square with black 2cm inner square)
- **Multi-Camera Tracking**: Supports 3-camera stereo vision setup
- **3D Reconstruction**: Triangulates 3D positions using stereo geometry
- **Layer Grouping**: Automatically clusters markers into structural layers/stories
- **Signal Processing**: Advanced filtering and anti-aliasing for displacement analysis
- **Kinematics**: Computes velocity and acceleration from displacement data
- **Real-time UI**: Multiple windows for detection preview, tracking monitoring, and results

## Project Structure

```
project_root/
├── main.py                     # Main execution script
├── config.yaml                 # Configuration file
├── requirements.txt            # Python dependencies
├── README.md                   # This file
├── src/                        # Source code
│   ├── ui/                     # User interface modules
│   │   ├── marker_preview_window.py      # Detection preview window
│   │   ├── tracking_monitor_window.py    # Tracking monitor (placeholder)
│   │   ├── results_viewer_window.py      # Results viewer (placeholder)
│   │   └── widgets/            # UI widgets
│   │       ├── video_seekbar.py          # Video navigation controls
│   │       └── layer_assignment_panel.py # Layer assignment interface
│   ├── core/                   # Core processing modules
│   │   ├── marker_detection.py           # Marker detection algorithm
│   │   ├── marker_tracking.py            # KLT/CSRT tracking
│   │   ├── stereo_triangulation.py       # 3D reconstruction
│   │   ├── sync.py                       # Camera synchronization
│   │   ├── filtering.py                  # Signal processing
│   │   ├── kinematics.py                 # Velocity/acceleration calculation
│   │   ├── layer_grouping.py             # Automatic layer assignment
│   │   └── io_utils.py                   # I/O utilities
│   └── models/
│       └── datatypes.py                  # Data structures
├── data/                       # Video files (placeholder)
├── calib/                      # Camera calibration files
└── outputs/                    # Results output directory
```

## Installation

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Set up video files** (optional for testing):
   - Place your 3-camera videos in the `data/` directory
   - Update paths in `config.yaml`
   - Videos should be named: `cam1.mp4`, `cam2.mp4`, `cam3.mp4`

3. **Camera calibration** (optional):
   - Place camera calibration files in `calib/` directory
   - Sample files will be auto-generated on first run

## Usage

### Docker Usage (Recommended)

The project includes comprehensive Docker support for easy deployment:

#### 1. Basic Docker Compose execution
```bash
docker-compose up -d
```

#### 2. Development environment
```bash
docker-compose -f docker-compose.dev.yml up -d
```

#### 3. Production environment
```bash
docker-compose -f docker-compose.prod.yml up -d
```

#### 4. Run specific services
```bash
# Main application only
docker-compose up vibration-tracker

# Jupyter Lab only
docker-compose up jupyter
```

#### Access Points
- **Jupyter Lab**: http://localhost:8888 (token: tracker123)
- **VNC Web Interface**: http://localhost:5800
- **Grafana Monitoring**: http://localhost:3000 (admin/admin123)
- **File Server**: http://localhost:8080

### Local Installation

#### Basic Usage

Run the marker detection preview window:
```bash
python main.py
```

### Command Line Options

```bash
python main.py --help
```

Options:
- `--config CONFIG`: Specify configuration file (default: config.yaml)
- `--log-level LEVEL`: Set logging level (DEBUG, INFO, WARNING, ERROR)
- `--window WINDOW`: Choose window type (preview, tracking, results)

### Example Commands

1. **Detection Preview** (default):
   ```bash
   python main.py --window preview
   ```

2. **Debug Mode**:
   ```bash
   python main.py --log-level DEBUG
   ```

3. **Custom Configuration**:
   ```bash
   python main.py --config my_config.yaml
   ```

## Configuration

The `config.yaml` file contains all system parameters:

### Key Sections:

- **paths**: Video files and calibration paths
- **marker**: Detection parameters (sizes, thresholds)
- **tracking**: KLT/CSRT tracking settings
- **sync**: Camera synchronization options
- **filtering**: Signal processing parameters
- **derivatives**: Kinematics calculation methods
- **aliasing_mitigation**: Anti-aliasing strategies

### Marker Configuration Example:

```yaml
marker:
  outer_size_cm: 5.0          # White outer square size
  inner_size_cm: 2.0          # Black inner square size
  binarization: "adaptive"    # Thresholding method
  adaptive_block_size: 35     # Adaptive threshold block size
  min_area_px: 80            # Minimum marker area
  aspect_tolerance: 0.15      # Square shape tolerance
```

## Detection Preview Window

The marker preview window allows real-time parameter tuning:

1. **Camera Selection**: Switch between camera feeds
2. **Frame Navigation**: Use seekbar to navigate through video
3. **Parameter Tuning**: Adjust detection parameters in real-time
4. **Visual Feedback**: See detection results overlaid on video
5. **Snapshot Export**: Save detection results for analysis

### Key Controls:

- **Binarization**: Choose adaptive or Otsu thresholding
- **Block Size**: Adaptive threshold window size
- **Adaptive C**: Threshold offset value
- **Min Area**: Minimum marker size filter
- **Aspect/Ratio Tolerance**: Shape validation parameters

## Processing Pipeline

1. **Load Videos**: Multi-camera video synchronization
2. **Detect Markers**: Find white/black square markers
3. **Track Markers**: Follow markers across frames using KLT/CSRT
4. **3D Reconstruction**: Triangulate 3D positions from stereo pairs
5. **Layer Assignment**: Group markers into structural layers
6. **Signal Processing**: Filter displacement data
7. **Kinematics**: Calculate velocity and acceleration
8. **Export Results**: Save to CSV, plots, and overlay videos

## Anti-Aliasing Features

The system includes comprehensive anti-aliasing measures:

- **Resampling**: Upsample to higher frequencies
- **Band-limited Differentiation**: FFT-based derivatives
- **Low-pass Filtering**: Remove high-frequency noise
- **Notch Filtering**: Remove specific alias frequencies
- **Zero-phase Filtering**: Avoid phase distortion

## Output Formats

- **CSV**: Time-series displacement, velocity, acceleration data
- **PNG**: Displacement plots and analysis graphs
- **MP4**: Video overlay with tracking visualization
- **YAML**: Processing configuration and parameters

## Troubleshooting

### Common Issues:

1. **Video Files Not Found**:
   - Check file paths in `config.yaml`
   - Ensure video files exist in `data/` directory
   - Use placeholder paths for testing

2. **Detection Not Working**:
   - Adjust binarization parameters
   - Check marker size settings
   - Verify lighting conditions

3. **Tracking Failures**:
   - Tune KLT parameters
   - Adjust tracking confidence thresholds
   - Check for marker occlusion

4. **Import Errors**:
   - Ensure all dependencies are installed
   - Check Python version (3.8+)
   - Verify PyQt6 installation

## Development Notes

- The system is designed for research applications
- Comprehensive logging for debugging
- Modular architecture for easy extension
- Configuration-driven parameter tuning
- Real-time visual feedback for parameter optimization

## Requirements

- Python 3.8+
- PyQt6 (GUI framework)
- OpenCV (computer vision)
- NumPy/SciPy (numerical computing)
- scikit-learn (clustering)
- matplotlib (plotting)
- PyYAML (configuration)
- pandas (data handling)

## License

This project is intended for educational and research purposes.