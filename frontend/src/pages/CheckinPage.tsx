// /c/:token — the participant's anonymous check-in (US3.3; Figma "12 · Check-in").
// No account, no navigation of the coach app. The form asks three things:
// energy (required), where there is discomfort (at least one body part or
// "No discomfort") and poor sleep (optional switch). It shows the coach and the
// date and time of the class, never the group name. Language: EN or RU, from the
// browser at first, then the switch (kept in this browser); answers stay when the
// language changes (AC3). After sending, a browser flag shows "You have already
// checked in" on the next visit (AC2); nothing identifying is sent.
import { type FormEvent, useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import checkLargeIcon from '../assets/icons/check-large.svg';
import checkOnDarkIcon from '../assets/icons/check-on-dark.svg';
import checkedTwiceIcon from '../assets/icons/checked-twice.svg';
import energyHighIcon from '../assets/icons/energy-high.svg';
import energyLowIcon from '../assets/icons/energy-low.svg';
import energyNormalIcon from '../assets/icons/energy-normal.svg';
import lockIcon from '../assets/icons/lock.svg';
import { getCheckinForm, sendCheckin, TOKEN_PATTERN } from '../api/checkin';
import { ApiError } from '../api/client';
import {
  CHECKIN_TEXT,
  type CheckinText,
  classLine,
  LANGUAGE_KEY,
  LANGUAGE_LABEL,
  LANGUAGES,
  type Language,
  pickLanguage,
} from '../i18n/checkin';
import type { CheckinForm, Energy } from '../types/api';
import { hasCheckedIn, markCheckedIn, readStored, store } from '../utils/checkinFlag';

type View = 'loading' | 'error' | 'unknown' | 'closed' | 'already' | 'form' | 'thanks';

const ENERGY: { value: Energy; label: keyof CheckinText; icon: string }[] = [
  { value: 'low', label: 'energyLow', icon: energyLowIcon },
  { value: 'normal', label: 'energyNormal', icon: energyNormalIcon },
  { value: 'high', label: 'energyHigh', icon: energyHighIcon },
];

function LanguageSwitch({
  language,
  label,
  onChange,
}: {
  language: Language;
  label: string;
  onChange: (language: Language) => void;
}) {
  return (
    <div className="lang-switch" role="group" aria-label={label}>
      {LANGUAGES.map((code) => (
        <button
          key={code}
          type="button"
          className="lang-switch__option"
          lang={code}
          aria-pressed={code === language}
          onClick={() => onChange(code)}
        >
          {/* the accessible name starts with the visible text (WCAG 2.5.3) */}
          {LANGUAGE_LABEL[code].short}{' '}
          <span className="visually-hidden">{LANGUAGE_LABEL[code].name}</span>
        </button>
      ))}
    </div>
  );
}

function Message({
  icon,
  line,
  title,
  text,
  action,
}: {
  icon: string;
  line?: string;
  title: string;
  text: string;
  action?: { label: string; onClick: () => void };
}) {
  return (
    <section className="checkin-message" aria-live="polite">
      <span className="checkin-message__disc">
        <img src={icon} alt="" width={32} height={32} />
      </span>
      {line && <p className="checkin-message__line">{line}</p>}
      <h1 className="checkin-message__title">{title}</h1>
      <p className="checkin-message__text">{text}</p>
      {action && (
        <button type="button" className="button button--secondary" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </section>
  );
}

export function CheckinPage() {
  const token = useParams().token ?? '';
  const [language, setLanguage] = useState<Language>(() =>
    pickLanguage(readStored(LANGUAGE_KEY), navigator.languages ?? [navigator.language]),
  );
  const t = CHECKIN_TEXT[language];
  const [form, setForm] = useState<CheckinForm | null>(null);
  const [view, setView] = useState<View>('loading');
  const [attempt, setAttempt] = useState(0);

  const [energy, setEnergy] = useState<Energy | null>(null);
  const [areas, setAreas] = useState<number[]>([]);
  const [noDiscomfort, setNoDiscomfort] = useState(false);
  const [poorSleep, setPoorSleep] = useState(false);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(false);

  // the page language for screen readers, hyphenation and the tab title
  useEffect(() => {
    const before = { lang: document.documentElement.lang, title: document.title };
    document.documentElement.lang = language;
    document.title = t.pageTitle;
    return () => {
      document.documentElement.lang = before.lang;
      document.title = before.title;
    };
  }, [language, t.pageTitle]);

  useEffect(() => {
    if (!TOKEN_PATTERN.test(token)) {
      setView('unknown');
      return;
    }
    let cancelled = false;
    setView('loading');
    getCheckinForm(token)
      .then((loaded) => {
        if (cancelled) return;
        setForm(loaded);
        if (hasCheckedIn(token)) setView('already');
        else setView(loaded.status === 'open' ? 'form' : 'closed');
      })
      .catch((cause: unknown) => {
        if (cancelled) return;
        const status = cause instanceof ApiError ? cause.status : 0;
        if (status === 404 || status === 422) setView('unknown');
        // the answer was sent before but the form cannot be loaded: still "already"
        else setView(hasCheckedIn(token) ? 'already' : 'error');
      });
    return () => {
      cancelled = true;
    };
  }, [token, attempt]);

  const chooseLanguage = useCallback((next: Language) => {
    setLanguage(next);
    store(LANGUAGE_KEY, next);
  }, []);

  const toggleArea = (id: number) => {
    setNoDiscomfort(false);
    setAreas((current) =>
      current.includes(id) ? current.filter((area) => area !== id) : [...current, id],
    );
  };

  const toggleNone = () => {
    setAreas([]);
    setNoDiscomfort((current) => !current);
  };

  const complete = energy !== null && (noDiscomfort || areas.length > 0);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!complete || sending) return;
    setSending(true);
    setSendError(false);
    try {
      await sendCheckin(token, {
        energy,
        poor_sleep: poorSleep,
        discomfort: noDiscomfort ? [] : areas,
        language,
      });
      markCheckedIn(token);
      setView('thanks');
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) setView('closed');
      else if (cause instanceof ApiError && cause.status === 404) setView('unknown');
      else setSendError(true); // the answers stay; the participant can send again
    } finally {
      setSending(false);
    }
  };

  const line = form ? classLine(form.coach_name, form.starts_at, language) : undefined;

  let content;
  if (view === 'loading') {
    content = (
      <p className="checkin-loading muted" role="status">
        {t.loading}
      </p>
    );
  } else if (view === 'unknown') {
    content = <Message icon={lockIcon} title={t.unknownTitle} text={t.unknownText} />;
  } else if (view === 'error') {
    content = (
      <Message
        icon={lockIcon}
        title={t.errorTitle}
        text={t.errorText}
        action={{ label: t.retry, onClick: () => setAttempt((n) => n + 1) }}
      />
    );
  } else if (view === 'closed') {
    content = <Message icon={lockIcon} line={line} title={t.closedTitle} text={t.closedText} />;
  } else if (view === 'already') {
    content = (
      <Message icon={checkedTwiceIcon} line={line} title={t.alreadyTitle} text={t.alreadyText} />
    );
  } else if (view === 'thanks') {
    content = (
      <Message icon={checkLargeIcon} line={line} title={t.thanksTitle} text={t.thanksText} />
    );
  } else {
    content = (
      <form className="checkin-form" onSubmit={submit} noValidate>
        <header className="checkin-form__header">
          <p className="checkin-form__line">{line}</p>
          <h1 className="checkin-form__title">{t.title}</h1>
          <p className="checkin-form__intro">{t.intro}</p>
        </header>

        <fieldset className="checkin-card">
          <legend className="checkin-card__title">{t.energy}</legend>
          <div className="energy-options">
            {ENERGY.map((option) => (
              <label key={option.value} className="energy-option">
                <input
                  type="radio"
                  name="energy"
                  className="visually-hidden"
                  value={option.value}
                  checked={energy === option.value}
                  onChange={() => setEnergy(option.value)}
                />
                <span className="energy-option__box">
                  <img src={option.icon} alt="" width={40} height={40} />
                  <span className="energy-option__label">{t[option.label]}</span>
                  <span className="energy-option__radio" aria-hidden="true">
                    {energy === option.value && (
                      <img src={checkOnDarkIcon} alt="" width={16} height={16} />
                    )}
                  </span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="checkin-card">
          <legend className="checkin-card__title">
            {t.discomfort}
            <span className="checkin-card__hint">{t.discomfortHint}</span>
          </legend>
          <div className="area-chips">
            {form?.body_areas.map((area) => (
              <label key={area.id} className="area-chip">
                <input
                  type="checkbox"
                  className="visually-hidden"
                  checked={areas.includes(area.id)}
                  onChange={() => toggleArea(area.id)}
                />
                <span className="area-chip__box">
                  {areas.includes(area.id) && (
                    <img src={checkOnDarkIcon} alt="" width={16} height={16} />
                  )}
                  {language === 'ru' ? area.name_ru : area.name_en}
                </span>
              </label>
            ))}
            <label className="area-chip area-chip--none">
              <input
                type="checkbox"
                className="visually-hidden"
                checked={noDiscomfort}
                onChange={toggleNone}
              />
              <span className="area-chip__box">
                {noDiscomfort && <img src={checkOnDarkIcon} alt="" width={16} height={16} />}
                {t.noDiscomfort}
              </span>
            </label>
          </div>
        </fieldset>

        <label className="checkin-card checkin-sleep">
          <span className="checkin-sleep__label">{t.poorSleep}</span>
          <input
            type="checkbox"
            role="switch"
            className="switch"
            checked={poorSleep}
            onChange={(event) => setPoorSleep(event.target.checked)}
          />
        </label>

        <p className="checkin-form__privacy">{t.privacy}</p>

        {sendError && (
          <p className="field__error checkin-form__error" role="alert">
            {t.sendFailed}
          </p>
        )}
        {!complete && (
          <p id="checkin-missing" className="checkin-form__missing">
            {t.missing}
          </p>
        )}
        <button
          type="submit"
          className="button button--primary button--large button--block"
          disabled={!complete || sending}
          aria-describedby={complete ? undefined : 'checkin-missing'}
        >
          {sending ? t.sending : t.submit}
        </button>
      </form>
    );
  }

  return (
    <div className="checkin-page" lang={language}>
      <header className="checkin-page__bar">
        <span className="checkin-page__brand" lang="en">
          Kinetune
        </span>
        <LanguageSwitch language={language} label={t.languageSwitch} onChange={chooseLanguage} />
      </header>
      <main className="checkin-page__main">{content}</main>
    </div>
  );
}
