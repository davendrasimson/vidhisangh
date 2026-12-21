import { Injectable, signal } from '@angular/core';
import { sharedText } from './share-text';

export { sharedText };

/** Something another app shared to VidhiSangh: text (often a link) and photos. */
export interface SharedItem {
  text: string;
  files: File[];
}

/**
 * "Share to VidhiSangh" (owner, 20 Dec 2026). Two doors bring an item here:
 * - the Android app: the share sheet lists VidhiSangh for text, links and photos (ShareInboxPlugin.java);
 * - the iPhone app (1.0.7): the Share Extension leaves the item in the App Group (ShareInboxPlugin.swift);
 * - the installed web app: the manifest's `share_target` opens `/app/dashboard?share=1&text=…` (text and links).
 * The feed takes the item once and opens a new post with it.
 */
@Injectable({ providedIn: 'root' })
export class ShareInboxService {
  private readonly item = signal<SharedItem | null>(null);
  readonly waiting = this.item.asReadonly();

  put(item: SharedItem): void {
    if (item.text.trim() || item.files.length) this.item.set(item);
  }

  /** Hands the item over once. */
  take(): SharedItem | null {
    const it = this.item();
    this.item.set(null);
    return it;
  }
}

interface NativeShare { subject?: string; text?: string; files?: Array<{ mime: string; data: string }> }

function toFile(f: { mime: string; data: string }, n: number): File {
  const bytes = Uint8Array.from(atob(f.data), (c) => c.charCodeAt(0));
  const ext = (f.mime.split('/')[1] || 'jpg').replace('jpeg', 'jpg');
  return new File([bytes], `shared-${n + 1}.${ext}`, { type: f.mime });
}

/**
 * Native app only: listen for shares and send each to the feed. `open` navigates to the feed; it is called
 * after the item is stored so the feed finds it when it starts.
 */
export async function initShareInbox(inbox: ShareInboxService, open: () => void): Promise<void> {
  const { Capacitor, registerPlugin } = await import('@capacitor/core');
  if (!Capacitor.isPluginAvailable('ShareInbox')) return;   // app builds before 1.0.7 (Android ShareInboxPlugin.java, iOS ShareInboxPlugin.swift)
  const plugin = registerPlugin<{
    take(): Promise<NativeShare>;
    addListener(event: 'shareReceived', fn: () => void): Promise<unknown>;
  }>('ShareInbox');
  const collect = async (): Promise<void> => {
    const got = await plugin.take();
    const files = (got.files ?? []).map(toFile);
    const text = sharedText(got.subject, got.text);
    if (!text && !files.length) return;
    inbox.put({ text, files });
    open();
  };
  await plugin.addListener('shareReceived', () => void collect());
  await collect();
}
