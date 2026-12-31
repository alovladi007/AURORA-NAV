-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- IMU data hypertable
CREATE TABLE IF NOT EXISTS imu_data (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    acceleration_x DOUBLE PRECISION,
    acceleration_y DOUBLE PRECISION,
    acceleration_z DOUBLE PRECISION,
    angular_velocity_x DOUBLE PRECISION,
    angular_velocity_y DOUBLE PRECISION,
    angular_velocity_z DOUBLE PRECISION
);

SELECT create_hypertable('imu_data', 'time', if_not_exists => TRUE);
ALTER TABLE imu_data SET (
    timescaledb.compress, timescaledb.compress_segmentby = 'mission_id'
);
SELECT add_compression_policy('imu_data', INTERVAL '7 days', if_not_exists => TRUE);

-- DVL data hypertable
CREATE TABLE IF NOT EXISTS dvl_data (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    velocity_x DOUBLE PRECISION,
    velocity_y DOUBLE PRECISION,
    velocity_z DOUBLE PRECISION,
    altitude DOUBLE PRECISION,
    valid BOOLEAN
);

SELECT create_hypertable('dvl_data', 'time', if_not_exists => TRUE);
ALTER TABLE dvl_data SET (
    timescaledb.compress, timescaledb.compress_segmentby = 'mission_id'
);
SELECT add_compression_policy('dvl_data', INTERVAL '7 days', if_not_exists => TRUE);

-- Navigation solutions hypertable
CREATE TABLE IF NOT EXISTS navigation_solutions (
    time TIMESTAMPTZ NOT NULL,
    mission_id INTEGER NOT NULL,
    position_x DOUBLE PRECISION,
    position_y DOUBLE PRECISION,
    position_z DOUBLE PRECISION,
    velocity_x DOUBLE PRECISION,
    velocity_y DOUBLE PRECISION,
    velocity_z DOUBLE PRECISION,
    orientation_roll DOUBLE PRECISION,
    orientation_pitch DOUBLE PRECISION,
    orientation_yaw DOUBLE PRECISION,
    algorithm VARCHAR(50)
);

SELECT create_hypertable('navigation_solutions', 'time', if_not_exists => TRUE);
ALTER TABLE navigation_solutions SET (
    timescaledb.compress, timescaledb.compress_segmentby = 'mission_id'
);
SELECT add_compression_policy('navigation_solutions', INTERVAL '30 days', if_not_exists => TRUE);

-- Create continuous aggregates for analytics
CREATE MATERIALIZED VIEW IF NOT EXISTS navigation_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS bucket,
    mission_id,
    algorithm,
    COUNT(*) as num_solutions,
    AVG(position_x) as avg_position_x,
    AVG(position_y) as avg_position_y,
    AVG(position_z) as avg_position_z
FROM navigation_solutions
GROUP BY bucket, mission_id, algorithm;

SELECT add_continuous_aggregate_policy('navigation_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_imu_mission_time ON imu_data (mission_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_dvl_mission_time ON dvl_data (mission_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_nav_mission_time ON navigation_solutions (mission_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_nav_algorithm ON navigation_solutions (algorithm, time DESC);
