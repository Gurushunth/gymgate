from datetime import date, datetime, timedelta, timezone

from app.services.stats import best_streak, compute_stats, current_streak

MON_SAT = {0, 1, 2, 3, 4, 5}
# 2026-12-14 is a Monday; 2026-12-13 a Sunday.
MON, TUE, WED = date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16)
SAT = date(2026, 12, 12)


def days(*ds):
    return set(ds)


def test_sunday_does_not_break_streak():
    attended = days(date(2026, 12, 10), date(2026, 12, 11), SAT, MON)
    assert current_streak(attended, MON, MON_SAT) == 4


def test_unfinished_today_keeps_yesterdays_streak():
    attended = days(SAT, MON)
    assert current_streak(attended, TUE, MON_SAT) == 2  # not attended Tuesday yet
    assert current_streak(attended | {TUE}, TUE, MON_SAT) == 3


def test_missed_working_day_breaks_streak():
    attended = days(date(2026, 12, 10), SAT, MON)  # missed Friday 11th
    assert current_streak(attended, MON, MON_SAT) == 2
    assert best_streak(attended, MON, MON_SAT) == 2


def test_best_streak_over_history():
    run = {date(2026, 11, 2) + timedelta(days=i) for i in range(6)}  # Mon-Sat full week
    attended = run | {date(2026, 11, 16)}
    assert best_streak(attended, WED, MON_SAT) == 6
    assert current_streak(attended, WED, MON_SAT) == 0


def test_compute_stats_monthly_numbers():
    ist = timezone(timedelta(hours=5, minutes=30))

    def v(d, h=7, mins=60):
        ci = datetime(d.year, d.month, d.day, h, tzinfo=ist).astimezone(timezone.utc)
        return ci, ci + timedelta(minutes=mins)

    visits = [v(date(2026, 12, 1)), v(date(2026, 12, 2), mins=90), v(date(2026, 12, 14)), v(date(2026, 11, 28))]
    s = compute_stats(
        visits,
        to_local_date=lambda dt: dt.astimezone(ist).date(),
        today=TUE,
        working_days=MON_SAT,
        joined_on=date(2026, 6, 1),
    )
    assert s.total_visits == 4
    assert s.visits_this_month == 3
    # Working days Dec 1-14 = 12 (two Sundays off); attended 3 -> missed 9
    assert s.missed_working_days_this_month == 9
    assert s.current_streak == 1
    assert s.avg_session_minutes == 67.5
