// Buttons of the design system ("Button / Primary", "Button / Small").
// primary = lime, the main action of a screen; dark = filled secondary action;
// secondary = white with a border. Links that look like buttons use buttonClass().
import type { ButtonHTMLAttributes } from 'react';
import { buttonClass, type ButtonStyle } from './buttonClass';

type Props = ButtonHTMLAttributes<HTMLButtonElement> & ButtonStyle;

export function Button({ variant, size, block, className, type = 'button', ...rest }: Props) {
  const classes = buttonClass({ variant, size, block });
  return (
    <button type={type} className={className ? `${classes} ${className}` : classes} {...rest} />
  );
}
