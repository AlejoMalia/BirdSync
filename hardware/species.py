"""Single source for the species the house can adapt to.

`python3 hardware/generate.py` turns this into the firmware table and the
species pages (EN/ES). Weights and durations are reference values: those listed
in `checked` were compared with BTO BirdFacts (British populations); the rest are
approximate and should be adjusted to your region. Season months are for the
northern hemisphere.
"""

# weight in g (mean, spread used for matching), smallest entrance in mm,
# season (first, last month), incubation and nestling days, heat and cold alerts in °C
SPECIES = [
    dict(code="blue_tit", latin="Cyanistes caeruleus", en="Blue tit", es="Herrerillo común",
         mean=10.9, sd=1.0, hole=28, season=(3, 7), incubation=(12, 16), nestling=(18, 22),
         hot=34, cold=8, in_model=True, checked=("weight", "incubation")),
    dict(code="coal_tit", latin="Periparus ater", en="Coal tit", es="Carbonero garrapinos",
         mean=9.1, sd=1.0, hole=28, season=(3, 7), incubation=(14, 16), nestling=(17, 21),
         hot=34, cold=8, in_model=True, checked=("incubation",)),
    dict(code="crested_tit", latin="Lophophanes cristatus", en="Crested tit",
         es="Herrerillo capuchino", mean=11.5, sd=1.0, hole=28, season=(3, 7),
         incubation=(13, 18), nestling=(18, 22), hot=34, cold=8, in_model=False,
         checked=("weight",)),
    dict(code="great_tit", latin="Parus major", en="Great tit", es="Carbonero común",
         mean=18.6, sd=1.4, hole=28, season=(3, 7), incubation=(12, 15), nestling=(18, 22),
         hot=34, cold=8, in_model=True, checked=("weight",)),
    dict(code="pied_flycatcher", latin="Ficedula hypoleuca", en="Pied flycatcher",
         es="Papamoscas cerrojillo", mean=12.5, sd=1.4, hole=28, season=(4, 7),
         incubation=(12, 15), nestling=(14, 18), hot=34, cold=9, in_model=True, checked=()),
    dict(code="tree_sparrow", latin="Passer montanus", en="Tree sparrow", es="Gorrión molinero",
         mean=21.5, sd=1.8, hole=28, season=(4, 8), incubation=(11, 14), nestling=(14, 19),
         hot=35, cold=9, in_model=True, checked=("weight",)),
    dict(code="nuthatch", latin="Sitta europaea", en="Nuthatch", es="Trepador azul",
         mean=22.1, sd=1.4, hole=32, season=(3, 7), incubation=(14, 18), nestling=(22, 26),
         hot=34, cold=8, in_model=True, checked=("weight", "incubation")),
    dict(code="house_sparrow", latin="Passer domesticus", en="House sparrow",
         es="Gorrión común", mean=28.0, sd=2.8, hole=32, season=(3, 8), incubation=(11, 14),
         nestling=(14, 17), hot=36, cold=9, in_model=True,
         checked=("incubation", "nestling")),
]

# what the self-regulation does in each phase (documented in the species pages)
PHASES = ["unknown", "empty", "roosting", "prospecting", "incubation", "nestlings", "fledged"]


def check():
    codes = [s["code"] for s in SPECIES]
    assert len(codes) == len(set(codes)), "species listed twice"
    assert len(codes) <= 12, "the firmware keeps room for 12 species"
    for s in SPECIES:
        assert s["hole"] in (28, 32, 35), s["code"]
        assert 5 < s["mean"] < 40 and s["sd"] > 0
        for key in ("incubation", "nestling"):
            assert s[key][0] <= s[key][1]
        assert 1 <= s["season"][0] <= s["season"][1] <= 12


check()
