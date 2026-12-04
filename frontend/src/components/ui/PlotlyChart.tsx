import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';
import { useTheme } from '../../context/ThemeContext';

interface PlotlyChartProps {
  data: Plotly.Data[];
  layout?: Partial<Plotly.Layout>;
  height?: number;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({
  data,
  layout = {},
  height = 280,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const { theme } = useTheme();

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const isDark = theme === 'dark';

    const mergedLayout: Partial<Plotly.Layout> = {
      autosize: true,
      height,
      margin: { t: 24, r: 16, b: 42, l: 48 },
      paper_bgcolor: 'transparent',
      plot_bgcolor: 'transparent',
      font: {
        color: isDark ? '#cbd5e1' : '#334155',
        size: 11,
      },
      xaxis: {
        gridcolor: isDark ? 'rgba(148,163,184,0.14)' : 'rgba(148,163,184,0.25)',
        ...(layout.xaxis || {}),
      },
      yaxis: {
        gridcolor: isDark ? 'rgba(148,163,184,0.14)' : 'rgba(148,163,184,0.25)',
        ...(layout.yaxis || {}),
      },
      ...layout,
    };

    Plotly.newPlot(el, data, mergedLayout, {
      responsive: true,
      displayModeBar: false,
    });

    return () => {
      if (el) Plotly.purge(el);
    };
  }, [data, layout, height, theme]);

  return <div ref={containerRef} className="w-full" />;
};
