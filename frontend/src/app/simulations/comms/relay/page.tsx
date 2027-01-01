'use client';

import Plot from '@/components/PlotlyChart';
import { Lab, Metrics, Panel, Range, plotLayout, plotStyle, useExperiment } from '../lab';

const defaults = { acoustic_range_m: 1000, rf_range_km: 500, acoustic_data_rate_bps: 1000, rf_data_rate_bps: 1000000, processing_delay_ms: 10 };
const components = {
  acoustic_propagation: 'Acoustic propagation',
  acoustic_transmission: 'Acoustic serialization',
  buoy_processing: 'Relay processing',
  rf_propagation: 'RF propagation',
  rf_transmission: 'RF serialization',
};
type Component = keyof typeof components;
type Result = {
  packet_size_bytes: number; total_latency_ms: number; components_ms: Record<Component, number>;
  dominant_component: Component;
};

export default function RelayPage() {
  const { params: p, update, result: r, error, pending, run } = useExperiment<typeof defaults, Result>(defaults);
  const keys = Object.keys(components) as Component[];
  return (
    <Lab title="RF Relay Buoy Gateway" action="Calculate Path Delay" pending={pending} error={error}
      description="Estimate the one-way delay of a single packet traveling over one acoustic link, through a relay and over one RF link."
      onRun={() => run('/api/v1/communications/relay-buoy/latency-breakdown')}
      controls={<>
        <Range label="Acoustic distance" min={100} max={10000} step={100} unit="m" value={p.acoustic_range_m}
          onChange={(acoustic_range_m) => update({ acoustic_range_m })} />
        <Range label="Acoustic data rate" min={500} max={20000} step={500} unit="bit/s" value={p.acoustic_data_rate_bps}
          onChange={(acoustic_data_rate_bps) => update({ acoustic_data_rate_bps })} />
        <Range label="RF distance" min={1} max={1000} unit="km" value={p.rf_range_km}
          onChange={(rf_range_km) => update({ rf_range_km })} />
        <Range label="RF data rate" min={0.1} max={10} step={0.1} unit="Mbit/s" value={p.rf_data_rate_bps / 1e6}
          onChange={(next) => update({ rf_data_rate_bps: next * 1e6 })} />
        <Range label="Relay processing" min={0} max={100} unit="ms" value={p.processing_delay_ms}
          onChange={(processing_delay_ms) => update({ processing_delay_ms })} />
        <p className="text-sm text-muted-foreground">The model assumes both links can transmit a 1,000-byte packet at the selected rates. It excludes queueing, retries and protocol overhead.</p>
      </>}>
      {r && <>
        <Panel title="One-way timing" description="The relay receives the entire packet before transmitting it.">
          <Metrics rows={[
            ['Total delay', r.total_latency_ms.toFixed(2) + ' ms'],
            ['Packet size', r.packet_size_bytes + ' bytes'],
            ['Largest delay', components[r.dominant_component]],
          ]} />
          <Plot data={[{ y: keys.map((name) => components[name]), x: keys.map((name) => r.components_ms[name]),
            type: 'bar', orientation: 'h' }]}
            layout={{ ...plotLayout, margin: { ...plotLayout.margin, l: 162 },
              xaxis: { title: 'Delay (ms)', rangemode: 'tozero' }, yaxis: { autorange: 'reversed' } }}
            useResizeHandler style={plotStyle} />
        </Panel>
        <Panel title="Delay components" description="Serialization takes packet bits divided by link rate. Propagation assumes 1,500 m/s in water and 300,000 km/s for RF.">
          <dl className="space-y-2">
            {keys.map((name) => (
              <div key={name} className="flex justify-between border-b py-2 text-sm">
                <dt>{components[name]}</dt>
                <dd className="font-mono">{r.components_ms[name].toFixed(4)} ms</dd>
              </div>
            ))}
          </dl>
        </Panel>
      </>}
    </Lab>
  );
}
