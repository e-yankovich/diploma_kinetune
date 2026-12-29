// Texts of the participant's check-in form in every form language (US3.3: EN and RU).
// One dictionary per language with the same keys: TypeScript refuses a language
// with a missing key. Adding a language = add its code to LANGUAGES, a dictionary
// and a label; nothing else changes. The coach screens can use the same pattern
// later (coach UI: English only in the MVP).
import { STUDIO_TIME_ZONE } from '../utils/format';
import { tidyAll } from './tidy';

export const LANGUAGES = ['ru', 'en'] as const; // order of the language switch
export type Language = (typeof LANGUAGES)[number];

/** Short name on the language switch and its accessible name. */
export const LANGUAGE_LABEL: Record<Language, { short: string; name: string }> = {
  ru: { short: 'RU', name: 'Русский' },
  en: { short: 'EN', name: 'English' },
};

const en = {
  pageTitle: 'Check-in · Kinetune',
  languageSwitch: 'Language',
  title: 'How are you today?',
  intro: 'Three quick questions before class',
  energy: 'Energy today',
  energyLow: 'Low',
  energyNormal: 'Normal',
  energyHigh: 'High',
  discomfort: 'Where do you feel discomfort?',
  discomfortHint: 'Choose all that apply',
  noDiscomfort: 'No discomfort',
  poorSleep: 'Poor sleep last night',
  privacy:
    'Anonymous and voluntary: your coach only sees group totals. This is not medical advice. ' +
    'This browser only remembers that you have answered. Group totals are used in a study of this platform.',
  submit: 'Submit',
  sending: 'Sending…',
  missing: 'Choose your energy and where you feel discomfort, or “No discomfort”.',
  sendFailed: 'Your answer was not sent. Check the connection and try again.',
  loading: 'Loading…',
  closedTitle: 'The check-in is closed',
  closedText: 'This class no longer takes answers. See you in class!',
  alreadyTitle: 'You have already checked in',
  alreadyText:
    'An answer for this class was already sent from this phone. You don’t need to answer again.',
  thanksTitle: 'Thank you!',
  thanksText: 'Your answer was sent. Your coach will only see group totals. Enjoy the class!',
  unknownTitle: 'This link does not work',
  unknownText: 'Check the link or scan the QR code in the studio again.',
  errorTitle: 'The form could not be loaded',
  errorText: 'Check the connection and try again.',
  retry: 'Try again',
};

export type CheckinText = { [K in keyof typeof en]: string };

const ru: CheckinText = {
  pageTitle: 'Чек-ин · Kinetune',
  languageSwitch: 'Язык',
  title: 'Как вы сегодня?',
  intro: 'Три коротких вопроса перед занятием',
  energy: 'Энергия сегодня',
  energyLow: 'Низкая',
  energyNormal: 'Нормальная',
  energyHigh: 'Высокая',
  discomfort: 'Где есть дискомфорт?',
  discomfortHint: 'Можно выбрать несколько',
  noDiscomfort: 'Нигде',
  poorSleep: 'Плохо спал(а) этой ночью',
  privacy:
    'Анонимно и добровольно: тренер видит только общие цифры по группе. Это не медицинский совет. ' +
    'Браузер запомнит только то, что вы ответили. Общие цифры используются в исследовании этой платформы.',
  submit: 'Отправить',
  sending: 'Отправляем…',
  missing: 'Выберите уровень энергии и где есть дискомфорт или «Нигде».',
  sendFailed: 'Ответ не отправлен. Проверьте интернет и попробуйте ещё раз.',
  loading: 'Загрузка…',
  closedTitle: 'Чек-ин закрыт',
  closedText: 'Ответы на это занятие больше не принимаются. Увидимся в зале!',
  alreadyTitle: 'Вы уже отметились',
  alreadyText: 'С этого телефона ответ на это занятие уже отправлен. Ещё раз отвечать не нужно.',
  thanksTitle: 'Спасибо!',
  thanksText: 'Ответ отправлен. Тренер увидит только общие цифры по группе. Хорошего занятия!',
  unknownTitle: 'Ссылка не работает',
  unknownText: 'Проверьте ссылку или ещё раз отсканируйте QR-код в зале.',
  errorTitle: 'Не удалось загрузить\u00a0форму',
  errorText: 'Проверьте интернет и попробуйте ещё раз.',
  retry: 'Попробовать ещё раз',
};

export const CHECKIN_TEXT: Record<Language, CheckinText> = { en: tidyAll(en), ru: tidyAll(ru) };

/** Locale of dates and times in each language. */
const LOCALE: Record<Language, string> = { en: 'en-GB', ru: 'ru-RU' };

export const LANGUAGE_KEY = 'kinetune.language';

/**
 * The form language: the one chosen before on this browser, else the browser's
 * first language when it is a form language (ru-RU -> ru), else English.
 */
export function pickLanguage(stored: string | null, browserLanguages: readonly string[]): Language {
  const known = (code: string | null | undefined): Language | null => {
    const base = (code ?? '').toLowerCase().split('-')[0];
    return (LANGUAGES as readonly string[]).includes(base) ? (base as Language) : null;
  };
  return known(stored) ?? known(browserLanguages[0]) ?? 'en';
}

/** "Laura · Tue, 22 Dec · 19:00" / "Laura · вт, 22 дек. · 19:00" in the studio time zone. */
export function classLine(coachName: string, startsAt: string, language: Language): string {
  const moment = new Date(startsAt);
  const parts = new Intl.DateTimeFormat(LOCALE[language], {
    timeZone: STUDIO_TIME_ZONE,
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  }).formatToParts(moment);
  const part = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  // the same shape in every language: weekday, day month
  const date = `${part('weekday')}, ${part('day')} ${part('month')}`;
  const time = new Intl.DateTimeFormat('en-GB', {
    timeZone: STUDIO_TIME_ZONE,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(moment);
  return `${coachName} · ${date} · ${time}`;
}
