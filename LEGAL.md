# Legal notice

stonesong-sdk makes every reasonable effort to comply fully with the license,
trademark, and attribution terms of every game system it supports. This document
describes how. It is not legal advice.

## Licensing of this repository

| Material | License |
|----------|---------|
| Source code, tooling, specification, and documentation | [MIT License](LICENSE), unless a file or folder states otherwise |
| Ruleset data under `rulesets/<ruleset>/` | The license of the source it is drawn from, stated in that folder's `ATTRIBUTION.md` |

Ruleset data drawn from third-party game content stays under that content's
license, even when distributed alongside MIT-licensed code. The MIT License does
not relicense it.

## How compliance is maintained

1. **Openly licensed content only.** Game text, statistics, and other content
   specific to a game system are included only when the publisher has released
   them under an open license that permits redistribution (for example, Creative
   Commons). Content from books, supplements, or products without such a license
   is never included, whether copied, paraphrased, or summarized.
2. **Attribution with every ruleset, exactly as the publisher instructs.** Each
   folder in `rulesets/` contains an `ATTRIBUTION.md` with the verbatim
   attribution statement the source requires, the license name and link, and a
   description of any changes made. Where a publisher asks that no other
   attribution be given, none is. `make check` fails if this file is missing.
3. **Generic mechanics in the core.** The lower layers of the SDK (random
   numbers, dice, checks, modifiers, units) implement general game mechanics
   that belong to no single game system. Content specific to a game system
   appears only in its ruleset.
4. **Trademarks.** Publisher names and trademarks appear only in this notice
   and in `ATTRIBUTION.md` files, and only as the publisher's instructions
   permit. Elsewhere, compatibility is described in generic terms the publisher
   allows (for example, "compatible with fifth edition" or "5E compatible"). No
   publisher logos, trade dress, or product identity are used, and no
   endorsement is implied. Open content licenses grant copyright permissions
   only; they do not grant trademark rights. `make check` fails if a
   trademark appears anywhere else.
5. **Review of contributions.** Pull requests that add game content must name
   the openly licensed source of every item. Content whose source cannot be
   verified is declined.

## Supported game systems

| Ruleset | Source | License | Status |
|---------|--------|---------|--------|
| `core`  | Original to this project | MIT | Bundled |
| `srd52` | System Reference Document 5.2.1 ([source](https://www.dndbeyond.com/srd)) | [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/legalcode) | Bundled |

### `srd52`: System Reference Document 5.2.1

`rulesets/srd52/ATTRIBUTION.md` (copied into each package with the ruleset)
carries the following statement, verbatim, as the "Legal Information" page of
the SRD 5.2.1 requires, and lists the changes made to the SRD's material, as
CC-BY-4.0 requires:

> This work includes material from the System Reference Document 5.2.1
> (“SRD 5.2.1”) by Wizards of the Coast LLC, available at
> https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative
> Commons Attribution 4.0 International License, available at
> https://creativecommons.org/licenses/by/4.0/legalcode.

The SRD 5.2.1 asks that no other attribution to its publisher, or its parent or
affiliates, be included. This project complies: the statement above is the only
such attribution, and compatibility is otherwise described only as "compatible
with fifth edition" or "5E compatible".

## Disclaimers

stonesong-sdk is an independent project. It is not affiliated with, endorsed,
sponsored, or approved by any game publisher. All trademarks belong to their
respective owners.

The software is provided "as is", without warranty of any kind, as stated in the
[MIT License](LICENSE).

## Concerns and removal requests

If you believe any material in this repository infringes your rights or does not
comply with its license, please contact the maintainer through the
[repository's issue tracker](https://github.com/StoneSongInn/stonesong-sdk/issues) or
privately as described in [SECURITY.md](SECURITY.md). Credible concerns are
investigated promptly, and material found to be non-compliant is removed or
corrected.
