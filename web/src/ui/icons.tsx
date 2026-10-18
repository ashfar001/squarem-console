// Inline SVG icons (24 px grid, currentColor, aria-hidden). Usage: <Icon name="live" /> or <Icon name="alert" size="xs" />.
import type { ReactNode } from 'react'

const paths = {
  'logo': (<><rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5" opacity=".45"/><rect x="3" y="13" width="8" height="8" rx="1.5" opacity=".45"/><rect x="13" y="13" width="8" height="8" rx="1.5"/></>),
  'live': (<><path d="M3 12h4l2.5-6 5 12 2.5-6h4" fill="none"/></>),
  'clock': (<><circle cx="12" cy="12" r="8.5" fill="none"/><path d="M12 7.5V12l3 2" fill="none"/></>),
  'bell': (<><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z" fill="none"/><path d="M10 20.5h4" fill="none"/></>),
  'folder': (<><path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z" fill="none"/></>),
  'file': (<><path d="M7 3.5h7l4.5 4.5v12.5H7z" fill="none"/><path d="M14 3.5V8h4.5" fill="none"/></>),
  'report': (<><rect x="5.5" y="4.5" width="13" height="16" rx="2" fill="none"/><path d="M9 4.5V3h6v1.5M9 10h6M9 13.5h6M9 17h3.5" fill="none"/></>),
  'sessions': (<><path d="M4 6.5h3M4 12h3M4 17.5h3M10 6.5h10M10 12h7M10 17.5h9" fill="none"/></>),
  'users': (<><circle cx="9" cy="8.5" r="3.5" fill="none"/><path d="M2.5 19.5a6.5 6.5 0 0 1 13 0M16 5.2a3.5 3.5 0 0 1 0 6.6M18.5 14a6.5 6.5 0 0 1 3 5.5" fill="none"/></>),
  'device': (<><rect x="3" y="4.5" width="18" height="12" rx="1.5" fill="none"/><path d="M9 20h6M12 16.5V20" fill="none"/></>),
  'menu': (<><path d="M4 7h16M4 12h16M4 17h16" fill="none"/></>),
  'close': (<><path d="M6 6l12 12M18 6L6 18" fill="none"/></>),
  'chev-left': (<><path d="M14.5 6l-6 6 6 6" fill="none"/></>),
  'chev-right': (<><path d="M9.5 6l6 6-6 6" fill="none"/></>),
  'chev-down': (<><path d="M6 9.5l6 6 6-6" fill="none"/></>),
  'download': (<><path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14" fill="none"/></>),
  'plus': (<><path d="M12 5v14M5 12h14" fill="none"/></>),
  'trash': (<><path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13" fill="none"/></>),
  'sun': (<><circle cx="12" cy="12" r="4" fill="none"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" fill="none"/></>),
  'moon': (<><path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z" fill="none"/></>),
  'system': (<><rect x="3" y="4.5" width="18" height="12" rx="1.5" fill="none"/><path d="M8 20h8" fill="none"/><path d="M12 4.5v12" fill="none" opacity=".5"/></>),
  'logout': (<><path d="M14 4.5H6.5v15H14M10 12h10M16.5 8.5L20 12l-3.5 3.5" fill="none"/></>),
  'alert': (<><path d="M12 3.5l9.5 16.5h-19z" fill="none"/><path d="M12 10v4.5M12 17v.5" fill="none"/></>),
  'info': (<><circle cx="12" cy="12" r="8.5" fill="none"/><path d="M12 11v5.5M12 7.5v.5" fill="none"/></>),
  'check': (<><path d="M5 12.5l4.5 4.5L19 7.5" fill="none"/></>),
  'coffee': (<><path d="M4.5 9h12v5a5 5 0 0 1-5 5h-2a5 5 0 0 1-5-5zM16.5 10.5h1.5a2.5 2.5 0 0 1 0 5h-1.8M8 3.5v2.5M12 3.5v2.5" fill="none"/></>),
  'dash': (<><rect x="4" y="4" width="7" height="7" rx="1.5" fill="none"/><rect x="13" y="4" width="7" height="4.5" rx="1.5" fill="none"/><rect x="13" y="10.5" width="7" height="9.5" rx="1.5" fill="none"/><rect x="4" y="13" width="7" height="7" rx="1.5" fill="none"/></>),
} satisfies Record<string, ReactNode>

export type IconName = keyof typeof paths
export const iconNames = Object.keys(paths) as IconName[]

export function Icon({ name, size, className = '' }: { name: IconName; size?: 'xs' | 'lg'; className?: string }) {
  const cls = ['ic', name === 'logo' && size === 'lg' ? 'logo lg' : name === 'logo' ? 'logo' : '', size === 'xs' ? 'ic-xs' : '', className].filter(Boolean).join(' ')
  return (
    <svg className={cls} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {paths[name]}
    </svg>
  )
}
