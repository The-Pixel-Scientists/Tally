# Contributing to Tally

Thanks for helping. Tally is an open source desktop statistics app.
Everything is open: there is no paid tier and no feature is held back.

## Before you start

- Read the [plan](docs/PLAN.md) for what is in scope for v1.0. Work outside
  it is parked until after v1.0.
- Report bugs and request features through the
  [issue forms](https://github.com/The-Pixel-Scientists/Tally/issues/new/choose).
- For anything bigger than a small fix, open an issue first so we can agree
  the approach before you spend time on it.
- Report security problems through [SECURITY.md](SECURITY.md), never in a
  public issue.
- Never put real data about people in code, tests, fixtures, screenshots or
  issues. Use made-up data from a fixed seed.

## Pull requests

- Keep each pull request to one logical change.
- `main` is protected. Changes reach it through a pull request with a green
  pipeline.
- A person does not review every change.
  [AI-assisted contributions](docs/AI-CONTRIBUTIONS.md) says what checks a
  change does go through.

## Sign your commits (DCO)

Every commit needs a sign-off certifying the
[Developer Certificate of Origin 1.1](https://developercertificate.org/):

```bash
git commit -s
```

The sign-off confirms you wrote the change, or otherwise have the right to
submit it under the project licence. Read it through before you sign it.

## Definition of done

A change is ready to merge when:

- its acceptance criteria pass
- a new or changed analysis is checked against R, and the reference figures
  are committed with it
- a result's plain sentence is written by a template from the figures
- no value from a data file, no variable name and no file name is written to
  a log
- screens work with a keyboard and a screen reader, with no axe violations,
  in the light and the dark scheme
- interface text follows the [content style guide](docs/CONTENT-STYLE.md) and
  is wrapped so it [can be translated](docs/TRANSLATING.md)
- the pipeline is green on Windows, macOS and Linux: no new high or critical
  vulnerabilities, secrets or licence conflicts
- user guides are updated where behaviour changed

## Dependencies

Only open source dependencies, under the licences
[licence-policy.json](licence-policy.json) allows. The engine goes further
and uses only permissively licensed libraries (BSD, MIT, Apache 2.0); where
a GPL library would have helped, the method is written out in the engine.

## AI-assisted contributions

See [AI-assisted contributions](docs/AI-CONTRIBUTIONS.md). The same standards
apply to every change, however it was written.

## Licensing

By contributing you agree that your work is licensed as the part of Tally it
goes into is:

- the engine, everything in `engine/`: [Apache License 2.0](engine/LICENSE)
- documentation in `docs/`: [CC BY 4.0](LICENSE-docs)
- everything else: [GNU Affero General Public License v3.0 or later](LICENSE)

Code moves freely from the engine to the app. Moving it the other way needs
the agreement of everyone who wrote it.
