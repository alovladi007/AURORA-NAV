'use client';

import Plot from '@/components/PlotlyChart';
import { SIMULATION_API } from '@/lib/api-config';
import { Choice, Lab, Metrics, Panel, Range, plotLayout, plotStyle, useExperiment } from '../lab';

const schemes = { hamming: 'Hamming (7,4)', repetition: 'Repetition (3×)', conv: 'Convolutional (rate ½, K = 7)' };
const defaults = { scheme: 'hamming', bits: 100, flips: 10, seed: 42 };
type Trial = {
  code_rate: number; encoded_bits: number; channel_errors: number[];
  decoded_errors: number[]; coded_ber: number[];
};
type Result = { results: Record<string, Trial> };

export default function FECPage() {
  const { params: p, update, result, error, pending, run } = useExperiment<typeof defaults, Result>(defaults);
  const coded = result?.results[p.scheme];
  const baseline = result?.results.none;
  return (
    <Lab title="Forward Error Correction (FEC)" action="Run FEC Simulation" pending={pending} error={error}
      description="Compare uncoded and decoded payloads on a simulated binary symmetric channel. Each transmitted bit has the selected probability of flipping."
      onRun={() => run(SIMULATION_API.CODING_COMPARE, {
        fec_types: ['none', p.scheme], num_bits: p.bits, flip_probability: p.flips / 100, seed: p.seed,
      })}
      controls={<>
        <Choice label="Code type" options={schemes} value={p.scheme} onChange={(scheme) => update({ scheme })} />
        <Range label="Payload length" unit="bits" min={10} max={500} step={10} value={p.bits} onChange={(bits) => update({ bits })} />
        <Range label="Bit flip probability" unit="%" min={0} max={30} value={p.flips} onChange={(flips) => update({ flips })} />
        <Range label="Random seed" min={0} max={100} value={p.seed} onChange={(seed) => update({ seed })} />
        <p className="text-sm text-muted-foreground">
          The same payload and random stream drive both trials. Changing the seed generates another sample.
          Hamming pads the final four-bit group with zeros when needed.
        </p>
      </>}>
      {coded && baseline && <>
        <Panel title="Payload comparison" description="Both rates use the original payload length as the denominator. A finite trial can have zero errors.">
          <Metrics rows={[
            ['Uncoded errors', baseline.decoded_errors[0]],
            ['Decoded errors', coded.decoded_errors[0]],
            ['Decoded − uncoded', coded.decoded_errors[0] - baseline.decoded_errors[0]],
            ['Uncoded BER', (100 * baseline.coded_ber[0]).toFixed(2) + '%'],
            ['Decoded BER', (100 * coded.coded_ber[0]).toFixed(2) + '%'],
            ['Payload length', p.bits + ' bits'],
          ]} />
          <Plot data={[{ x: ['Uncoded', 'After decoding'], type: 'bar',
            y: [100 * baseline.coded_ber[0], 100 * coded.coded_ber[0]],
            marker: { color: ['#64748b', '#0d9488'] } }]}
            layout={{ ...plotLayout, yaxis: { title: 'Payload bit error rate (%)', rangemode: 'tozero' } }}
            useResizeHandler style={plotStyle} />
        </Panel>
        <Panel title="Transmission overhead" description="Channel flips count changes to encoded bits, including redundancy. They are distinct from payload errors after decoding.">
          <Metrics rows={[
            ['Transmitted bits', coded.encoded_bits],
            ['Encoded channel flips', coded.channel_errors[0]],
            ['Effective code rate', coded.code_rate.toFixed(3)],
          ]} />
          <p className="mt-4 text-sm text-muted-foreground">
            Extra bits cost transmission time. The decoder can introduce errors when several bits in a block flip.
            This experiment does not estimate a coding gain in decibels.
          </p>
        </Panel>
      </>}
    </Lab>
  );
}
