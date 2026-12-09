# Fineprint: rules for agents working in this repo

Product rule: **the model may read the sheet. It may never change a number, drop a "<", or guess a missing identity.**

- Code validates; code never repairs. A bad CAS number stays bad and is flagged for the supplier.
- Concentrations are exact decimals (`decimal.Decimal`), never floats. Text that can be read two ways is refused.
- "Can't tell" is a correct result, not a failure.
- Everything is synthetic: suppliers and products are invented, the reporting list is fictional. Real substances and CAS numbers only.
- `sheets/truth.yaml` is the hand-written answer key. Code must reproduce it; never edit the key to make a test pass without saying why.
- Never commit .env or API keys. Run `pytest` before every commit.
