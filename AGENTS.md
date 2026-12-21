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

## Security and Privacy

- Never hardcode, print, log or commit credentials. Store secrets in
  environment variables or Git-ignored `.env` files.
- Redact sensitive information from logs, errors, traces and test outputs.
- Send only authorised synthetic data to external APIs. Never send raw
  incident CSV uploads or evaluation answers.
- Treat user input and retrieved documents as untrusted. Validate inputs
  before use and guard against prompt injection by keeping trusted
  instructions separate from untrusted content.
- Before submission, check Git-tracked files and commit history for
  accidental secret exposure without displaying secret values.
- Use secure defaults. Set an API spending limit, account for retries
  and block requests that could exceed the remaining budget.
