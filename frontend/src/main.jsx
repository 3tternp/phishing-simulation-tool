import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';
import { AdminApp } from './pages/AdminApp.jsx';
import { TargetExperience } from './pages/TargetExperience.jsx';

function Router() {
  const [path, setPath] = useState(window.location.pathname);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  if (path.startsWith('/target/')) {
    return <TargetExperience />;
  }
  return <AdminApp />;
}

createRoot(document.getElementById('root')).render(<Router />);
