import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { App } from './App';
import { routerFuture } from './routerFuture';
import { ErrorBoundary } from './components/ErrorBoundary';
import { AppStateProvider } from './state/AppStateProvider';
import './styles/tokens.css';
import './styles/base.css';
import './styles/layout.css';
import './styles/components.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <AppStateProvider>
        <BrowserRouter future={routerFuture}>
          <App />
        </BrowserRouter>
      </AppStateProvider>
    </ErrorBoundary>
  </StrictMode>,
);
