import React from 'react';

export default function ModeSwitcher({ onSelectMode }) {
  return (
    <div className="mode-switcher-container" role="region" aria-label="Resume Mode Selection">
      <div className="mode-switcher-label">
        <span className="mode-icon" aria-hidden="true">01</span>
        <span>Select your resume format</span>
      </div>

      <div className="mode-cards-grid">
        <button
          type="button"
          className="mode-card mode-card-strict"
          onClick={() => onSelectMode('standard')}
          aria-label="Select the Voltare Resume Format and start building your resume"
        >
          <div className="mode-card-header">
            <div className="mode-card-identity">
              <span className="mode-card-mark" aria-hidden="true">V</span>
              <div className="mode-card-heading">
                <span className="mode-card-eyebrow">Official format</span>
                <span className="mode-title">Voltare Resume Format</span>
              </div>
            </div>
            <span className="mode-badge badge-standard">Strict reference</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Present your experience with clarity using Voltare's official resume structure, thoughtful spacing, and a carefully calibrated A4 layout.
              </p>
              <p className="mode-card-audience">
                <strong>Designed for</strong> applicants who want a polished resume that follows the official Voltare reference.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Format highlights</span>
              <div className="mode-features-row">
                <span className="mode-pill">Official structure</span>
                <span className="mode-pill">Fixed template</span>
                <span className="mode-pill">Calibrated A4 layout</span>
              </div>
            </div>
          </div>
          <div className="mode-card-footer">
            <span className="mode-card-footer-note">Consistent structure. Carefully considered presentation.</span>
            <span className="mode-card-cta">
              Start with this format
              <span className="mode-card-cta-arrow" aria-hidden="true">→</span>
            </span>
          </div>
        </button>

        <button
          type="button"
          className="mode-card mode-card-hidden"
          onClick={() => onSelectMode('flexible')}
        >
          <div className="mode-card-header">
            <span className="mode-title">Technical Format</span>
            <span className="mode-badge badge-flexible">Tech & Software</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Put your technical strengths up front with space for technology stacks, practical projects, GitHub links, and hands-on experience.
              </p>
              <p className="mode-card-audience">
                <strong>Ideal for:</strong> software developers, engineers, DevOps, data professionals, and technical graduates.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Format highlights</span>
              <div className="mode-features-row">
                <span className="mode-pill">Software & data</span>
                <span className="mode-pill">Projects & GitHub</span>
                <span className="mode-pill">A4 layout balancing</span>
              </div>
            </div>
          </div>
        </button>

        <button
          type="button"
          className="mode-card mode-card-hidden"
          onClick={() => onSelectMode('non_technical')}
        >
          <div className="mode-card-header">
            <span className="mode-title"> Non-Technical Format</span>
            <span className="mode-badge" style={{ background: '#e0f2fe', color: '#0369a1', borderColor: '#bae6fd' }}>Business & Ops</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Emphasize achievements, leadership, communication, and measurable outcomes in a polished, easy-to-scan resume.
              </p>
              <p className="mode-card-audience">
                <strong>Ideal for:</strong> business, finance, marketing, consulting, HR, operations, and recent graduates.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Format highlights</span>
              <div className="mode-features-row">
                <span className="mode-pill">Business & operations</span>
                <span className="mode-pill">Strategy & impact</span>
                <span className="mode-pill">Single-page A4</span>
              </div>
            </div>
          </div>
        </button>

        <button
          type="button"
          className="mode-card mode-card-upload mode-card-hidden"
          disabled
        >
          <div className="mode-card-header">
            <span className="mode-title">Upload the Resume</span>
            <span className="mode-badge badge-upload">Coming Soon</span>
          </div>
          <div className="mode-card-content">
            <div className="mode-card-copy">
              <p className="mode-desc">
                Resume upload is not available yet. This option is currently locked.
              </p>
            </div>
            <div className="mode-card-highlights">
              <span className="mode-highlights-label">Coming soon</span>
              <div className="mode-features-row">
                <span className="mode-pill">Not available yet</span>
              </div>
            </div>
          </div>
        </button>
      </div>
    </div>
  );
}
