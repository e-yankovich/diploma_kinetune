// Class names of the button styles, shared by <Button> and links that look like buttons.
export type ButtonVariant = 'primary' | 'dark' | 'secondary';
export type ButtonSize = 'default' | 'large';

export interface ButtonStyle {
  variant?: ButtonVariant;
  size?: ButtonSize;
  block?: boolean;
}

export function buttonClass({
  variant = 'primary',
  size = 'default',
  block = false,
}: ButtonStyle = {}) {
  const classes = ['button', `button--${variant}`];
  if (size === 'large') classes.push('button--large');
  if (block) classes.push('button--block');
  return classes.join(' ');
}
