// Search box of a list: applies SEARCH_DELAY_MS after the coach stops typing,
// and only a valid text (2–100 characters, or empty) is passed on. The error
// is shown for the text as it was at the pause, not on every key.
import { useEffect, useRef, useState } from 'react';
import { SEARCH_DELAY_MS, SEARCH_MAX, validateSearch } from '../utils/validation';

interface Props {
  id: string;
  /** visible to screen readers only; the placeholder shows the same text */
  label: string;
  placeholder?: string;
  /** the search that is applied now */
  value: string;
  onSearch: (q: string) => void;
}

export function SearchBox({ id, label, placeholder = label, value, onSearch }: Props) {
  const [text, setText] = useState(value);
  const [pausedText, setPausedText] = useState(value);
  const latest = useRef({ value, onSearch });
  latest.current = { value, onSearch };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setPausedText(text);
      const q = text.trim();
      if (validateSearch(text) === null && q !== latest.current.value) latest.current.onSearch(q);
    }, SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [text]);

  const error = validateSearch(pausedText);
  const errorId = `${id}-error`;
  return (
    <div className="search-field">
      <label htmlFor={id} className="visually-hidden">
        {label}
      </label>
      <input
        id={id}
        type="search"
        placeholder={placeholder}
        value={text}
        maxLength={SEARCH_MAX}
        autoComplete="off"
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        onChange={(e) => setText(e.target.value)}
      />
      {error && (
        <span id={errorId} className="field__error">
          {error}
        </span>
      )}
    </div>
  );
}
