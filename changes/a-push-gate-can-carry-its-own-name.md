section: Added

- **A push gate can carry its own name.** A gate in `push.gates` may be written as
  `{"name": "secret-scan", "argv": ["python", "scripts/scan.py"]}` next to the plain argument list, and the
  ledger records it under that name instead of `gate=python`. A plain list keeps the label it had.
