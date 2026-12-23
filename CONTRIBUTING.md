# Contributing

Corrections and improvements are welcome through issues and pull requests.

## What this repository is

The exported CAD files and renders for an 11:1 cycloidal speed reducer. There
is no build step and no source script to run; the files under `exports/` are
static exports. See the README section
[What is not in this repository](README.md#what-is-not-in-this-repository).

## Useful contributions

- **Independent geometry checks** measured from the STEP or STL files: which
  file, what you measured, and the tool or script you used.
- **Build notes** from anyone who has printed or machined the parts: material,
  settings, fits, and what had to be adjusted.
- **CAD compatibility reports**: which CAD package and version opened which
  export, and whether it came in as a solid.
- **Documentation fixes**: corrections to the README tables, parameters or
  limitations.

## Reporting a problem

Include the file path (for example `exports/step/roller.step`), what you
expected, and what you saw. Screenshots or a measurement help.

## Before opening a pull request

- Explain the problem and your change in a sentence or two.
- Keep claims limited to what you measured; say what you measured with.
- Do not add a result table or check that cannot be reproduced from the files
  in the repository.
- State any external sources or AI tools used when they help reviewers
  understand the change.

Contributors must be able to explain and verify the submitted work.
