"""Historical announcement ledger. See BANKING.md for date evidence and cutoff choices."""

# Entries are (first decision GW, fixture ID, new gameweek or 0 while unassigned).
CHANGES = {
    '2025-26': (
        (25, 310, 26), (25, 307, 0),
        (32, 332, 33), (32, 333, 33), (32, 334, 33),
        (35, 307, 36),
    ),
    '2024-25': (
        (15, 144, 0), (23, 144, 24),
        (25, 282, 25), (25, 289, 0), (26, 289, 32),
        (30, 331, 0), (30, 336, 0), (30, 338, 0),
        (31, 331, 33), (31, 336, 33), (31, 338, 34),
    ),
}


def known_weeks(fixtures, season, deadline, schedule):
    week = fixtures.orig.copy()
    for first, fixture, new in CHANGES[season]:
        if first <= deadline and (schedule == 'confirmed' or
                                  (season == '2025-26' and new == 33)):
            week.loc[fixtures.id == fixture] = new
    return week
