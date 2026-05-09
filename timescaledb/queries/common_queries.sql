-- Common TimescaleDB Queries for AURORA-NAV

-- 1. Get latest IMU readings for a mission
SELECT time, acceleration_x, acceleration_y, acceleration_z,
       angular_velocity_x, angular_velocity_y, angular_velocity_z
FROM imu_data
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
ORDER BY time DESC
LIMIT 100;

-- 2. Get DVL data with good bottom lock
SELECT time, velocity_x, velocity_y, velocity_z, altitude
FROM dvl_data
WHERE mission_id = 1
  AND bottom_lock = true
  AND time > NOW() - INTERVAL '1 hour'
ORDER BY time DESC;

-- 3. Navigation accuracy over time (using continuous aggregate)
SELECT bucket, avg_position_error, max_position_error, solution_count
FROM nav_hourly
WHERE mission_id = 1
  AND bucket > NOW() - INTERVAL '24 hours'
ORDER BY bucket DESC;

-- 4. Detect IMU anomalies (acceleration spikes)
SELECT time, acceleration_x, acceleration_y, acceleration_z
FROM imu_data
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
  AND (ABS(acceleration_x) > 10 OR ABS(acceleration_y) > 10 OR ABS(acceleration_z) > 10)
ORDER BY time DESC;

-- 5. Average sensor quality by hour
SELECT
    time_bucket('1 hour', time) AS hour,
    AVG(quality_factor) AS avg_quality,
    MIN(quality_factor) AS min_quality,
    COUNT(*) AS sample_count
FROM imu_data
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '24 hours'
GROUP BY hour
ORDER BY hour DESC;

-- 6. Interpolate missing DVL data (linear interpolation)
SELECT
    time_bucket_gapfill('10 seconds', time) AS bucket,
    mission_id,
    interpolate(AVG(velocity_x)) AS velocity_x,
    interpolate(AVG(velocity_y)) AS velocity_y,
    interpolate(AVG(velocity_z)) AS velocity_z
FROM dvl_data
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
GROUP BY bucket, mission_id
ORDER BY bucket DESC;

-- 7. Time-weighted average of navigation solutions
SELECT
    time_bucket('5 minutes', time) AS bucket,
    time_weight('Linear', time, latitude)::numeric(10,6) AS avg_latitude,
    time_weight('Linear', time, longitude)::numeric(10,6) AS avg_longitude,
    time_weight('Linear', time, depth)::numeric(10,2) AS avg_depth
FROM navigation_solutions
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
GROUP BY bucket
ORDER BY bucket DESC;

-- 8. Correlation between DVL and navigation accuracy
SELECT
    d.time,
    d.velocity_x,
    d.velocity_y,
    n.position_std
FROM dvl_data d
JOIN LATERAL (
    SELECT position_std
    FROM navigation_solutions
    WHERE mission_id = d.mission_id
      AND time BETWEEN d.time - INTERVAL '1 second' AND d.time + INTERVAL '1 second'
    ORDER BY time
    LIMIT 1
) n ON true
WHERE d.mission_id = 1
  AND d.time > NOW() - INTERVAL '1 hour'
ORDER BY d.time DESC;

-- 9. Acoustic beacon statistics
SELECT
    beacon_id,
    COUNT(*) AS range_measurements,
    AVG(range) AS avg_range,
    STDDEV(range) AS range_std,
    AVG(signal_strength) AS avg_signal_strength
FROM acoustic_data
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
GROUP BY beacon_id
ORDER BY beacon_id;

-- 10. Find periods of GPS/acoustic fix loss (navigation drift)
SELECT
    time_bucket('1 minute', time) AS bucket,
    AVG(position_std) AS avg_error,
    MAX(position_std) AS max_error
FROM navigation_solutions
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
GROUP BY bucket
HAVING AVG(position_std) > 5.0  -- More than 5m error
ORDER BY bucket DESC;

-- 11. Downsampled trajectory (every 10 seconds)
SELECT
    time_bucket('10 seconds', time) AS bucket,
    AVG(latitude) AS lat,
    AVG(longitude) AS lon,
    AVG(depth) AS depth
FROM navigation_solutions
WHERE mission_id = 1
  AND time > NOW() - INTERVAL '1 hour'
GROUP BY bucket
ORDER BY bucket ASC;

-- 12. Sensor data completeness check
SELECT
    'IMU' AS sensor,
    COUNT(*) AS readings,
    MIN(time) AS first_reading,
    MAX(time) AS last_reading,
    (EXTRACT(EPOCH FROM (MAX(time) - MIN(time))) / COUNT(*))::numeric(10,2) AS avg_interval_sec
FROM imu_data
WHERE mission_id = 1 AND time > NOW() - INTERVAL '1 hour'
UNION ALL
SELECT
    'DVL' AS sensor,
    COUNT(*) AS readings,
    MIN(time) AS first_reading,
    MAX(time) AS last_reading,
    (EXTRACT(EPOCH FROM (MAX(time) - MIN(time))) / COUNT(*))::numeric(10,2) AS avg_interval_sec
FROM dvl_data
WHERE mission_id = 1 AND time > NOW() - INTERVAL '1 hour';
