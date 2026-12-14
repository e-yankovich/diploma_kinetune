// /settings — opened with the gear in the top bar. Profile, password and
// log out come with login; until then the page links to About.
import { Link } from 'react-router-dom';
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';

export function SettingsPage() {
  return (
    <div className="page-narrow">
      <PageHeader title="Settings" />
      <Card title="Account">
        <p className="muted">Your name, password and log out come with login.</p>
      </Card>
      <Card className="settings-about">
        <Link to="/about" className="row-link">
          <span>About Kinetune</span>
          <span aria-hidden="true">›</span>
        </Link>
      </Card>
    </div>
  );
}
