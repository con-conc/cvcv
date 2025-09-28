-- Database initialization for Vibration Tracking System

-- Create database if not exists
CREATE DATABASE IF NOT EXISTS vibration_tracking;

-- Connect to the database
\c vibration_tracking;

-- Create tracking sessions table
CREATE TABLE IF NOT EXISTS tracking_sessions (
    id SERIAL PRIMARY KEY,
    session_name VARCHAR(255) NOT NULL,
    config_file TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(50) DEFAULT 'created',
    processing_time_seconds FLOAT,
    total_frames INTEGER,
    total_markers INTEGER,
    notes TEXT
);

-- Create markers table
CREATE TABLE IF NOT EXISTS markers (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES tracking_sessions(id) ON DELETE CASCADE,
    marker_id INTEGER NOT NULL,
    layer_index INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create tracking data table
CREATE TABLE IF NOT EXISTS tracking_data (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES tracking_sessions(id) ON DELETE CASCADE,
    marker_id INTEGER NOT NULL,
    frame_index INTEGER NOT NULL,
    timestamp_seconds FLOAT NOT NULL,

    -- 2D positions
    x_2d FLOAT,
    y_2d FLOAT,
    camera_id VARCHAR(50),

    -- 3D positions
    x_3d FLOAT,
    y_3d FLOAT,
    z_3d FLOAT,

    -- Kinematic data
    displacement_x FLOAT,
    displacement_y FLOAT,
    displacement_z FLOAT,
    velocity_x FLOAT,
    velocity_y FLOAT,
    velocity_z FLOAT,
    acceleration_x FLOAT,
    acceleration_y FLOAT,
    acceleration_z FLOAT,

    -- Quality metrics
    detection_confidence FLOAT,
    tracking_quality FLOAT,
    reprojection_error FLOAT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create processing results table
CREATE TABLE IF NOT EXISTS processing_results (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES tracking_sessions(id) ON DELETE CASCADE,
    result_type VARCHAR(100) NOT NULL, -- 'displacement', 'velocity', 'acceleration'
    marker_id INTEGER NOT NULL,
    layer_index INTEGER,

    -- Statistical summaries
    mean_value FLOAT,
    std_value FLOAT,
    min_value FLOAT,
    max_value FLOAT,
    rms_value FLOAT,

    -- Frequency domain
    dominant_frequency FLOAT,
    peak_amplitude FLOAT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create file metadata table
CREATE TABLE IF NOT EXISTS file_metadata (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES tracking_sessions(id) ON DELETE CASCADE,
    file_type VARCHAR(50) NOT NULL, -- 'video', 'calibration', 'output'
    file_path TEXT NOT NULL,
    file_size_bytes BIGINT,
    checksum VARCHAR(255),
    camera_id VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for better performance
CREATE INDEX IF NOT EXISTS idx_tracking_data_session_marker ON tracking_data(session_id, marker_id);
CREATE INDEX IF NOT EXISTS idx_tracking_data_frame ON tracking_data(frame_index);
CREATE INDEX IF NOT EXISTS idx_tracking_data_timestamp ON tracking_data(timestamp_seconds);
CREATE INDEX IF NOT EXISTS idx_markers_session ON markers(session_id);
CREATE INDEX IF NOT EXISTS idx_processing_results_session ON processing_results(session_id);

-- Create a view for easy data retrieval
CREATE OR REPLACE VIEW tracking_summary AS
SELECT
    ts.id as session_id,
    ts.session_name,
    ts.status,
    ts.created_at,
    COUNT(DISTINCT td.marker_id) as unique_markers,
    COUNT(DISTINCT td.frame_index) as total_frames,
    MIN(td.timestamp_seconds) as start_time,
    MAX(td.timestamp_seconds) as end_time,
    ts.processing_time_seconds
FROM tracking_sessions ts
LEFT JOIN tracking_data td ON ts.id = td.session_id
GROUP BY ts.id, ts.session_name, ts.status, ts.created_at, ts.processing_time_seconds;

-- Insert a sample session for testing
INSERT INTO tracking_sessions (session_name, status, notes)
VALUES ('Sample Session', 'demo', 'Demonstration tracking session')
ON CONFLICT DO NOTHING;

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO tracker_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO tracker_user;