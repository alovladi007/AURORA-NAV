'use client';

import Plot from '@/components/PlotlyChart';
import { SIMULATION_API } from '@/lib/api-config';
import { Choice, Lab, Metrics, Panel, Range, plotLayout, plotStyle, useExperiment } from '../lab';

const domains = { acoustic: 'Underwater acoustic', optical: 'Underwater optical', rf: 'RF free space' };
type Domain = keyof typeof domains;
type Settings = { domain: Domain; range: number; carrier: number; power: number; bandwidth: number };
const defaults: Record<Domain, Settings> = {
  acoustic: { domain: 'acoustic', range: 1000, carrier: 25, power: 180, bandwidth: 5000 },
  optical: { domain: 'optical', range: 10, carrier: 1, power: 30, bandwidth: 100000000 },
  rf: { domain: 'rf', range: 500, carrier: 2.4, power: 30, bandwidth: 1000000 },
};
type Result = {
  domain: Domain; snr_db: number; fade_margin_db: number; required_snr_db: number;
  tx_power_db: number; tx_gain_db: number; rx_gain_db: number; path_loss_db: number;
  rx_signal_power_db: number; noise_power_db: number; notes: string;
  bandwidth_hz: number; conversion_loss_db: number;
};

function request(p: Settings) {
  if (p.domain === 'rf') return {
    range_km: p.range, frequency_ghz: p.carrier, tx_power_dbm: p.power, bandwidth_hz: p.bandwidth,
  };
  if (p.domain === 'optical') return {
    range_m: p.range, turbidity_ntu: p.carrier, tx_power_dbm: p.power,
  };
  return { range_m: p.range, frequency_khz: p.carrier, tx_power_db: p.power, bandwidth_hz: p.bandwidth };
}

export default function LinkBudgetPage() {
  const { params: p, update, result: r, error, pending, run } = useExperiment<Settings, Result>(defaults.acoustic);
  const rf = p.domain === 'rf';
  const acoustic = p.domain === 'acoustic';
  const optical = p.domain === 'optical';
  const levelUnit = acoustic ? 'dB re 1 µPa' : 'dBm';
  return (
    <Lab title="Link Budget Calculator" action="Compute Link Budget" pending={pending} error={error}
      description="Compare signal and noise levels for an illustrative acoustic, optical or radio link. Switching domains resets the inputs and units."
      onRun={() => run(SIMULATION_API.LINK_BUDGET(p.domain), request(p))}
      controls={<>
        <Choice label="Link type" options={domains} value={p.domain}
          onChange={(next) => update(defaults[next as Domain])} />
        <Range label="Range" min={acoustic ? 100 : 1} max={acoustic ? 10000 : rf ? 1000 : 100}
          step={acoustic ? 100 : 1} unit={rf ? 'km' : 'm'} value={p.range} onChange={(range) => update({ range })} />
        <Range label={optical ? 'Turbidity' : 'Frequency'} min={acoustic ? 1 : rf ? 0.1 : 0}
          max={acoustic ? 100 : rf ? 30 : 10} step={acoustic ? 1 : 0.1}
          unit={acoustic ? 'kHz' : rf ? 'GHz' : 'NTU'} value={p.carrier} onChange={(carrier) => update({ carrier })} />
        <Range label={acoustic ? 'Source level' : 'Transmit power'} min={acoustic ? 120 : -10}
          max={acoustic ? 220 : 60} unit={acoustic ? 'dB re 1 µPa at 1 m' : 'dBm'}
          value={p.power} onChange={(power) => update({ power })} />
        {!optical && <Range label="Bandwidth" min={acoustic ? 1000 : 100000} max={acoustic ? 20000 : 10000000}
          step={acoustic ? 1000 : 100000} unit="Hz" value={p.bandwidth} onChange={(bandwidth) => update({ bandwidth })} />}
        <p className="text-sm text-muted-foreground">
          {acoustic && 'Practical spreading, frequency-dependent absorption and modeled ambient noise.'}
          {rf && 'Free-space spreading with antenna gains, atmospheric loss and thermal noise.'}
          {optical && 'Turbidity controls attenuation. The receiver model uses fixed 3 dB conversion loss and 100 MHz bandwidth.'}
        </p>
      </>}>
      {r && <>
        <Panel title="Modeled signal margin" description="Margin is signal-to-noise ratio minus an assumed threshold. It does not establish real-world connectivity.">
          <Metrics rows={[
            ['SNR', r.snr_db.toFixed(2) + ' dB'],
            ['Assumed threshold', r.required_snr_db.toFixed(2) + ' dB'],
            ['Margin', r.fade_margin_db.toFixed(2) + ' dB'],
          ]} />
          <Plot data={[{ x: ['Received signal', 'Noise', 'Threshold level'],
            y: [r.rx_signal_power_db, r.noise_power_db, r.noise_power_db + r.required_snr_db],
            type: 'bar', marker: { color: ['#0d9488', '#64748b', '#d97706'] } }]}
            layout={{ ...plotLayout, yaxis: { title: levelUnit } }} useResizeHandler style={plotStyle} />
        </Panel>
        <Panel title="Link budget" description={r.notes}>
          <Metrics rows={[
            [acoustic ? 'Source level at 1 m' : 'Transmit power', r.tx_power_db.toFixed(1) + ' ' + levelUnit],
            ['Path loss', r.path_loss_db.toFixed(2) + ' dB'],
            [optical ? 'Receiver conversion loss' : 'Combined gain', (optical ? r.conversion_loss_db : r.tx_gain_db + r.rx_gain_db).toFixed(2) + ' dB'],
            ['Received level', r.rx_signal_power_db.toFixed(2) + ' ' + levelUnit],
            ['Noise level', r.noise_power_db.toFixed(2) + ' ' + levelUnit],
            ['Bandwidth', r.bandwidth_hz >= 1e6 ? r.bandwidth_hz / 1e6 + ' MHz' : r.bandwidth_hz + ' Hz'],
          ]} />
        </Panel>
      </>}
    </Lab>
  );
}
