"""
TimescaleDB Integration for Navigation Data
Streams sensor data from backend to TimescaleDB
"""
import asyncio
import asyncpg
from datetime import datetime
from typing import List, Dict

class TimescaleIntegration:
    """Writes sensor data to TimescaleDB"""

    def __init__(self, dsn='postgresql://aurora:aurora123@localhost:5438/sensor_data'):
        self.dsn = dsn
        self.pool = None
        self.batch = []
        self.batch_size = 100

    async def connect(self):
        self.pool = await asyncpg.create_pool(self.dsn, min_size=5, max_size=10)

    async def write_sensor_data(self, mission_id: int, sensor_type: str, data: Dict):
        """Write sensor reading to TimescaleDB"""
        self.batch.append((mission_id, sensor_type, data))

        if len(self.batch) >= self.batch_size:
            await self._flush()

    async def _flush(self):
        """Flush batch to database"""
        if not self.batch or not self.pool:
            return

        async with self.pool.acquire() as conn:
            if self.batch[0][1] == 'imu':
                await conn.executemany(
                    """
                    INSERT INTO imu_data (time, mission_id, acceleration_x, acceleration_y,
                                         acceleration_z, angular_velocity_x, angular_velocity_y,
                                         angular_velocity_z)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    """,
                    [(
                        datetime.utcnow(),
                        item[0],
                        item[2]['accel']['x'],
                        item[2]['accel']['y'],
                        item[2]['accel']['z'],
                        item[2]['gyro']['x'],
                        item[2]['gyro']['y'],
                        item[2]['gyro']['z']
                    ) for item in self.batch if item[1] == 'imu']
                )

        self.batch = []

timescale = TimescaleIntegration()

# Integration in backend/app/sim/simulation_engine.py:
"""
from integration.bridges.timescale_writer import timescale

async def run_simulation(...):
    await timescale.connect()

    for step in simulation_steps:
        sensor_data = generate_sensor_data(step)

        # Write to TimescaleDB
        await timescale.write_sensor_data(
            mission_id=mission.id,
            sensor_type='imu',
            data=sensor_data['imu']
        )
"""
