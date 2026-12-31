import { signal } from '@angular/core';

/** Posts asked for at a time, wherever posts are listed. */
export const PAGE_SIZE = 20;

/** The next page added below what is shown. A post that moved between pages meanwhile (someone posted, so
 *  everything shifted down by one) is not shown twice. */
export function mergePage<T extends { id: string }>(shown: readonly T[], next: readonly T[]): T[] {
  const have = new Set(shown.map((p) => p.id));
  const added: T[] = [];
  for (const post of next) {
    if (have.has(post.id)) continue;
    have.add(post.id);
    added.push(post);
  }
  return [...shown, ...added];
}

/**
 * A list of posts that grows as the member nears its end (31 Dec 2026): the home feed, a group's feed, a
 * member's page and My profile. The page says where a page of posts comes from; this keeps the list, knows
 * when it has ended, and drops an answer that arrives after the member has moved on (another view, another
 * member). `<app-more-posts [pager]>` under the cards asks for the next page.
 */
export class PostPager<T extends { id: string }> {
  /** The posts on show; the post card changes them in place (`[(posts)]="pager.posts"`). */
  readonly posts = signal<T[]>([]);
  /** The first page is on its way. */
  readonly loading = signal(false);
  readonly loadingMore = signal(false);
  /** Nothing further to ask for. */
  readonly done = signal(false);

  private readonly source: (page: number, size: number) => Promise<T[]>;
  private readonly size: number;
  private page = 1;
  private run = 0;

  constructor(source: (page: number, size: number) => Promise<T[]>, size = PAGE_SIZE) {
    this.source = source;
    this.size = size;
  }

  /** From the first page again. With `clear` the old list goes at once (another view of the same place). */
  async load(clear = false): Promise<void> {
    const run = ++this.run;
    if (clear) this.posts.set([]);
    this.page = 1;
    this.loading.set(true);
    this.loadingMore.set(false);
    this.done.set(false);
    try {
      const first = await this.source(1, this.size);
      if (run !== this.run) return;   // asked again meanwhile
      this.posts.set(first);
      this.done.set(first.length < this.size);
    } catch {
      /* the page has said so (the interceptor's toast) */
    } finally {
      if (run === this.run) this.loading.set(false);   // a later ask is still loading
    }
  }

  /** The next page, added below. */
  async more(): Promise<void> {
    if (this.loading() || this.loadingMore() || this.done()) return;
    const run = this.run;
    this.loadingMore.set(true);
    try {
      const next = await this.source(this.page + 1, this.size);
      if (run !== this.run) return;
      this.page += 1;
      this.posts.update((shown) => mergePage(shown, next));
      this.done.set(next.length < this.size);
    } catch {
      if (run === this.run) this.done.set(true);   // do not ask again and again on a failing connection
    } finally {
      if (run === this.run) this.loadingMore.set(false);
    }
  }
}
