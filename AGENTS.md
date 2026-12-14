# OpsPilot AI Python documentation

Apply these conventions to new and updated Python code, including scripts and tests.

- Start each module with a docstring describing its purpose.
- Give classes and functions concise Google-style docstrings. Include Args,
  Returns, Raises and Attributes where applicable. Document side effects,
  input constraints and errors callers can handle. Omit Returns for None.
- Annotate function parameters and return values, including explicit -> None.
- Explain non-obvious decisions, validation rules and boundary conditions near
  the relevant code. Skip comments that merely repeat the statement.
- Where useful, explain Python idioms for an experienced Java developer.
- Document the behavior each test or related group of tests protects.
