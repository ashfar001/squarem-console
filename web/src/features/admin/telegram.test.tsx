import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { Workspace } from '../../contracts';
import { makeWorkspace } from '../../test/fixture';

const state = vi.hoisted(() => ({ workspace: undefined as Workspace | undefined }));
vi.mock('../../api', () => ({
  useData: () => state.workspace,
  actions: { sendTelegramTest: vi.fn() },
  refreshWorkspace: vi.fn(),
  errorText: (error: unknown) => String(error),
}));

import { TelegramPage } from './telegram';

describe('Telegram admin status', () => {
  it('clearly explains the unconfigured state without showing a token value', () => {
    const workspace = makeWorkspace();
    workspace.telegram = {
      configured: false,
      botUsername: '',
      webhookSet: false,
      groupLinked: false,
      outbox: { queued: 0, sent: 0, failed: 0 },
    };
    state.workspace = workspace;
    const html = renderToStaticMarkup(createElement(TelegramPage, { user: workspace.user }));
    expect(html).toContain('The bot is not configured');
    expect(html).toContain('TELEGRAM_BOT_TOKEN');
    expect(html).toContain('Values are never shown here.');
    expect(html).toContain('Webhook set');
    expect(html).not.toContain('123:fake');
  });
});
