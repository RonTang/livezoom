# Project collaboration rules

## Logging and diagnostics

- When the user asks to add or improve logs, diagnostics, or snapshots, keep the change observational only.
- Do not change window classification, Z-order, click-through, Magnification filters, Office fast paths, tooltip handling, or any other runtime behavior as part of a logging request.
- If diagnostics reveal a likely behavioral fix, first report the evidence, the proposed scope, and the possible regressions. Wait for explicit approval before implementing it.

## Previously rejected changes

- Do not reintroduce previously rejected tooltip classes, Office helper classes, or Magnification exclusion lists unless the user explicitly approves that exact behavioral change.
- Do not broaden a narrowly approved fix to related window classes or persistent helper windows without approval.

## Change discipline

- Separate diagnostic commits from behavioral commits.
- When reverting an over-broad change, restore the last user-approved baseline behavior and retain only read-only diagnostics.
