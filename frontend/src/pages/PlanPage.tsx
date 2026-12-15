// /plans/new and /plans/:id — placeholder until the plan builder (step 4.5)
// and the locked plan view (step 4.6) are built.
import { useParams } from 'react-router-dom';
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';

export function PlanPage() {
  const { id } = useParams();
  return (
    <>
      <PageHeader title={id ? 'Plan' : 'New plan'} />
      <Card title="The plan builder is not built yet">
        <p className="muted">
          Here you will add exercises to the warm-up, the main part and the cool-down, and see the
          plan check after every change.
        </p>
        <p className="muted">This part comes in the next version.</p>
      </Card>
    </>
  );
}
