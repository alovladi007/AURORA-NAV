'use client';

import dynamic from 'next/dynamic';
import { mergeAtlasLayout, atlasConfig } from '@/lib/plotly-theme';

// Loading component for Plotly charts
const PlotlyLoading = () => (
  <div className="flex items-center justify-center h-[300px] bg-paper-alt rounded-md">
    <div className="text-center">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-accent mx-auto"></div>
      <p className="mt-2 text-sm text-ink-muted">Loading chart...</p>
    </div>
  </div>
);

// Dynamic import of Plotly with loading state
const BasePlot = dynamic(() => import('react-plotly.js'), {
  ssr: false,
  loading: PlotlyLoading,
});

/**
 * Themed Plot: merges the shared ATLAS layout/config into every chart so
 * pages only specify chart-specific layout (titles, ranges, legends).
 */
const Plot = (props: any) => (
  <BasePlot
    {...props}
    layout={mergeAtlasLayout(props.layout)}
    config={{ ...atlasConfig, ...(props.config ?? {}) }}
  />
);

export default Plot;
export { PlotlyLoading };
