/**
 * ATLAS chart theme — applied centrally by components/PlotlyChart so every
 * chart in the app shares the same paper, ink, and rule styling with the
 * single accent leading the trace palette.
 */

export const ATLAS_TRACE_COLORS = [
  '#c2410c', // accent — lead series
  '#3d4248', // ink-body
  '#6b6f76', // ink-muted
  '#4a6b8a', // muted blue
  '#93979d', // ink-faint
  '#7c93a6', // lighter muted blue
];

export const atlasLayout = {
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: '#ffffff',
  colorway: ATLAS_TRACE_COLORS,
  font: {
    color: '#3d4248',
    family:
      'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace',
    size: 12,
  },
  xaxis: { gridcolor: '#ddd9d3', zerolinecolor: '#c4bfb7', linecolor: '#ddd9d3' },
  yaxis: { gridcolor: '#ddd9d3', zerolinecolor: '#c4bfb7', linecolor: '#ddd9d3' },
  legend: { font: { color: '#3d4248' } },
} as const;

export const atlasConfig = {
  displaylogo: false,
} as const;

/** Deep-ish merge: user layout wins; axis grid styling is preserved unless overridden. */
export function mergeAtlasLayout(userLayout: any = {}) {
  return {
    ...atlasLayout,
    ...userLayout,
    font: { ...atlasLayout.font, ...(userLayout.font ?? {}) },
    xaxis: { ...atlasLayout.xaxis, ...(userLayout.xaxis ?? {}) },
    yaxis: { ...atlasLayout.yaxis, ...(userLayout.yaxis ?? {}) },
  };
}
