from collections import Counter, defaultdict
from datetime import date

from .clean import Observation
from .models import Board, Leader
from .plan import WEEK
from .resolve import Cache

LIMIT = 1000
HISTORY = 4
type History = dict[date, Board]


def rank(start: date, observations: list[Observation]) -> list[Leader]:
    groups: dict[str, list[Observation]] = defaultdict(list)
    for obs in observations:
        if not obs.excluded:
            groups[obs.title_key].append(obs)

    def order(title: str) -> tuple[int, int, int, float, str]:
        rows = groups[title]
        ranks = [r.rank_published for r in rows]
        return (
            -sum(r.views for r in rows),
            -len(rows),
            min(ranks),
            round(sum(ranks) / len(rows), 2),
            title,
        )

    result = []
    for i, title in enumerate(sorted(groups, key=order)[:LIMIT], 1):
        views, count, best, avg, _ = order(title)
        result.append(
            Leader(
                article_id=title,
                canonical_title=title,
                week_start=start,
                rank=i,
                observed_views=-views,
                observed_days=-count,
                best_daily_rank=best,
                avg_daily_rank=avg,
            )
        )
    return result


def movement(rows: list[Leader], history: History, cache: Cache) -> list[Leader]:  # noqa: PLR0912 - movement decision table
    if not rows:
        return []
    start = rows[0].week_start
    earlier = {d: b for d, b in history.items() if d < start}
    # A page ID wins over title matching. Keep the best rank when two titles share an ID.
    by_id = {
        d: {r.page_id: r for r in reversed(b.records) if r.page_id} for d, b in earlier.items()
    }
    by_title = {d: {r.article_id: r for r in b.records} for d, b in earlier.items()}
    ids = Counter(cache[r.article_id][0] for r in rows if r.article_id in cache)
    result = []
    for original in rows:
        row = original.model_copy(deep=True)
        result.append(row)
        if row.article_id in cache:
            row.page_id, row.canonical_title = cache[row.article_id]
            row.resolution_status = "resolved"
            if ids[row.page_id] > 1:
                row.flags.append("shared_page")
        else:
            row.flags.append("unresolved")
        if row.observed_days == 1:
            row.flags.append("single_day")
        seen: dict[date, int] = {}
        for d in earlier:
            hit = by_id[d].get(row.page_id) if row.page_id else None
            if hit is None:
                hit = by_title[d].get(row.article_id)
                if hit and hit.page_id and row.page_id:
                    continue
            if hit:
                seen[d] = hit.rank
        previous = start - WEEK
        if previous not in earlier:
            row.flags.append("previous_week_unavailable")
        elif previous in seen:
            row.previous_rank = seen[previous]
            row.rank_delta = row.previous_rank - row.rank
            row.movement = (
                "rising" if row.rank_delta > 0 else "falling" if row.rank_delta < 0 else "steady"
            )
        elif seen:
            row.movement = "returning"
        elif len(earlier) >= HISTORY:
            row.movement = "new"
        while previous in seen:
            row.streak_weeks += 1
            previous -= WEEK
        row.streak_censored = previous not in earlier
    return result
