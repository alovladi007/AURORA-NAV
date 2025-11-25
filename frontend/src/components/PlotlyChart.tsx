'use client';

import dynamic from 'next/dynamic';
import { ComponentProps } from 'react';

// Loading component for Plotly charts
const PlotlyLoading = () => (
  <div className="flex items-center justify-center h-[300px] bg-slate-100 dark:bg-slate-800 rounded-lg">
    <div className="text-center">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600 mx-auto"></div>
      <p className="mt-2 text-sm text-slate-500">Loading chart...</p>
    </div>
  </div>
);

// Dynamic import of Plotly with loading state
const Plot = dynamic(() => import('react-plotly.js'), {
  ssr: false,
  loading: PlotlyLoading,
});

export default Plot;
export { PlotlyLoading };
