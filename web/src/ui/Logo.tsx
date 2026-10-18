import { cx } from './cx'

export interface LogoProps {
  variant?: 'full' | 'mark'
  size?: 'sm' | 'md' | 'lg' | 'xl' // full: 88/160/220 px wide (md default 88), mark: 24/28/40
  className?: string
}
// SQUAREM logo. Two images, swapped by the theme tokens --show-l / --show-d (CSS only, no flash).
// Both carry alt text: the hidden one is display:none, so exactly one name reaches assistive tech in each theme.
export function Logo({ variant = 'full', size, className }: LogoProps) {
  const base = `/brand/${variant === 'mark' ? 'mark' : 'logo'}`
  return (
    <span className={cx('logo', variant, size && `logo-${size}`, className)}>
      <img className="l" src={`${base}-black.webp`} alt="SQUAREM" />
      <img className="d" src={`${base}-white.webp`} alt="SQUAREM" />
    </span>
  )
}
