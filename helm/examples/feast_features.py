from datetime import timedelta

from feast import Entity, FeatureView, Field, FileSource
from feast.types import Float32

# Mission entity
mission = Entity(
    name="mission",
    join_keys=["mission_id"],
    description="AUV mission entity"
)

# Navigation features
navigation_source = FileSource(
    path="/feature-repo/data/navigation.parquet",
    timestamp_field="timestamp"
)

navigation_features = FeatureView(
    name="navigation_features",
    entities=[mission],
    schema=[
        Field(name="position_x", dtype=Float32),
        Field(name="position_y", dtype=Float32),
        Field(name="position_z", dtype=Float32),
        Field(name="velocity_x", dtype=Float32),
        Field(name="velocity_y", dtype=Float32),
        Field(name="velocity_z", dtype=Float32),
        Field(name="drift_estimate", dtype=Float32),
    ],
    online=True,
    source=navigation_source,
    ttl=timedelta(hours=24),
)

# Sensor features
sensor_source = FileSource(
    path="/feature-repo/data/sensors.parquet",
    timestamp_field="timestamp"
)

sensor_features = FeatureView(
    name="sensor_features",
    entities=[mission],
    schema=[
        Field(name="imu_accel_x", dtype=Float32),
        Field(name="imu_accel_y", dtype=Float32),
        Field(name="imu_accel_z", dtype=Float32),
        Field(name="dvl_velocity_x", dtype=Float32),
        Field(name="dvl_velocity_y", dtype=Float32),
        Field(name="dvl_altitude", dtype=Float32),
    ],
    online=True,
    source=sensor_source,
    ttl=timedelta(hours=1),
)
