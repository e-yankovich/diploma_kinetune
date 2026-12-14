// Placeholder of a main section that is not built yet (Sessions, Plans).
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';

interface Props {
  title: string;
  heading: string;
  text: string;
}

export function ComingSoon({ title, heading, text }: Props) {
  return (
    <>
      <PageHeader title={title} />
      <Card title={heading}>
        <p className="muted">{text}</p>
        <p className="muted">This part comes in the next version.</p>
      </Card>
    </>
  );
}
