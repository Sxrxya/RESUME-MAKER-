import React from 'react';

export default function PreviewToolbar({
  title,
  isOverflowing = false,
  displayZoom = 1,
  onZoomIn,
  onZoomOut,
  onZoomReset,
}) {
  const zoomPercent = Math.round(displayZoom * 100);

  return (
    <div className="vb-preview-toolbar vb-glass-card">
      <div className="vb-preview-meta">
        <span className="vb-preview-title">{title}</span>
        <span className={`vb-page-chip${isOverflowing ? ' is-overflow' : ''}`}>
          {isOverflowing ? 'Overflow (> 1 Page)' : '1-Page A4 Fit'}
        </span>
      </div>

      <div className="vb-zoom-controls" role="group" aria-label="Preview display zoom">
        <button
          type="button"
          className="vb-zoom-btn"
          onClick={onZoomOut}
          disabled={displayZoom <= 0.75}
          aria-label="Zoom out preview"
          title="Zoom out preview"
        >
          −
        </button>
        <button
          type="button"
          className="vb-zoom-btn"
          onClick={onZoomReset}
          aria-label="Reset preview zoom to fit"
          title="Reset to fit width"
        >
          <span className="vb-zoom-readout">{displayZoom === 1 ? 'Fit' : `${zoomPercent}%`}</span>
        </button>
        <button
          type="button"
          className="vb-zoom-btn"
          onClick={onZoomIn}
          disabled={displayZoom >= 1.25}
          aria-label="Zoom in preview"
          title="Zoom in preview"
        >
          +
        </button>
      </div>
    </div>
  );
}
