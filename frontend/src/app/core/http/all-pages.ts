import { EMPTY, Observable, expand, reduce } from 'rxjs';

/** The most rows the API gives in one page (`PageParams.size`, `le=100`). */
export const PAGE_SIZE = 100;
/** A stop for a runaway list: 5,000 rows. A screen that can hold more needs its own search. */
export const MOST_PAGES = 50;

/**
 * Every page of a list, as one array.
 *
 * The API's lists answer a page at a time, twenty rows unless asked otherwise. A screen that asked once saw
 * its first twenty and nothing told the member there were more: the twenty-first invoice, or the twenty-first
 * document of a matter, was simply not there (found 2 Jan 2027). Screens that show a whole list ask through
 * this: page 1, then the next for as long as a page comes back full.
 */
export function allPages<T>(
  page: (n: number, size: number) => Observable<T[]>,
  size = PAGE_SIZE,
  mostPages = MOST_PAGES,
): Observable<T[]> {
  return page(1, size).pipe(
    expand((batch, i) => (batch.length === size && i + 1 < mostPages ? page(i + 2, size) : EMPTY)),
    reduce((all, batch) => all.concat(batch), [] as T[]),
  );
}
