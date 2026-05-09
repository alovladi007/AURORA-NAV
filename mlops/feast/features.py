"""Feast Feature Definitions for AURORA-NAV"""
from feast import Entity, FeatureView, Field, FileSource
from feast.types import Float64, Int64
from datetime import timedelta

# Entities
mission = Entity(name="mission", join_keys=["mission_id"])

# Navigation features
navigation_source = FileSource(
    path="data/navigation_features.parquet",
    timestamp_field="event_timestamp"
)

navigation_features = FeatureView(
    name="navigation_features",
    entities=[mission],
    ttl=timedelta(days=7),
    schema=[
        Field(name="avg_position_error", dtype=Float64),
        Field(name="avg_velocity_error", dtype=Float64),
        Field(name="ins_drift_rate", dtype=Float64),
        Field(name="dvl_quality", dtype=Float64)
    ],
    source=navigation_source
)
