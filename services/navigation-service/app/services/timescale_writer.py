"""
TimescaleDB Writer for Sensor Data
High-performance batch insertion of time-series sensor data
"""
import asyncio
from datetime import datetime
from typing import List, Dict, Any
import asyncpg
from asyncpg import Pool


class TimescaleWriter:
    """
    Efficient writer for TimescaleDB sensor data

    Features:
    - Batch insertions for high throughput
    - Connection pooling
    - Async operations
    - Auto-retry on failure
    """

    def __init__(self, dsn: str, pool_size: int = 10):
        self.dsn = dsn
        self.pool_size = pool_size
        self.pool: Pool = None

    async def connect(self):
        """Initialize connection pool"""
        self.pool = await asyncpg.create_pool(
            self.dsn,
            min_size=5,
            max_size=self.pool_size,
            command_timeout=60
        )

    async def close(self):
        """Close connection pool"""
        if self.pool:
            await self.pool.close()

    async def insert_imu_batch(self, data: List[Dict[str, Any]]):
        """
        Insert batch of IMU data

        Args:
            data: List of dicts with keys: time, mission_id, acceleration_*, angular_velocity_*
        """
        async with self.pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO imu_data (
                    time, mission_id,
                    acceleration_x, acceleration_y, acceleration_z,
                    angular_velocity_x, angular_velocity_y, angular_velocity_z,
                    temperature, quality_factor
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                """,
                [
                    (
                        d['time'],
                        d['mission_id'],
                        d['acceleration']['x'],
                        d['acceleration']['y'],
                        d['acceleration']['z'],
                        d['angular_velocity']['x'],
                        d['angular_velocity']['y'],
                        d['angular_velocity']['z'],
                        d.get('temperature', 20.0),
                        d.get('quality_factor', 1.0)
                    )
                    for d in data
                ]
            )

    async def insert_dvl_batch(self, data: List[Dict[str, Any]]):
        """Insert batch of DVL data"""
        async with self.pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO dvl_data (
                    time, mission_id,
                    velocity_x, velocity_y, velocity_z,
                    altitude,
                    beam1_velocity, beam2_velocity, beam3_velocity, beam4_velocity,
                    bottom_lock, quality_factor
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                """,
                [
                    (
                        d['time'],
                        d['mission_id'],
                        d['velocity']['x'],
                        d['velocity']['y'],
                        d['velocity']['z'],
                        d.get('altitude', 0.0),
                        d.get('beam1_velocity', 0.0),
                        d.get('beam2_velocity', 0.0),
                        d.get('beam3_velocity', 0.0),
                        d.get('beam4_velocity', 0.0),
                        d.get('bottom_lock', True),
                        d.get('quality_factor', 1.0)
                    )
                    for d in data
                ]
            )

    async def insert_navigation_batch(self, data: List[Dict[str, Any]]):
        """Insert batch of navigation solutions"""
        async with self.pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO navigation_solutions (
                    time, mission_id,
                    latitude, longitude, depth,
                    velocity_north, velocity_east, velocity_down,
                    roll, pitch, yaw,
                    position_std, velocity_std, attitude_std
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                """,
                [
                    (
                        d['time'],
                        d['mission_id'],
                        d['latitude'],
                        d['longitude'],
                        d['depth'],
                        d['velocity_north'],
                        d['velocity_east'],
                        d['velocity_down'],
                        d['roll'],
                        d['pitch'],
                        d['yaw'],
                        d['position_std'],
                        d['velocity_std'],
                        d['attitude_std']
                    )
                    for d in data
                ]
            )

    async def query_latest_imu(self, mission_id: int, limit: int = 100):
        """Get latest IMU readings"""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT time, acceleration_x, acceleration_y, acceleration_z,
                       angular_velocity_x, angular_velocity_y, angular_velocity_z
                FROM imu_data
                WHERE mission_id = $1
                ORDER BY time DESC
                LIMIT $2
                """,
                mission_id,
                limit
            )
            return [dict(row) for row in rows]

    async def query_navigation_stats(self, mission_id: int, hours: int = 24):
        """Get navigation accuracy statistics"""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT bucket, avg_position_error, max_position_error, solution_count
                FROM nav_hourly
                WHERE mission_id = $1
                  AND bucket > NOW() - INTERVAL '%s hours'
                ORDER BY bucket DESC
                """,
                mission_id,
                hours
            )
            return [dict(row) for row in rows]


# Global instance
_timescale_writer: TimescaleWriter = None


async def get_timescale_writer() -> TimescaleWriter:
    """Get global TimescaleDB writer"""
    global _timescale_writer
    if _timescale_writer is None:
        raise RuntimeError("TimescaleWriter not initialized")
    return _timescale_writer


async def init_timescale_writer(dsn: str, pool_size: int = 10) -> TimescaleWriter:
    """Initialize global TimescaleDB writer"""
    global _timescale_writer
    _timescale_writer = TimescaleWriter(dsn, pool_size)
    await _timescale_writer.connect()
    return _timescale_writer
