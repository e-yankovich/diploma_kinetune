// /about — what Kinetune does. Not in the main navigation: linked from Settings
// (and later from the login page, readable without login).
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';

export function AboutPage() {
  return (
    <div className="page-narrow">
      <PageHeader title="About Kinetune" />
      <Card className="about">
        <p>
          Kinetune helps a coach of group stretching classes adapt a training plan to how the group
          feels on the day.
        </p>

        <h2 className="card__title">How a class works</h2>
        <ol>
          <li>The coach builds a plan from the exercise library, and the platform checks it.</li>
          <li>Before the class, participants check in anonymously with a QR code.</li>
          <li>The platform suggests changes to the plan for this group.</li>
          <li>The coach accepts or declines each suggestion. The plan never changes by itself.</li>
        </ol>

        <h2 className="card__title">The exercise library</h2>
        <ul>
          <li>
            <strong>Families</strong> group exercises that can stand in for each other.
          </li>
          <li>
            <strong>Easier and harder versions</strong> are one step down or up in difficulty, mode,
            balance or joint load.
          </li>
        </ul>

        <h2 className="card__title">Privacy</h2>
        <p>
          A check-in has no name and no contact details. The coach sees only the number of
          participants for each answer.
        </p>

        <p className="muted">
          This prototype has the exercise library. Plans, sessions and suggestions are being built.
        </p>
      </Card>
    </div>
  );
}
