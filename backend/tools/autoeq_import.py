# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

""" Import the parametric EQ of an AutoEq result as a headbox profile (PEQ_PLAN.md phase 4a).

    autoeq_import.py "HD 800 S"                      list the matches, or import the one match
    autoeq_import.py "HD 800 S" --pick 2             import the second match
    autoeq_import.py "HD 800 S" --name "HD800S"      with an own name
    autoeq_import.py "HD 800 S" --from C:\\data\\work\\AutoEq\\results   from a clone instead of GitHub

    Without --from the source is the same as the backend's: HEADBOX_AUTOEQ_URL or the AutoEq results
    on GitHub. The profile is added to peq.yml in the state folder (HEADBOX_STATE_DIR, default data/);
    only while the backend is stopped, the backend writes that file from memory.
"""

import argparse
import asyncio
import sys
from os import path

sys.path.insert(0, path.join(path.dirname(__file__), '..', 'headbox'))

import autoeq  # noqa: E402
from settings import AUTOEQ_URL  # noqa: E402
from files import write_file_atomic  # noqa: E402
from peq import load_profiles, profiles_yaml, next_profile_id, validate_name, PROFILES_FILE, MAX_PROFILES  # noqa: E402

def main() -> int:
    parser = argparse.ArgumentParser(description='Import an AutoEq result as a headbox peq profile')
    parser.add_argument('query', help='model to search, e.g. "HD 800 S"')
    parser.add_argument('--pick', type=int, help='number of the match to import (from the list it prints)')
    parser.add_argument('--name', help='profile name instead of the proposal (1 .. 20 characters)')
    parser.add_argument('--from', dest='source', default=AUTOEQ_URL,
                        help=f'AutoEq results: url or local directory (default {AUTOEQ_URL})')
    parser.add_argument('--profiles', default=PROFILES_FILE, help=f'the profiles file (default {PROFILES_FILE})')
    args = parser.parse_args()

    try:
        text = asyncio.run(autoeq.fetch(autoeq.LIST_NAME, args.source))
        matches = autoeq.search(text.splitlines(), args.query)
        if not matches:
            print(f'no AutoEq result for "{args.query}"')
            return 1
        # the model itself, with or without the brand
        query = autoeq.normalise(args.query)
        exact = [entry for entry in matches
                 if query in (autoeq.normalise(entry.model), autoeq.normalise(entry.model.partition(' ')[2]))]
        if args.pick is not None:
            if not 1 <= args.pick <= len(matches):
                print(f'--pick must be 1 .. {len(matches)}')
                return 1
            entry = matches[args.pick - 1]
        elif len(matches) == 1 or len(exact) == 1:
            entry = matches[0] if len(matches) == 1 else exact[0]
        else:
            for number, match in enumerate(matches, 1):
                print(f'{number:3}  {match.model}  ({match.source}, {match.rig})')
            print('more than one match: choose one with --pick')
            return 1

        profiles, _ = load_profiles(args.profiles)
        if len(profiles) >= MAX_PROFILES:
            print(f'already {MAX_PROFILES} profiles in {args.profiles}')
            return 1
        eq_text = asyncio.run(autoeq.fetch(entry.parametric_eq_path, args.source))
        profile, warnings = autoeq.new_profile(entry.model, entry.source, eq_text, next_profile_id(profiles), profiles)
    except autoeq.AutoEqError as exp:
        print(f'import failed: {exp}')
        return 1

    if args.name is not None:
        name, error = validate_name(args.name, profiles, None)
        if error:
            print(f'name "{args.name}": {error}')
            return 1
        profile.name = name
    profiles.append(profile)
    write_file_atomic(args.profiles, profiles_yaml(profiles))
    print(f'imported {entry.model} ({entry.source}, {entry.rig}) as "{profile.name}" ({profile.id})')
    for warning in warnings:
        print(f'  changed to fit: {warning}')
    return 0

if __name__ == '__main__':
    sys.exit(main())
