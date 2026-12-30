import React, { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import ResumeBuilder from './pages/ResumeBuilder';
import ResumeHome from './pages/ResumeHome';
import AdminLogin from './pages/AdminLogin';
import AdminDashboard from './pages/AdminDashboard';
import AdminAnalytics from './pages/AdminAnalytics';
import TargetCursor from './components/TargetCursor';
import VoltareLoader from './components/VoltareLoader';
import { trackEntered } from './utils/trackVisit';

const TARGET_CURSOR_ENABLED = false;

/**
 * HashRedirect Component
 * Ensures hash-based links (e.g. #/admin or #admin) correctly route to their target
 */
function HashRedirect() {
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    const hash = window.location.hash;
    if (hash === '#/admin' || hash === '#admin' || hash === '#/admin-login' || hash === '#admin-login') {
      navigate('/admin', { replace: true });
    } else if (hash === '#/admin/dashboard' || hash === '#/admin-dashboard' || hash === '#admin/dashboard') {
      navigate('/admin/dashboard', { replace: true });
    }
  }, [location, navigate]);

  useEffect(() => {
    const isPrivate = location.pathname.startsWith('/builder') || location.pathname.startsWith('/admin');
    const robotsMeta = document.querySelector('meta[name="robots"]');
    if (robotsMeta) {
      robotsMeta.setAttribute('content', isPrivate ? 'noindex, nofollow' : 'index, follow');
    }
  }, [location.pathname]);

  return null;
}

export default function App() {
  const [showLoader, setShowLoader] = useState(true);

  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      {showLoader && <VoltareLoader onComplete={() => { setShowLoader(false); trackEntered(); }} />}
      <HashRedirect />
      {TARGET_CURSOR_ENABLED && (
        <TargetCursor targetSelector="button, a, input, textarea, select, [role='tab'], [role='button']" />
      )}
      <Routes>
        {/* Format selection landing page */}
        <Route path="/" element={<ResumeHome />} />

        {/* Resume builders */}
        <Route path="/builder/strict" element={<ResumeBuilder initialMode="standard" />} />
        <Route path="/builder/technical" element={<ResumeBuilder initialMode="flexible" />} />
        <Route path="/builder/non-technical" element={<ResumeBuilder initialMode="non_technical" />} />
        <Route path="/upload" element={<Navigate to="/" replace />} />

        {/* Dedicated Admin Login Routes */}
        <Route path="/admin" element={<AdminLogin />} />
        <Route path="/admin-login" element={<AdminLogin />} />

        {/* Dedicated Admin Dashboard Routes */}
        <Route path="/admin/dashboard" element={<AdminDashboard />} />
        <Route path="/admin-dashboard" element={<AdminDashboard />} />
        <Route path="/admin/analytics" element={<AdminAnalytics />} />

        {/* Fallback to Resume Builder */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
