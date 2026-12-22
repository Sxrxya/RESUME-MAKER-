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
          <h1 id="resume-home-title">Make a Strong First Impression.</h1>
          <p>
            A free online resume builder for students and freshers—create an ATS-friendly, A4-ready resume without login and download it as a free single-page PDF.
          </p>
        </section>
        <ModeSwitcher onSelectMode={(mode) => navigate(BUILDER_PATHS[mode])} />
      </main>
      <section className="resume-home-benefits" aria-labelledby="resume-home-benefits-title">
        <div className="resume-home-benefits-heading">
          <span className="resume-home-eyebrow">Built With Purpose</span>
          <h2 id="resume-home-benefits-title">Why You Need This Format</h2>
          <p>
            A simple, ATS-friendly resume format for freshers, college students, and internships—clear, concise, and easy to review.
          </p>
        </div>
        <div className="resume-home-benefits-grid">
          <article className="resume-home-benefit">
            <span className="resume-home-benefit-number" aria-hidden="true">01</span>
            <h3>A Clear, Single-Page Layout</h3>
            <p>
              Consistent headings, spacing, and a clean A4 fresher resume template make your CV easy to scan.
              Character limits encourage concise writing, and your finished resume downloads free as a
              single-page PDF.
            </p>
          </article>
          <article className="resume-home-benefit">
            <span className="resume-home-benefit-number" aria-hidden="true">02</span>
            <h3>A Structured Professional Profile</h3>
            <p>
              Built as a professional resume maker online for college students and freshers—present your
              contact details, summary, skills, and education in the official VOLTARE order without login.
            </p>
          </article>
          <article className="resume-home-benefit">
            <span className="resume-home-benefit-number" aria-hidden="true">03</span>
            <h3>Projects and Experience</h3>
            <p>
              Ideal as a resume builder for internships and entry-level roles—showcase research, projects,
              and experience with roles, dates, and crisp bullet points.
            </p>
          </article>
        </div>
      </section>
      <Footer />
    </div>
  );
}
