import React from 'react';
import { useNavigate } from 'react-router-dom';
import Header from '../components/Header';
import Footer from '../components/Footer';
import GhostFibers from '../components/GhostFibers';
import ModeSwitcher from '../components/ModeSwitcher';

const BUILDER_PATHS = {
  standard: '/builder/strict',
  flexible: '/builder/technical',
  non_technical: '/builder/non-technical',
};

export default function ResumeHome() {
  const navigate = useNavigate();

  return (
    <div className="app-container resume-home">
      <GhostFibers
        className="resume-home-background"
        glowColor="#7D1128"
        lineColor="#F7F3EF"
        secondaryColor="#7D1128"
        speed={0.24}
        layers={2}
        threads={48}
        density={0.55}
        particles={0}
        sparkle={0.2}
        glow={0}
        brightness={0.72}
        vignette={0}
        grain={0}
        mouseInteraction={false}
        pulseOnClick={false}
        lightMode
        aria-hidden="true"
      />
      <Header subtitle="Make your last resume" />
      <main className="resume-home-main">
        <section className="resume-home-intro" aria-labelledby="resume-home-title">
          <span className="resume-home-eyebrow">The Voltare standard</span>
          <h1 id="resume-home-title">Make A strong first impression.</h1>
          <p>
            Create A polished resume with A clear structure, refined spacing, and an A4-ready layout.
          </p>
        </section>
        <ModeSwitcher onSelectMode={(mode) => navigate(BUILDER_PATHS[mode])} />
      </main>
      <section className="resume-home-benefits" aria-labelledby="resume-home-benefits-title">
        <div className="resume-home-benefits-heading">
          <span className="resume-home-eyebrow">Built With Purpose</span>
          <h2 id="resume-home-benefits-title">Why You Need This Format</h2>
          <p>
            A Thoughtful Structure Keeps Your Experience Clear, Concise, And Easy to Review.
          </p>
        </div>
        <div className="resume-home-benefits-grid">
          <article className="resume-home-benefit">
            <span className="resume-home-benefit-number" aria-hidden="true">01</span>
            <h3>A Clear, Single-Page Layout</h3>
            <p>
              Consistent Headings, Spacing, And An A4-Ready Layout Make Your Resume Easy To Scan.
              Character Limits Encourage Concise Writing, And Your Finished Resume Downloads As A
              Single-Page PDF.
            </p>
          </article>
          <article className="resume-home-benefit">
            <span className="resume-home-benefit-number" aria-hidden="true">02</span>
            <h3>Industry Approved Format</h3>
            <p>
              Present your contact details, professional summary, skills, and education in the
              official Voltare order for A polished, consistent profile.
            </p>
          </article>
          <article className="resume-home-benefit">
            <span className="resume-home-benefit-number" aria-hidden="true">03</span>
            <h3>ATS-Optimized Resume</h3>
            <p>
              Showcase research, projects, and professional experience with space for roles, dates,
              and descriptions. Include at least one project and one experience entry; additional
              entries are optional.
            </p>
          </article>
        </div>
      </section>
      <Footer />
    </div>
  );
}
