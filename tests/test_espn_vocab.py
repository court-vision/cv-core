"""
ESPN's vocabulary, as both services read it.

Before v0.3 each service kept its own copy, and the copies had drifted: the
backend's team insights left INJURY_RESERVE out of its out statuses while the
lineup planner and both data-platform maps counted it as out. These tests pin
the sets against each other so one copy can't quietly disagree again.
"""

import pytest

from cv_core.espn_vocab import (
    ACTIVE_SLOT_IDS,
    BENCH_SLOT_ID,
    ESPN_INJURY_STATUSES,
    ESPN_SCORING_TYPES,
    ESPN_SITE_ABBREVS,
    IR_SLOT_ID,
    IR_STATUSES,
    MAY_SIT_STATUSES,
    OUT_STATUSES,
    POSITION_MAP,
    PRO_TEAM_MAP,
    REPORT_TO_ESPN_STATUS,
    TEAM_ABBREV_CORRECTIONS,
    UTIL_SLOT_ID,
    espn_scoring_format,
    find_espn_team,
    first_values,
    json_parsing,
    normalize_nba_abbrev,
    normalize_swid,
    report_status,
)

# The 30 abbreviations seeded into nba.teams by both repos.
CANONICAL = {
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
}


@pytest.mark.unit
class TestTheSlots:
    def test_the_named_slots_are_where_position_map_puts_them(self):
        assert POSITION_MAP[UTIL_SLOT_ID] == "UT"
        assert POSITION_MAP[BENCH_SLOT_ID] == "BE"
        assert POSITION_MAP[IR_SLOT_ID] == "IR"

    def test_the_active_slots_are_pg_through_ut(self):
        assert ACTIVE_SLOT_IDS == frozenset(range(12))
        assert BENCH_SLOT_ID not in ACTIVE_SLOT_IDS and IR_SLOT_ID not in ACTIVE_SLOT_IDS

    def test_position_map_reads_both_ways(self):
        for slot_id in range(16):
            name = POSITION_MAP[slot_id]
            if name:   # 14 has no name, so no way back
                assert POSITION_MAP[name] == slot_id


@pytest.mark.unit
class TestTheTeams:
    def test_every_pro_team_normalizes_to_an_nba_tricode(self):
        teams = {normalize_nba_abbrev(code) for pro_id, code in PRO_TEAM_MAP.items() if pro_id != 0}
        assert teams == CANONICAL

    def test_espn_fantasy_spellings_become_tricodes(self):
        assert normalize_nba_abbrev("PHL") == "PHI"
        assert normalize_nba_abbrev("PHO") == "PHX"

    @pytest.mark.parametrize("site, tricode", sorted(ESPN_SITE_ABBREVS.items()))
    def test_espn_site_short_forms_become_tricodes(self, site, tricode):
        assert normalize_nba_abbrev(site) == tricode
        assert tricode in CANONICAL

    def test_tricodes_are_fixed_points(self):
        for code in CANONICAL:
            assert normalize_nba_abbrev(code) == code

    def test_no_fix_maps_onto_another_fix(self):
        fixes = {**TEAM_ABBREV_CORRECTIONS, **ESPN_SITE_ABBREVS}
        assert not set(fixes) & CANONICAL
        assert set(fixes.values()) <= CANONICAL

    def test_none_passes_through(self):
        assert normalize_nba_abbrev(None) is None


@pytest.mark.unit
class TestTheInjuryStatuses:
    def test_injury_reserve_is_out_and_opens_ir(self):
        assert "INJURY_RESERVE" in OUT_STATUSES
        assert "INJURY_RESERVE" in IR_STATUSES

    def test_a_suspension_is_out_but_never_opens_ir(self):
        assert "SUSPENSION" in OUT_STATUSES
        assert "SUSPENSION" not in IR_STATUSES

    def test_may_sit_and_out_never_overlap(self):
        assert not MAY_SIT_STATUSES & OUT_STATUSES

    def test_the_tier_map_agrees_with_the_sets(self):
        for status, tier in ESPN_INJURY_STATUSES.items():
            if tier == "out":
                assert status in OUT_STATUSES, status
            elif tier in ("doubtful", "questionable", "day_to_day"):
                assert status in MAY_SIT_STATUSES, status
            else:
                assert status not in OUT_STATUSES | MAY_SIT_STATUSES, status

    @pytest.mark.parametrize("raw, expected", [
        ("Out", "OUT"),
        ("Doubtful", "DOUBTFUL"),
        ("Questionable", "QUESTIONABLE"),
        ("Day-To-Day", "DAY_TO_DAY"),
        ("  out ", "OUT"),
        ("Probable", None),                  # plays: no flag
        ("Available", None),
        ("Suspended", "SUSPENDED"),          # one the map doesn't name keeps its own word
        ("Not With Team", "NOT_WITH_TEAM"),
        (None, None),
        ("", None),
        ("   ", None),
    ])
    def test_a_report_status_in_espns_words(self, raw, expected):
        assert report_status(raw) == expected

    def test_a_flagged_report_status_is_one_the_lineup_code_reads(self):
        for flag in filter(None, REPORT_TO_ESPN_STATUS.values()):
            assert flag in OUT_STATUSES | MAY_SIT_STATUSES, flag


@pytest.mark.unit
class TestTheScoringTypes:
    @pytest.mark.parametrize("raw, expected", [
        ("H2H_POINTS", "points"),
        ("TOTAL_SEASON_POINTS", "points"),
        ("H2H_CATEGORY", "categories"),
        ("H2H_MOST_CATEGORIES", "categories"),
        ("ROTO", "roto"),
        ("SOMETHING_NEW", "points"),
        (None, "points"),
        ("", "points"),
    ])
    def test_format(self, raw, expected):
        assert espn_scoring_format(raw) == expected

    def test_only_category_leagues_carry_a_win_mode(self):
        for raw, (fmt, win_mode) in ESPN_SCORING_TYPES.items():
            assert (win_mode is not None) == (fmt == "categories"), raw


@pytest.mark.unit
class TestTheJsonWalkers:
    @pytest.mark.parametrize("data", [
        {"a": {"x": 1}, "x": 2},                            # depth first: the nested match wins
        {"x": 2, "a": {"x": 1}},                            # unless the shallow one comes first
        {"a": [{"b": 1}, {"x": 3}], "x": 4},                # through a list of dicts
        {"a": [[{"x": 5}]], "x": 6},                        # and a list of lists
        {"x": [1, 2], "a": {"x": 7}},                       # a list of scalars is a value
        {"a": {"y": None}, "y": 9},                         # None is a value too
        [{"x": 10}, {"x": 11}],                             # a list at the top
        {"a": {"b": {}}},                                   # no match at all
    ])
    def test_first_values_answers_what_json_parsing_answers(self, data):
        found = first_values(data, ("x", "y", "z"))
        for key in ("x", "y", "z"):
            assert found.get(key, []) == json_parsing(data, key), key

    def test_a_key_with_no_match_is_left_out(self):
        assert first_values({"a": 1}, ("b",)) == {}


SWID = "{AAAAAAAA-1111-2222-3333-444444444444}"
LEAGUE_TEAMS = [
    {"id": 3, "name": "Someone Else", "owners": ["{BBBBBBBB-1111-2222-3333-444444444444}"]},
    {"id": 7, "name": "New Name", "owners": [SWID]},
]


@pytest.mark.unit
class TestWhoseTeam:
    """A team renamed on ESPN is still the user's team."""

    @pytest.mark.parametrize("raw", [SWID, SWID.strip("{}"), SWID.lower(), f"  {SWID.lower()} "])
    def test_every_spelling_of_a_swid_is_one_string(self, raw):
        assert normalize_swid(raw) == SWID

    @pytest.mark.parametrize("raw", [None, "", "  ", "{}"])
    def test_no_swid_stays_empty(self, raw):
        assert normalize_swid(raw) == ""

    def test_finds_by_id_before_name(self):
        assert find_espn_team(LEAGUE_TEAMS, team_name="Someone Else", espn_team_id=7)["id"] == 7

    def test_an_id_the_league_lacks_falls_back_to_the_name(self):
        assert find_espn_team(LEAGUE_TEAMS, team_name="New Name", espn_team_id=99)["id"] == 7

    def test_finds_by_name(self):
        assert find_espn_team(LEAGUE_TEAMS, team_name="  New Name ")["id"] == 7

    def test_a_renamed_team_is_found_by_its_owner(self):
        swid = SWID.strip("{}").lower()  # any spelling of the cookie
        assert find_espn_team(LEAGUE_TEAMS, team_name="Old Name", swid=swid)["id"] == 7

    def test_an_owner_of_two_teams_is_not_a_match(self):
        teams = LEAGUE_TEAMS + [{"id": 9, "name": "Second Team", "owners": [SWID]}]
        assert find_espn_team(teams, team_name="Old Name", swid=SWID) is None

    def test_no_match_without_a_swid(self):
        assert find_espn_team(LEAGUE_TEAMS, team_name="Old Name") is None
        assert find_espn_team(None, team_name="Old Name", swid=SWID) is None
