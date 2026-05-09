# Data Lake: MinIO + Apache Iceberg

Long-term storage for mission data, sensor archives, and ML datasets.

## Components
- **MinIO**: S3-compatible object storage
- **Apache Iceberg**: Table format with ACID transactions
- **Hive Metastore**: Metadata catalog
- **Spark**: Query & ETL engine

## Buckets
- `mission-data`: Mission metadata, results
- `sensor-data`: Raw sensor data archives
- `ml-models`: Trained ML models
- `iceberg-warehouse`: Iceberg table data

## Access
- MinIO Console: http://localhost:9001 (minioadmin/minioadmin123)
- Spark UI: http://localhost:8088

## Features
✅ ACID transactions
✅ Time travel queries
✅ Schema evolution
✅ Partitioning (year/month/day)
✅ Compression (Snappy, Zstd)
✅ Incremental updates

## Usage
```python
# Query historical missions
df = spark.table("iceberg.aurora_nav.missions")
df.filter("start_time > '2024-01-01'").show()

# Time travel
df = spark.read.option("as-of-timestamp", "2024-01-01").table("iceberg.aurora_nav.missions")
```
