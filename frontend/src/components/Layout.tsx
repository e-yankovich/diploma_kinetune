// Coach UI shell.
// Desktop (>= 48em): top bar with Kinetune, the main sections and the Settings gear.
// Mobile: top bar with Kinetune and the gear, and a floating bottom tab bar on the
// main sections; inner screens (exercise card, Settings, About) show a Back button
// instead and no tab bar.
import { Suspense } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import backIcon from '../assets/icons/back.svg';
import settingsIcon from '../assets/icons/settings.svg';
import { isInSection, MAIN_SECTIONS, parentPath } from './navigation';
import { SkeletonRows } from './Skeleton';
import { Toasts } from './Toasts';

function BackButton() {
  const navigate = useNavigate();
  const location = useLocation();
  const goBack = () => {
    // "default" = the first page of this visit: going back would leave the app
    if (location.key === 'default') navigate(parentPath(location.pathname));
    else navigate(-1);
  };
  return (
    <button type="button" className="icon-button topbar__back" onClick={goBack} aria-label="Back">
      <img src={backIcon} alt="" width={20} height={20} />
    </button>
  );
}

function SectionLinks({ variant }: { variant: 'top' | 'tabs' }) {
  const { pathname } = useLocation();
  return (
    <>
      {MAIN_SECTIONS.map((section) => {
        const active = isInSection(pathname, section);
        return (
          <Link
            key={section.to}
            to={section.to}
            aria-current={active ? 'page' : undefined}
            className={`${variant}-link${active ? ` ${variant}-link--active` : ''}`}
          >
            {variant === 'tabs' && <img src={section.icon} alt="" width={22} height={22} />}
            <span>{section.label}</span>
          </Link>
        );
      })}
    </>
  );
}

export function Layout({ inner = false }: { inner?: boolean }) {
  return (
    <div className={`layout${inner ? ' layout--inner' : ''}`}>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        {inner && <BackButton />}
        <Link to="/sessions" className="topbar__brand">
          Kinetune
        </Link>
        <nav aria-label="Main navigation" className="topnav">
          <SectionLinks variant="top" />
        </nav>
        <NavLink
          to="/settings"
          className="icon-button topbar__settings"
          aria-label="Settings"
          title="Settings"
        >
          <img src={settingsIcon} alt="" width={20} height={20} />
        </NavLink>
      </header>
      <main className="layout__main" id="main" tabIndex={-1}>
        {/* the shell stays while the file of a screen is loading */}
        <Suspense fallback={<SkeletonRows />}>
          <Outlet />
        </Suspense>
      </main>
      {!inner && (
        <nav aria-label="Main navigation" className="tabbar">
          <SectionLinks variant="tabs" />
        </nav>
      )}
      <Toasts />
    </div>
  );
}
