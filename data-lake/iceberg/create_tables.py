"""
Create Iceberg tables for AURORA-NAV data lake
"""
from pyspark.sql import SparkSession
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, TimestampType, IntegerType

# Initialize Spark with Iceberg
spark = SparkSession.builder \
    .appName("AURORA-NAV Iceberg Tables") \
    .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions") \
    .config("spark.sql.catalog.iceberg", "org.apache.iceberg.spark.SparkCatalog") \
    .config("spark.sql.catalog.iceberg.type", "hive") \
    .config("spark.sql.catalog.iceberg.uri", "thrift://hive-metastore:9083") \
    .config("spark.sql.catalog.iceberg.warehouse", "s3a://iceberg-warehouse/") \
    .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000") \
    .config("spark.hadoop.fs.s3a.access.key", "minioadmin") \
    .config("spark.hadoop.fs.s3a.secret.key", "minioadmin123") \
    .config("spark.hadoop.fs.s3a.path.style.access", "true") \
    .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem") \
    .getOrCreate()

# Create database
spark.sql("CREATE DATABASE IF NOT EXISTS iceberg.aurora_nav")

# Mission data table (partitioned by year and month)
spark.sql("""
CREATE TABLE IF NOT EXISTS iceberg.aurora_nav.missions (
    mission_id BIGINT,
    name STRING,
    mission_type STRING,
    project_id BIGINT,
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    status STRING,
    total_waypoints INT,
    distance_traveled_km DOUBLE,
    avg_depth_m DOUBLE,
    max_depth_m DOUBLE,
    created_at TIMESTAMP,
    metadata STRING
) USING iceberg
PARTITIONED BY (years(start_time), months(start_time))
TBLPROPERTIES (
    'write.format.default'='parquet',
    'write.parquet.compression-codec'='snappy',
    'write.metadata.delete-after-commit.enabled'='true',
    'write.metadata.previous-versions-max'='10'
)
""")

# Sensor data archive (partitioned by date and mission)
spark.sql("""
CREATE TABLE IF NOT EXISTS iceberg.aurora_nav.sensor_archive (
    time TIMESTAMP,
    mission_id BIGINT,
    sensor_type STRING,
    sensor_data STRING,
    quality_factor DOUBLE
) USING iceberg
PARTITIONED BY (days(time), mission_id)
TBLPROPERTIES (
    'write.format.default'='parquet',
    'write.parquet.compression-codec'='zstd',
    'write.distribution-mode'='hash'
)
""")

# Navigation solutions archive
spark.sql("""
CREATE TABLE IF NOT EXISTS iceberg.aurora_nav.navigation_archive (
    time TIMESTAMP,
    mission_id BIGINT,
    latitude DOUBLE,
    longitude DOUBLE,
    depth DOUBLE,
    velocity_north DOUBLE,
    velocity_east DOUBLE,
    velocity_down DOUBLE,
    position_std DOUBLE
) USING iceberg
PARTITIONED BY (days(time), mission_id)
TBLPROPERTIES (
    'write.format.default'='parquet',
    'write.parquet.compression-codec'='snappy'
)
""")

# ML training datasets
spark.sql("""
CREATE TABLE IF NOT EXISTS iceberg.aurora_nav.ml_datasets (
    dataset_id STRING,
    dataset_type STRING,
    created_at TIMESTAMP,
    mission_ids ARRAY<BIGINT>,
    feature_count INT,
    sample_count BIGINT,
    file_path STRING,
    metadata STRING
) USING iceberg
PARTITIONED BY (dataset_type, months(created_at))
""")

print("✓ All Iceberg tables created successfully!")
spark.stop()
