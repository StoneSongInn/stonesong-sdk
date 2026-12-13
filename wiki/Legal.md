# Legal

stonesong-sdk tries hard to follow the rules set by the publishers of every game
system it supports. This page explains that in plain terms. The formal notice is
[LEGAL.md](https://github.com/StoneSongInn/stonesong-sdk/blob/main/LEGAL.md). Neither
is legal advice.

## The short version

- **The code is free to use** under the MIT License.
- **Game content is only included when the publisher allows it.** Some
  publishers release part of their rules under an *open license*, a public
  permission to copy and share it. For fifth edition, that is the System
  Reference Document 5.2.1 (SRD), released under Creative Commons Attribution
  4.0. Nothing from other books is included, not even paraphrased.
- **Credit is given exactly as requested.** Open licenses usually require
  *attribution*: a specific statement naming the source. Every ruleset folder
  carries that statement word for word, and the project's automated checks fail
  without it. Some publishers also ask that they not be credited anywhere else;
  the SRD 5.2.1 does, so this project describes itself only as "compatible with
  fifth edition" or "5E compatible".
- **Game data keeps its original license.** The MIT License covers the code;
  SRD-based data stays under its Creative Commons license.
- **No endorsement.** stonesong-sdk is independent and not affiliated with or
  endorsed by any game publisher. Publisher names, logos, and branding are not
  used, and automated checks catch them if they slip in.

## Why game mechanics and game content are kept apart

The general machinery in stonesong-sdk (rolling dice, comparing a roll to a
target, adding modifiers) is common to countless games and belongs to none of
them. Text and statistics specific to a game system, such as a monster's stat
block or a spell's description, are the publisher's creative work. Keeping the
two apart makes it easy to confirm that every piece of game content comes from
an openly licensed source.

## Contributing game content

If you add game content, name the openly licensed source for every item. If the
source cannot be verified, the contribution is declined. See [[Contributing]].

## Raising a concern

If you believe something here does not comply with a license, or infringes your
rights, please open an issue or contact the maintainer privately as described in
the [security policy](https://github.com/StoneSongInn/stonesong-sdk/blob/main/SECURITY.md).
Concerns are investigated promptly, and anything non-compliant is removed or
fixed.
