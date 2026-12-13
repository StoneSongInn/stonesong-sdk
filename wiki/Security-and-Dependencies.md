# Security and Dependencies

stonesong-sdk uses **no third-party code** in any language, including in its
development tools. This page explains why, and how the rule is enforced.

## The risk

A *supply-chain attack* targets the libraries a project depends on rather than
the project itself. If one library is compromised, every project that uses it
is affected. Common forms include:

- A popular package is taken over and a malicious update is published.
- A package runs a script during installation that steals credentials.
- A content delivery network (CDN) that serves JavaScript files to web pages is
  compromised, injecting code into every site that loads from it.
- A third-party automation step in continuous integration (CI) is altered.

JavaScript is especially exposed: installing a single package often pulls in
hundreds of others, each one a potential point of failure.

## The approach

Python, Go, and JavaScript all have built-in libraries large enough for this
project, so stonesong-sdk uses only those.

| Area        | What stonesong-sdk does                                                  |
|-------------|------------------------------------------------------------------------|
| Python      | Built-in modules only, including the built-in `unittest` for tests     |
| Go          | Built-in packages only; the module declares no requirements            |
| JavaScript  | No npm packages and no build tools; browsers load the files directly   |
| Web pages   | Everything is loaded from the project itself, never from a CDN         |
| Web pages   | A *Content-Security-Policy* tells the browser to refuse anything loaded from elsewhere |
| CI          | Only GitHub's official actions, each locked to an exact, verified version |

## Enforcement

A checking script runs on every change and fails if anything breaks these rules:
a dependency is declared, a library is imported, a page loads a remote file, or
a CI action is not locked to an exact version. Contributions that add
dependencies are declined.

## Reporting a problem

Please report security issues privately, as described in the
[security policy](https://github.com/StoneSongInn/stonesong-sdk/blob/main/SECURITY.md).
