-- TimescaleDB Hypertables for Sensor Data
-- Optimized for time-series queries with automatic partitioning

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- IMU (Inertial Measurement Unit) data
CREATE TABLE imu_data (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    acceleration_x DOUBLE PRECISION,
    acceleration_y DOUBLE PRECISION,
    acceleration_z DOUBLE PRECISION,
    angular_velocity_x DOUBLE PRECISION,
    angular_velocity_y DOUBLE PRECISION,
    angular_velocity_z DOUBLE PRECISION,
    temperature DOUBLE PRECISION,
    quality_factor DOUBLE PRECISION DEFAULT 1.0
);

-- Convert to hypertable (auto-partition by time)
SELECT create_hypertable('imu_data', 'time', chunk_time_interval => INTERVAL '1 day');

-- Create indexes for common queries
CREATE INDEX idx_imu_mission_time ON imu_data (mission_id, time DESC);
CREATE INDEX idx_imu_quality ON imu_data (quality_factor) WHERE quality_factor < 0.9;

-- DVL (Doppler Velocity Log) data
CREATE TABLE dvl_data (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    velocity_x DOUBLE PRECISION,
    velocity_y DOUBLE PRECISION,
    velocity_z DOUBLE PRECISION,
    altitude DOUBLE PRECISION,
    beam1_velocity DOUBLE PRECISION,
    beam2_velocity DOUBLE PRECISION,
    beam3_velocity DOUBLE PRECISION,
    beam4_velocity DOUBLE PRECISION,
    bottom_lock BOOLEAN,
    quality_factor DOUBLE PRECISION DEFAULT 1.0
);

SELECT create_hypertable('dvl_data', 'time', chunk_time_interval => INTERVAL '1 day');
CREATE INDEX idx_dvl_mission_time ON dvl_data (mission_id, time DESC);
CREATE INDEX idx_dvl_bottom_lock ON dvl_data (bottom_lock);

-- Depth sensor data
CREATE TABLE depth_data (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    depth DOUBLE PRECISION,
    pressure DOUBLE PRECISION,
    temperature DOUBLE PRECISION,
    salinity DOUBLE PRECISION,
    quality_factor DOUBLE PRECISION DEFAULT 1.0
);

SELECT create_hypertable('depth_data', 'time', chunk_time_interval => INTERVAL '1 day');
CREATE INDEX idx_depth_mission_time ON depth_data (mission_id, time DESC);

-- Acoustic positioning data
CREATE TABLE acoustic_data (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    beacon_id INTEGER,
    range DOUBLE PRECISION,
    signal_strength DOUBLE PRECISION,
    time_of_flight DOUBLE PRECISION,
    quality_factor DOUBLE PRECISION DEFAULT 1.0
);

SELECT create_hypertable('acoustic_data', 'time', chunk_time_interval => INTERVAL '1 day');
CREATE INDEX idx_acoustic_mission_beacon ON acoustic_data (mission_id, beacon_id, time DESC);

-- Navigation solutions (computed from sensors)
CREATE TABLE navigation_solutions (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    depth DOUBLE PRECISION,
    velocity_north DOUBLE PRECISION,
    velocity_east DOUBLE PRECISION,
    velocity_down DOUBLE PRECISION,
    roll DOUBLE PRECISION,
    pitch DOUBLE PRECISION,
    yaw DOUBLE PRECISION,
    position_std DOUBLE PRECISION,
    velocity_std DOUBLE PRECISION,
    attitude_std DOUBLE PRECISION
);

SELECT create_hypertable('navigation_solutions', 'time', chunk_time_interval => INTERVAL '1 hour');
CREATE INDEX idx_nav_mission_time ON navigation_solutions (mission_id, time DESC);

-- Continuous aggregates for downsampling
-- 1-minute averages for IMU data
CREATE MATERIALIZED VIEW imu_1min
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 minute', time) AS bucket,
    mission_id,
    AVG(acceleration_x) AS avg_accel_x,
    AVG(acceleration_y) AS avg_accel_y,
    AVG(acceleration_z) AS avg_accel_z,
    AVG(angular_velocity_x) AS avg_gyro_x,
    AVG(angular_velocity_y) AS avg_gyro_y,
    AVG(angular_velocity_z) AS avg_gyro_z,
    MIN(quality_factor) AS min_quality,
    COUNT(*) AS sample_count
FROM imu_data
GROUP BY bucket, mission_id;

-- 5-minute averages for DVL data
CREATE MATERIALIZED VIEW dvl_5min
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('5 minutes', time) AS bucket,
    mission_id,
    AVG(velocity_x) AS avg_vel_x,
    AVG(velocity_y) AS avg_vel_y,
    AVG(velocity_z) AS avg_vel_z,
    AVG(altitude) AS avg_altitude,
    COUNT(*) FILTER (WHERE bottom_lock) AS bottom_lock_count,
    COUNT(*) AS sample_count
FROM dvl_data
GROUP BY bucket, mission_id;

-- Hourly statistics for navigation
CREATE MATERIALIZED VIEW nav_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS bucket,
    mission_id,
    AVG(position_std) AS avg_position_error,
    MAX(position_std) AS max_position_error,
    AVG(velocity_std) AS avg_velocity_error,
    COUNT(*) AS solution_count
FROM navigation_solutions
GROUP BY bucket, mission_id;

-- Refresh policies for continuous aggregates
SELECT add_continuous_aggregate_policy('imu_1min',
    start_offset => INTERVAL '1 day',
    end_offset => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute');

SELECT add_continuous_aggregate_policy('dvl_5min',
    start_offset => INTERVAL '1 day',
    end_offset => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes');

SELECT add_continuous_aggregate_policy('nav_hourly',
    start_offset => INTERVAL '7 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');

-- Retention policies (auto-delete old data)
-- Keep raw sensor data for 30 days
SELECT add_retention_policy('imu_data', INTERVAL '30 days');
SELECT add_retention_policy('dvl_data', INTERVAL '30 days');
SELECT add_retention_policy('depth_data', INTERVAL '30 days');
SELECT add_retention_policy('acoustic_data', INTERVAL '30 days');

-- Keep navigation solutions for 90 days
SELECT add_retention_policy('navigation_solutions', INTERVAL '90 days');

-- Keep aggregates for 1 year
SELECT add_retention_policy('imu_1min', INTERVAL '365 days');
SELECT add_retention_policy('dvl_5min', INTERVAL '365 days');
SELECT add_retention_policy('nav_hourly', INTERVAL '365 days');

-- Compression policies (reduce storage)
ALTER TABLE imu_data SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'mission_id',
    timescaledb.compress_orderby = 'time DESC'
);

ALTER TABLE dvl_data SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'mission_id',
    timescaledb.compress_orderby = 'time DESC'
);

SELECT add_compression_policy('imu_data', INTERVAL '7 days');
SELECT add_compression_policy('dvl_data', INTERVAL '7 days');

-- Grant permissions
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO aurora;
