import React from 'react';
import { useNavigate } from 'react-router-dom';
import Header from '../components/Header';
import Footer from '../components/Footer';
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
      <Header subtitle="Choose your resume format" />
      <main>
        <ModeSwitcher onSelectMode={(mode) => navigate(BUILDER_PATHS[mode])} />
      </main>
      <Footer />
    </div>
  );
}
