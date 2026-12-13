# Contributing

Contributions are welcome. This page gives an overview; the exact rules are in
[CONTRIBUTING.md](https://github.com/StoneSongInn/stonesong-sdk/blob/main/CONTRIBUTING.md).

## What you need

Python, Go, Node, and `make`. Nothing else needs to be installed.

```sh
make all   # policy checks, linters, and tests for every language
```

## How changes are made

1. Create a branch from `main`.
2. Make a focused change. If it changes shared behavior, update the
   specification and all three languages together.
3. Run `make all`.
4. Open a pull request with a title in
   [Conventional Commits](https://www.conventionalcommits.org/) style, such as
   `feat(dice): add exploding dice`.
5. The pull request is reviewed and *squash-merged*, so it becomes a single,
   clearly named commit on `main`.

## Game content

Game content must come from a source the publisher has openly licensed. For
fifth edition, that is the System Reference Document 5.2.1, published under the
Creative Commons Attribution 4.0 license. Material from other books cannot be
included, even paraphrased. See [[Legal]].

## Documentation

This wiki is the guide for people. Files in the repository (the specification,
`USAGE.md` files, and code comments) are precise references aimed at
developers and AI coding agents. The wiki's source lives in the repository's
`wiki/` folder, so wiki changes are reviewed like code.
