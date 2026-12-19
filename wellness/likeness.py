"""RA80, 19 Dec 2026 - what the kilos lifted in a workout weigh as much as.

His ask: "relate this to something tangible in the real world... You lifted
270kg which is approximately the weight of a Siberian Tiger."

The weights are round, typical adult figures - animals vary, so the words
always say "about". The pick: the thing, or a small whole number of the
same thing, whose weight comes closest to the total; one of something is
preferred when it is about as close, because "a polar bear" reads better
than "two giant pandas".
"""
import math

# (kg, one, many) - lightest first. Animals and everyday things - his
# "not only animals... cars, yachts, etc." Round, typical figures.
THINGS = [
    (4, 'a house cat', 'house cats'),
    (7, 'a bowling ball', 'bowling balls'),
    (23, 'a full airline suitcase', 'full airline suitcases'),
    (30, 'a Labrador', 'Labradors'),
    (70, 'a washing machine', 'washing machines'),
    (100, 'a giant panda', 'giant pandas'),
    (160, 'a silverback gorilla', 'silverback gorillas'),
    (190, 'a lion', 'lions'),
    (200, 'a motorbike', 'motorbikes'),
    (250, 'an upright piano', 'upright pianos'),
    (270, 'a Siberian tiger', 'Siberian tigers'),
    (300, 'a vending machine', 'vending machines'),
    (350, 'a Harley-Davidson', 'Harley-Davidsons'),
    (450, 'a polar bear', 'polar bears'),
    (480, 'a grand piano', 'grand pianos'),
    (500, 'a horse', 'horses'),
    (650, 'a dairy cow', 'dairy cows'),
    (800, 'a Formula 1 car', 'Formula 1 cars'),
    (1000, 'a small car', 'small cars'),
    (1100, 'a great white shark', 'great white sharks'),
    (1400, 'a family car', 'family cars'),
    (1500, 'a hippo', 'hippos'),
    (2300, 'a rhino', 'rhinos'),
    (2500, 'a large SUV', 'large SUVs'),
    (3500, 'an ambulance', 'ambulances'),
    (4000, 'an Asian elephant', 'Asian elephants'),
    (5000, 'a 10-metre sailing yacht', '10-metre sailing yachts'),
    (6000, 'an African elephant', 'African elephants'),
    (6500, 'a small private jet', 'small private jets'),
    (8000, 'a T. rex', 'T. rexes'),
    (11000, 'a school bus', 'school buses'),
    (12000, 'a double-decker bus', 'double-decker buses'),
    (15000, 'a fire engine', 'fire engines'),
    (30000, 'a humpback whale', 'humpback whales'),
    (40000, 'a 20-metre motor yacht', '20-metre motor yachts'),
    (41000, 'an empty Boeing 737', 'empty Boeing 737s'),
    (78000, 'the Space Shuttle', 'Space Shuttles'),
    (150000, 'a blue whale', 'blue whales'),
    (225000, 'the Statue of Liberty', 'Statues of Liberty'),
]
_WORDS = {2: 'two', 3: 'three', 4: 'four', 5: 'five'}


def likeness(kg):
    """'about the weight of a Siberian tiger', or '' for nothing lifted."""
    if not kg or kg < 3:
        return ''
    scored = []
    for w, one, many in THINGS:
        for n in range(1, 6):
            miss = abs(math.log(kg / (w * n)))
            if n > 1:
                miss += 0.25           # one of a thing, unless well off
            scored.append((miss, n, one, many))
    scored.sort(key=lambda x: x[0])
    # Several things can fit about as well (a tiger, an upright piano):
    # take one of those by the total itself, so it varies from workout to
    # workout but the same workout always says the same thing.
    singles = [x for x in scored if x[1] == 1]
    if singles[0][0] <= 0.35:          # within about 40%: one thing
        scored = singles
    close = [x for x in scored if x[0] <= scored[0][0] + 0.12]
    best = close[int(kg) % len(close)]
    _, n, one, many = best
    what = one if n == 1 else '%s %s' % (_WORDS[n], many)
    return 'about the weight of %s' % what
