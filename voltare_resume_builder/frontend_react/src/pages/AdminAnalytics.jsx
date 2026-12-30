import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Header from '../components/Header';
import Footer from '../components/Footer';
import './AdminAnalytics.css';

const PERIODS = [
  { id: 'today', label: 'Today', days: 1 },
  { id: '7', label: 'Last 7 days', days: 7 },
  { id: '30', label: 'Last 30 days', days: 30 },
  { id: 'all', label: 'All time', days: null },
];

function readSession(key) {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function formatDate(date) {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
  });
}

function formatRatio(generated, entered) {
  if (!entered) return '–';
  return `${Math.round((generated / entered) * 1000) / 10}%`;
}

function filterDays(days, today, length) {
  if (!length) return days;
  const start = new Date(`${today}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() - (length - 1));
  const first = start.toISOString().slice(0, 10);
  return days.filter((day) => day.date >= first && day.date <= today);
}

export default function AdminAnalytics() {
  const navigate = useNavigate();
  const adminUser = readSession('voltare_admin_user') || 'Administrator';
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [periodId, setPeriodId] = useState('7');

  const load = useCallback(async () => {
    const token = readSession('voltare_admin_token');
    if (!token) {
      navigate('/admin', { replace: true });
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/admin/analytics', {
        headers: { Authorization: `Bearer ${token}` },
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || 'The analytics could not be loaded.');
      setReport(body);
    } catch (err) {
      setError(err.message || 'The analytics could not be loaded.');
    } finally {
      setIsLoading(false);
    }
  }, [navigate]);

  useEffect(() => {
    load();
  }, [load]);

  const period = PERIODS.find((item) => item.id === periodId);
  const days = report ? filterDays(report.days, report.today, period.days) : [];
  const entered = days.reduce((sum, day) => sum + day.entered, 0);
  const generated = days.reduce((sum, day) => sum + day.generated_pdf, 0);

  return (
    <div className="admin-page-container">
      <Header subtitle="Analytics — Administrator Dashboard" />

      <div className="admin-dashboard-nav">
        <div className="admin-nav-user-badge">
          <span className="admin-nav-user-icon">🛡️</span>
          <span>Logged in as: <strong>{adminUser}</strong></span>
        </div>
        <div className="admin-nav-actions">
          <button type="button" className="admin-nav-btn" onClick={() => navigate('/admin/dashboard')}>
            ← Resume Masking
          </button>
          <button type="button" className="admin-nav-btn" onClick={load} disabled={isLoading}>
            {isLoading ? 'Loading…' : 'Refresh'}
          </button>
        </div>
      </div>

      <main className="admin-dashboard-main">
        {error && (
          <div className="admin-dashboard-alert error" role="alert">
            <span>⚠️</span>
            <div className="alert-content">{error}</div>
          </div>
        )}

        {!report && isLoading && <p className="analytics-note" role="status">Loading analytics…</p>}

        {report && (
          <>
            <div className="analytics-periods" role="group" aria-label="Time period">
              {PERIODS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="admin-nav-btn"
                  aria-pressed={item.id === periodId}
                  onClick={() => setPeriodId(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <div className="analytics-tiles">
              <div className="admin-card">
                <div className="analytics-label">People entered</div>
                <div className="analytics-value">{entered.toLocaleString('en-IN')}</div>
              </div>
              <div className="admin-card">
                <div className="analytics-label">Generated a PDF</div>
                <div className="analytics-value">{generated.toLocaleString('en-IN')}</div>
              </div>
              <div className="admin-card">
                <div className="analytics-label">PDF ratio</div>
                <div className="analytics-value">{formatRatio(generated, entered)}</div>
                <div className="analytics-note">
                  {generated.toLocaleString('en-IN')} of {entered.toLocaleString('en-IN')} people
                </div>
              </div>
            </div>

            <div className="admin-card">
              <div className="admin-card-header">
                <h2>Day by day</h2>
              </div>
              {days.length === 0 ? (
                <p className="analytics-note">No visits recorded in this period.</p>
              ) : (
                <div className="analytics-table-wrap">
                  <table className="analytics-table">
                    <thead>
                      <tr>
                        <th scope="col">Date</th>
                        <th scope="col">Entered</th>
                        <th scope="col">Generated PDF</th>
                        <th scope="col">Ratio</th>
                      </tr>
                    </thead>
                    <tbody>
                      {days.map((day) => (
                        <tr key={day.date}>
                          <th scope="row">{formatDate(day.date)}</th>
                          <td>{day.entered.toLocaleString('en-IN')}</td>
                          <td>{day.generated_pdf.toLocaleString('en-IN')}</td>
                          <td>{formatRatio(day.generated_pdf, day.entered)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <p className="analytics-note">
              Each browser is counted once per day (Indian time). No personal details are collected.
            </p>
          </>
        )}
      </main>

      <Footer />
    </div>
  );
}
