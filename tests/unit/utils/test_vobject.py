from __future__ import annotations

from textwrap import dedent

import hypothesis.strategies as st
import pytest
from hypothesis import assume
from hypothesis import given
from hypothesis.stateful import Bundle
from hypothesis.stateful import RuleBasedStateMachine
from hypothesis.stateful import rule

from tests import BARE_EVENT_TEMPLATE
from tests import EVENT_TEMPLATE
from tests import EVENT_WITH_TIMEZONE_TEMPLATE
from tests import VCARD_TEMPLATE
from tests import normalize_item
from tests import uid_strategy
from vdirsyncer import vobject

_simple_split = [
    VCARD_TEMPLATE.format(r=123, uid=123),
    VCARD_TEMPLATE.format(r=345, uid=345),
    VCARD_TEMPLATE.format(r=678, uid=678),
]

_simple_joined = "\r\n".join(
    ["BEGIN:VADDRESSBOOK", *_simple_split, "END:VADDRESSBOOK\r\n"]
)


def test_split_collection_simple(benchmark):
    given = benchmark(lambda: list(vobject.split_collection(_simple_joined)))

    assert [normalize_item(item) for item in given] == [
        normalize_item(item) for item in _simple_split
    ]

    assert [x.splitlines() for x in given] == [x.splitlines() for x in _simple_split]


def test_split_collection_multiple_wrappers(benchmark):
    joined = "\r\n".join(
        "BEGIN:VADDRESSBOOK\r\n" + x + "\r\nEND:VADDRESSBOOK\r\n" for x in _simple_split
    )
    given = benchmark(lambda: list(vobject.split_collection(joined)))

    assert [normalize_item(item) for item in given] == [
        normalize_item(item) for item in _simple_split
    ]

    assert [x.splitlines() for x in given] == [x.splitlines() for x in _simple_split]


def test_join_collection_simple(benchmark):
    given = benchmark(lambda: vobject.join_collection(_simple_split))
    assert normalize_item(given) == normalize_item(_simple_joined)
    assert given.splitlines() == _simple_joined.splitlines()


def test_join_collection_vevents(benchmark):
    actual = benchmark(
        lambda: vobject.join_collection(
            [
                dedent(
                    """
            BEGIN:VCALENDAR
            VERSION:2.0
            PRODID:HUEHUE
            BEGIN:VTIMEZONE
            VALUE:The Timezone
            END:VTIMEZONE
            BEGIN:VEVENT
            VALUE:Event {}
            END:VEVENT
            END:VCALENDAR
         """
                ).format(i)
                for i in range(3)
            ]
        )
    )

    expected = dedent(
        """
        BEGIN:VCALENDAR
        VERSION:2.0
        PRODID:HUEHUE
        BEGIN:VTIMEZONE
        VALUE:The Timezone
        END:VTIMEZONE
        BEGIN:VEVENT
        VALUE:Event 0
        END:VEVENT
        BEGIN:VEVENT
        VALUE:Event 1
        END:VEVENT
        BEGIN:VEVENT
        VALUE:Event 2
        END:VEVENT
        END:VCALENDAR
    """
    ).lstrip()

    assert actual.splitlines() == expected.splitlines()


def test_split_collection_timezones():
    items = [
        BARE_EVENT_TEMPLATE.format(r=123, uid=123),
        BARE_EVENT_TEMPLATE.format(r=345, uid=345),
    ]

    timezone = (
        "BEGIN:VTIMEZONE\r\n"
        "TZID:/mozilla.org/20070129_1/Asia/Tokyo\r\n"
        "X-LIC-LOCATION:Asia/Tokyo\r\n"
        "BEGIN:STANDARD\r\n"
        "TZOFFSETFROM:+0900\r\n"
        "TZOFFSETTO:+0900\r\n"
        "TZNAME:JST\r\n"
        "DTSTART:19700101T000000\r\n"
        "END:STANDARD\r\n"
        "END:VTIMEZONE"
    )

    full = "\r\n".join(["BEGIN:VCALENDAR", *items, timezone, "END:VCALENDAR"])

    given = {normalize_item(item) for item in vobject.split_collection(full)}
    expected = {
        normalize_item(f"BEGIN:VCALENDAR\r\n{item}\r\n{timezone}\r\nEND:VCALENDAR")
        for item in items
    }

    assert given == expected


def test_split_contacts():
    bare = "\r\n".join([VCARD_TEMPLATE.format(r=x, uid=x) for x in range(4)])
    with_wrapper = "BEGIN:VADDRESSBOOK\r\n" + bare + "\nEND:VADDRESSBOOK\r\n"

    for _ in (bare, with_wrapper):
        split = list(vobject.split_collection(bare))
        assert len(split) == 4
        assert vobject.join_collection(split).splitlines() == with_wrapper.splitlines()


def test_hash_item():
    a = EVENT_TEMPLATE.format(r=1, uid=1)
    b = "\n".join(line for line in a.splitlines() if "PRODID" not in line)
    assert vobject.hash_item(a) == vobject.hash_item(b)


def test_multiline_uid(benchmark):
    a = "BEGIN:FOO\r\nUID:123456789abcd\r\n efgh\r\nEND:FOO\r\n"
    assert benchmark(lambda: vobject.Item(a).uid) == "123456789abcdefgh"


complex_uid_item = dedent(
    """
    BEGIN:VCALENDAR
    BEGIN:VTIMEZONE
    TZID:Europe/Rome
    X-LIC-LOCATION:Europe/Rome
    BEGIN:DAYLIGHT
    TZOFFSETFROM:+0100
    TZOFFSETTO:+0200
    TZNAME:CEST
    DTSTART:19700329T020000
    RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3
    END:DAYLIGHT
    BEGIN:STANDARD
    TZOFFSETFROM:+0200
    TZOFFSETTO:+0100
    TZNAME:CET
    DTSTART:19701025T030000
    RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10
    END:STANDARD
    END:VTIMEZONE
    BEGIN:VEVENT
    DTSTART:20140124T133000Z
    DTEND:20140124T143000Z
    DTSTAMP:20140612T090652Z
    UID:040000008200E00074C5B7101A82E0080000000050AAABEEF50DCF
     001000000062548482FA830A46B9EA62114AC9F0EF
    CREATED:20140110T102231Z
    DESCRIPTION:Test.
    LAST-MODIFIED:20140123T095221Z
    LOCATION:25.12.01.51
    SEQUENCE:0
    STATUS:CONFIRMED
    SUMMARY:Präsentation
    TRANSP:OPAQUE
    END:VEVENT
    END:VCALENDAR
    """
).strip()


def test_multiline_uid_complex(benchmark):
    assert benchmark(lambda: vobject.Item(complex_uid_item).uid) == (
        "040000008200E00074C5B7101A82E008000000005"
        "0AAABEEF50DCF001000000062548482FA830A46B9"
        "EA62114AC9F0EF"
    )


def test_replace_multiline_uid(benchmark):
    def inner():
        return vobject.Item(complex_uid_item).with_uid("a").uid

    assert benchmark(inner) == "a"


@pytest.mark.parametrize(
    "template", [EVENT_TEMPLATE, EVENT_WITH_TIMEZONE_TEMPLATE, VCARD_TEMPLATE]
)
@given(uid=st.one_of(st.none(), uid_strategy))
def test_replace_uid(template, uid):
    item = vobject.Item(template.format(r=123, uid=123)).with_uid(uid)
    assert item.uid == uid
    if uid:
        assert item.raw.count(f"\nUID:{uid}") == 1
    else:
        assert "\nUID:" not in item.raw


def test_broken_item():
    with pytest.raises(ValueError) as excinfo:
        vobject._Component.parse("END:FOO")

    assert "Parsing error at line 1" in str(excinfo.value)

    item = vobject.Item("END:FOO")
    assert item.parsed is None


def test_mismatched_end():
    with pytest.raises(ValueError) as excinfo:
        vobject._Component.parse(
            [
                "BEGIN:FOO",
                "END:BAR",
            ]
        )

    assert "Got END:BAR, expected END:FOO at line 2" in str(excinfo.value)


def test_missing_end():
    with pytest.raises(ValueError) as excinfo:
        vobject._Component.parse(
            [
                "BEGIN:FOO",
                "BEGIN:BAR",
                "END:BAR",
            ]
        )

    assert "Missing END for component(s): FOO" in str(excinfo.value)


def test_multiple_items():
    with pytest.raises(ValueError) as excinfo:
        vobject._Component.parse(
            [
                "BEGIN:FOO",
                "END:FOO",
                "BEGIN:FOO",
                "END:FOO",
            ]
        )

    assert "Found 2 components, expected one" in str(excinfo.value)

    c1, c2 = vobject._Component.parse(
        [
            "BEGIN:FOO",
            "END:FOO",
            "BEGIN:FOO",
            "END:FOO",
        ],
        multiple=True,
    )
    assert c1.name == c2.name == "FOO"


def test_input_types():
    lines = ["BEGIN:FOO", "FOO:BAR", "END:FOO"]

    for x in (lines, "\r\n".join(lines), "\r\n".join(lines).encode("ascii")):
        c = vobject._Component.parse(x)
        assert c.name == "FOO"
        assert c.props == ["FOO:BAR"]
        assert not c.subcomponents


value_strategy = st.text(
    st.characters(
        exclude_categories=("Zs", "Zl", "Zp", "Cc", "Cs"), exclude_characters=":="
    ),
    min_size=1,
).filter(lambda x: x.strip() == x)


def _is_valid_prop_key(key: str) -> bool:
    """Excluse keys that look like a component boundary."""
    return key not in ("BEGIN", "END") and not key.startswith(("BEGIN:", "END:"))


prop_key_strategy = uid_strategy.filter(_is_valid_prop_key)


class VobjectMachine(RuleBasedStateMachine):
    Unparsed = Bundle("unparsed")
    Parsed = Bundle("parsed")

    @rule(target=Unparsed, joined=st.booleans(), encoded=st.booleans())
    def get_unparsed_lines(self, joined, encoded):
        rv = ["BEGIN:FOO", "FOO:YES", "END:FOO"]
        if joined:
            rv = "\r\n".join(rv)
            if encoded:
                rv = rv.encode("utf-8")
        elif encoded:
            assume(False)
        return rv

    @rule(unparsed=Unparsed, target=Parsed)
    def parse(self, unparsed):
        return vobject._Component.parse(unparsed)

    @rule(parsed=Parsed, target=Unparsed)
    def serialize(self, parsed):
        return list(parsed.dump_lines())

    @rule(c=Parsed, key=prop_key_strategy, value=uid_strategy)
    def add_prop(self, c, key, value):
        c[key] = value
        assert c[key] == value
        assert key in c
        assert c.get(key) == value
        dump = "\r\n".join(c.dump_lines())
        assert key in dump
        assert value in dump

    @rule(
        c=Parsed,
        key=prop_key_strategy,
        value=uid_strategy,
        params=st.lists(st.tuples(value_strategy, value_strategy)),
    )
    def add_prop_raw(self, c, key, value, params):
        params_str = ",".join(k + "=" + v for k, v in params)
        c.props.insert(0, f"{key};{params_str}:{value}")
        assert c[key] == value
        assert key in c
        assert c.get(key) == value

    @rule(c=Parsed, sub_c=Parsed)
    def add_component(self, c, sub_c):
        assume(sub_c is not c and sub_c not in c)
        c.subcomponents.append(sub_c)
        assert "\r\n".join(sub_c.dump_lines()) in "\r\n".join(c.dump_lines())

    @rule(c=Parsed)
    def sanity_check(self, c):
        c1 = vobject._Component.parse(c.dump_lines())
        assert c1 == c


TestVobjectMachine = VobjectMachine.TestCase


def test_dupe_consecutive_keys():
    state = VobjectMachine()
    unparsed_0 = state.get_unparsed_lines(encoded=False, joined=False)
    parsed_0 = state.parse(unparsed=unparsed_0)
    state.add_prop_raw(c=parsed_0, key="0", params=[], value="0")
    state.add_prop_raw(c=parsed_0, key="0", params=[], value="0")
    state.add_prop(c=parsed_0, key="0", value="1")
    state.teardown()


def test_component_contains():
    item = vobject._Component.parse(["BEGIN:FOO", "FOO:YES", "END:FOO"])

    assert "FOO" in item
    assert "BAZ" not in item

    with pytest.raises(ValueError):
        42 in item  # noqa: B015, this check raises.


def test_class_removed_only():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "CLASS:PRIVATE",
            "SUMMARY:Test",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "CLASS:" not in cleaned
    assert "SUMMARY:Test" in cleaned


def test_method_removed_only():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "METHOD:PUBLISH",
            "SUMMARY:Test",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "METHOD:" not in cleaned
    assert "SUMMARY:Test" in cleaned


def test_split_collection_removes_method_from_vcalendar_wrapper():
    # VCALENDAR wrapper contains METHOD which should be stripped when splitting
    vcal = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "METHOD:PUBLISH",
            "BEGIN:VEVENT",
            "UID:abc",
            "DTSTART:20250101T090000Z",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )

    parts = list(vobject.split_collection(vcal))
    assert len(parts) == 1
    # METHOD must be removed at wrapper level in each split part
    assert "\nMETHOD:" not in parts[0]
    # VERSION should still be present
    assert "\nVERSION:2.0" in parts[0]


def test_normalize_item_ignores_dtstamp_and_uid():
    # Items differing only by DTSTAMP or UID should normalize equal
    a = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "BEGIN:VEVENT",
            "UID:AAA",
            "DTSTAMP:20240101T000000Z",
            "SUMMARY:S",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    b = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "BEGIN:VEVENT",
            "UID:BBB",
            "DTSTAMP:20250101T000000Z",
            "SUMMARY:S",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )

    assert normalize_item(a) == normalize_item(b)


def test_rrule_count_zero_removed_simple():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "DTSTART:20250101T090000Z",
            "RRULE:FREQ=DAILY;COUNT=0",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "COUNT=0" not in cleaned
    assert "RRULE:FREQ=DAILY" in cleaned


def test_rrule_count_zero_removed_in_middle():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "RRULE:FREQ=WEEKLY;COUNT=0;BYDAY=TU,TH",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "COUNT=0" not in cleaned
    assert "RRULE:FREQ=WEEKLY;BYDAY=TU,TH" in cleaned


def test_rrule_count_zero_multiple_zeroes_removed():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "RRULE:FREQ=MONTHLY;COUNT=000;BYMONTHDAY=1",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "COUNT=0" not in cleaned
    assert "RRULE:FREQ=MONTHLY;BYMONTHDAY=1" in cleaned


def test_rrule_unaffected_when_count_nonzero():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "RRULE:FREQ=DAILY;COUNT=10",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "RRULE:FREQ=DAILY;COUNT=10" in cleaned


def test_duplicate_dtstamp_deduplicated():
    # SOGo appends DTSTAMP instead of replacing it, producing multiple occurrences
    # which violates RFC 5545. Only the last one should survive.
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "DTSTAMP:20240101T000000Z",
            "DTSTAMP:20240601T000000Z",
            "DTSTAMP:20260617T161205Z",
            "SUMMARY:Test",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert cleaned.count("DTSTAMP:") == 1
    assert "DTSTAMP:20260617T161205Z" in cleaned
    assert "SUMMARY:Test" in cleaned


def test_single_dtstamp_preserved():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "DTSTAMP:20240101T000000Z",
            "SUMMARY:Test",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "DTSTAMP:20240101T000000Z" in cleaned
    assert "SUMMARY:Test" in cleaned


def test_organizer_invalid_params_stripped():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "ORGANIZER;CN=Max;PARTSTAT=NEEDS-ACTION;CUTYPE=INDIVIDUAL:mailto:max@example.com",
            "SUMMARY:Test",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "PARTSTAT" not in cleaned
    assert "CUTYPE" not in cleaned
    assert "ORGANIZER;CN=Max:mailto:max@example.com" in cleaned
    assert "SUMMARY:Test" in cleaned


def test_organizer_without_invalid_params_unchanged():
    raw = "\n".join(
        [
            "BEGIN:VEVENT",
            "ORGANIZER;CN=Max:mailto:max@example.com",
            "SUMMARY:Test",
            "END:VEVENT",
        ]
    )
    cleaned = vobject.Item(raw).cleaned
    assert "ORGANIZER;CN=Max:mailto:max@example.com" in cleaned
    assert "SUMMARY:Test" in cleaned
