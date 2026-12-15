#!/usr/bin/env python3
"""Stamp office-holders onto the member directories and recount "never asked".

Ministers answer questions in Parliament; they do not ask them. The Speaker and
the Deputy Chairman preside. Showing any of them with a red "0 questions asked"
is true and misleading (14 Dec 2026 review: the Road Transport minister, who
answers most of this database, had a "never asked" share card).

This step reads data/office_holders.json (hand-maintained from the Cabinet
Secretariat's Council of Ministers list) and, on data/enrich.json:

  - sets  o  (role code) and  ot  (role as shown on the card) on each matching
    mpDir / rsDir entry, and clears both from everyone else, so a member who
    leaves office goes back to being counted on the next run; rt=1 is carried
    over for the Road Transport and Highways ministers (their letter differs);
  - recounts the never-asked figures WITHOUT office-holders:
        neverTotal, states[*].never   (Lok Sabha)
        rsNeverTotal                  (Rajya Sabha)
  - writes officeLS / officeRS (how many sitting members hold office).

Run it after build_enrich.py on every refresh: build_enrich moves the never
counts by one when a member asks a first question, and this recount is what
keeps the three places the figure renders (headline, seat chart, state cards)
equal. It is idempotent.

Joins: Lok Sabha on (state, constituency), one member per seat. Rajya Sabha on
the sansad member number carried in img='rs/P<mpsno>.jpg'. A listed
office-holder who is no longer in the directory (left the House) is reported
and skipped, never guessed at; this script does not fail the daily run for it.
The monthly verify_roster.py compares the Rajya Sabha entries with sansad's own
currentMinister flag and the list date with the Cabinet Secretariat page.

  python3 pipeline/apply_offices.py            # write
  python3 pipeline/apply_offices.py --dry-run  # report only
"""
import re
import sys

from common import DATA, load_json, save_json

ROLES = {'pm', 'cab', 'mosic', 'mos', 'spk', 'dch'}


def rs_mpsno(entry):
    m = re.search(r'P(\d+)\.', entry.get('img') or '')
    return int(m.group(1)) if m else None


def is_never(entry):
    """Counted as never-asked: no question on record and free to ask one."""
    return not entry.get('n') and not entry.get('o')


def main():
    dry = '--dry-run' in sys.argv
    enrich = load_json(DATA / 'enrich.json')
    offices = load_json(DATA / 'office_holders.json')
    if not enrich or not offices:
        print('apply_offices: enrich.json or office_holders.json missing - nothing done')
        return

    ls_want = {(o['state'], o['cons']): o for o in offices.get('ls', [])}
    rs_want = {int(o['mpsno']): o for o in offices.get('rs', [])}
    for o in list(ls_want.values()) + list(rs_want.values()):
        if o.get('o') not in ROLES:
            sys.exit(f"apply_offices: unknown role {o.get('o')!r} for {o.get('mp')!r}")

    found_ls, found_rs = set(), set()
    for st, members in enrich.get('mpDir', {}).items():
        for m in members:
            o = ls_want.get((st, m.get('c')))
            m.pop('rt', None)
            if o and o.get('mp') == m.get('mp'):
                m['o'], m['ot'] = o['o'], o['ot']
                if o.get('rt'):
                    m['rt'] = 1
                found_ls.add((st, m.get('c')))
            else:
                m.pop('o', None)
                m.pop('ot', None)
    for st, members in enrich.get('rsDir', {}).items():
        for m in members:
            o = rs_want.get(rs_mpsno(m))
            m.pop('rt', None)
            if o:
                m['o'], m['ot'] = o['o'], o['ot']
                if o.get('rt'):
                    m['rt'] = 1
                found_rs.add(rs_mpsno(m))
            else:
                m.pop('o', None)
                m.pop('ot', None)

    # A seat that changed hands keeps its (state, constituency) key but not its
    # member: the name guard above stops the new member inheriting the office.
    missing = ([f"LS {o['mp']} ({o['cons']}, {o['state']})"
                for k, o in ls_want.items() if k not in found_ls]
               + [f"RS {o['mp']} (mpsno {k})" for k, o in rs_want.items() if k not in found_rs])

    enrich['officeLS'] = len(found_ls)
    enrich['officeRS'] = len(found_rs)
    enrich['officeAsOn'] = offices.get('as_on', '')
    enrich['neverTotal'] = sum(1 for v in enrich['mpDir'].values() for m in v if is_never(m))
    for st, members in enrich['mpDir'].items():
        if st in enrich.get('states', {}):
            enrich['states'][st]['never'] = sum(1 for m in members if is_never(m))
    if enrich.get('rsDir'):
        enrich['rsNeverTotal'] = sum(1 for v in enrich['rsDir'].values() for m in v if is_never(m))

    ls_n = sum(len(v) for v in enrich['mpDir'].values())
    print(f"apply_offices: Lok Sabha {len(found_ls)} office-holders of {ls_n} sitting, "
          f"never-asked {enrich['neverTotal']} of {ls_n - len(found_ls)} free to ask | "
          f"Rajya Sabha {len(found_rs)} office-holders, never-asked {enrich.get('rsNeverTotal')} "
          f"| list as on {offices.get('as_on')}")
    for line in missing:
        print(f'   NOT IN DIRECTORY (skipped): {line} - update data/office_holders.json')
    if dry:
        print('apply_offices: dry run, nothing written')
        return
    save_json(DATA / 'enrich.json', enrich, compact=True)


if __name__ == '__main__':
    main()
