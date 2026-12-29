// /about — what Kinetune does (Figma "About"). Not in the main navigation: linked
// from Settings and from the login page; readable without login (the links to the
// rules and the library ask for the login first).
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import arrowIcon from '../assets/icons/arrow-right-small.svg';
import lockIcon from '../assets/icons/lock-medium.svg';
import { Card } from '../components/Card';
import { PageHeader } from '../components/PageHeader';

const STEPS = [
  {
    title: 'Build a plan',
    text: 'Choose exercises from the library. Kinetune checks the plan while you build it.',
  },
  {
    title: 'Participants check in',
    text: 'Before the class they scan a QR code and answer about energy, sleep and discomfort.',
  },
  {
    title: 'Get suggestions',
    text: 'After you close the check-in, Kinetune suggests changes for this group.',
  },
  {
    title: 'You decide',
    text: 'Accept or decline each suggestion. Accepted changes apply only to this class.',
  },
];

const LIBRARY = [
  {
    title: 'Families',
    text: 'Similar exercises that can stand in for each other. Suggestions come from the library, never from outside it.',
  },
  {
    title: 'Easier and harder versions',
    text: 'Versions differ in difficulty, mode, balance or joint load. Kinetune may suggest an easier one, never a harder one.',
  },
];

interface SectionProps {
  id: string;
  title: string;
  to: string;
  link: string;
  /** the link text on a phone, a part of the full one */
  shortLink: string;
  children: ReactNode;
}

function Section({ id, title, to, link, shortLink, children }: SectionProps) {
  return (
    <section className="about__section" aria-labelledby={id}>
      <div className="about__head">
        <h2 id={id}>{title}</h2>
        <Link to={to} className="about__link" aria-label={link}>
          <span className="about__link-long">{link}</span>
          <span className="about__link-short">{shortLink}</span>
          <img src={arrowIcon} alt="" width={16} height={16} />
        </Link>
      </div>
      {children}
    </section>
  );
}

export function AboutPage() {
  return (
    <div className="about">
      <PageHeader title="About Kinetune" />
      <p className="about__lead">
        Kinetune helps a coach of group stretching classes adapt a training plan to how the group
        feels on the day.
      </p>

      <Section
        id="about-class"
        title="How a class works"
        to="/rules"
        link="How the rules work"
        shortLink="Rules"
      >
        <ol className="about__steps">
          {STEPS.map(({ title, text }, i) => (
            <li key={title} className="card about__step">
              <span className="about__number" aria-hidden="true">
                {i + 1}
              </span>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </Section>

      <Section
        id="about-library"
        title="The exercise library"
        to="/library/exercises"
        link="Open the library"
        shortLink="Library"
      >
        <div className="about__cards">
          {LIBRARY.map(({ title, text }) => (
            <Card key={title} className="about__card">
              <h3>{title}</h3>
              <p>{text}</p>
            </Card>
          ))}
        </div>
      </Section>

      <section className="about__privacy" aria-labelledby="about-privacy">
        <span className="about__privacy-icon">
          <img src={lockIcon} alt="" width={22} height={22} />
        </span>
        <div>
          <h2 id="about-privacy">Privacy</h2>
          <p>
            Check-ins are anonymous: no names and no contact details. You see only how many people
            gave each answer.
          </p>
        </div>
      </section>
    </div>
  );
}
