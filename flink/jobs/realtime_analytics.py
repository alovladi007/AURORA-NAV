"""
Flink Streaming Job: Real-time Navigation Analytics
Processes Kafka events for live metrics
"""
from pyflink.datastream import StreamExecutionEnvironment
from pyflink.datastream.connectors.kafka import KafkaSource, KafkaOffsetsInitializer
from pyflink.common.serialization import SimpleStringSchema
from pyflink.common.typeinfo import Types
from pyflink.datastream.functions import MapFunction, KeyedProcessFunction
from pyflink.datastream.state import ValueStateDescriptor
import json

class NavigationEventParser(MapFunction):
    def map(self, value):
        event = json.loads(value)
        return (
            event.get('mission_id'),
            event.get('timestamp'),
            event.get('position_std', 0.0)
        )

class AnomalyDetector(KeyedProcessFunction):
    def __init__(self):
        self.state_desc = ValueStateDescriptor("avg_error", Types.DOUBLE())

    def process_element(self, value, ctx):
        mission_id, timestamp, error = value
        state = self.get_runtime_context().get_state(self.state_desc)

        avg_error = state.value() or 0.0
        new_avg = (avg_error * 0.9) + (error * 0.1)
        state.update(new_avg)

        if error > new_avg * 2:
            yield f"ANOMALY: Mission {mission_id} error {error:.2f}m > avg {new_avg:.2f}m"

def main():
    env = StreamExecutionEnvironment.get_execution_environment()
    env.set_parallelism(4)

    # Kafka source
    kafka_source = KafkaSource.builder() \
        .set_bootstrap_servers("kafka:29092") \
        .set_topics("aurora.navigation.events") \
        .set_group_id("flink-analytics") \
        .set_starting_offsets(KafkaOffsetsInitializer.latest()) \
        .set_value_only_deserializer(SimpleStringSchema()) \
        .build()

    # Stream processing pipeline
    stream = env.from_source(kafka_source, watermark_strategy, "Kafka Source") \
        .map(NavigationEventParser()) \
        .key_by(lambda x: x[0]) \
        .process(AnomalyDetector())

    stream.print()
    env.execute("Real-time Navigation Analytics")

if __name__ == '__main__':
    main()
