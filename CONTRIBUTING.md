# Contributing

## Report a problem

Use the [issue form](https://github.com/silviang/ha-smugmug/issues/new/choose).
Never include API keys, secrets, sign-in codes or links to private photos.

If you find a security problem, do not open a public issue. Use
**Security > Report a vulnerability** on the repository page, or ask the
maintainer for a private contact if that is not available.

## Run the tests

You need Python 3.14.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

The tests start a real Home Assistant core and a stand-in for SmugMug
(`tests/fake_smugmug.py`). The stand-in checks the signature of every request,
so the sign-in is tested without a SmugMug account. At least 90% of the code has
to be covered.

GitHub runs the same tests for every push and pull request, together with the
checks of Home Assistant (hassfest) and its Marketplace.

## Try it with a real account

Automated tests cannot tell whether SmugMug itself has changed. Before a
release, copy `custom_components/smugmug` to a test installation and check that:

- [ ] you can sign in with a new API key and code;
- [ ] a public, an unlisted and a private gallery open and show previews;
- [ ] a landscape and a portrait photo open in full;
- [ ] all photo shapes work, from the options and from the selector;
- [ ] a wrong code shows an error and a new link;
- [ ] everything still works after a restart.

## How it works

| File | What it does |
|---|---|
| `api.py` | Signs requests (OAuth 1.0a) and reads the SmugMug API v2 |
| `config_flow.py` | Sign-in, signing in again, and options |
| `media_source.py` | Shows folders, galleries and photos under Media |
| `view.py` | Passes pictures on to signed-in users |
| `select.py` | Chooses the photo shape from a dashboard |
| `picture.py` | Fits photos to a 16:9 screen |

## Publish a release

1. Set the new version in `custom_components/smugmug/manifest.json` and describe
   it in `CHANGELOG.md`.
2. Push to `main` and wait until all checks pass.
3. Create a GitHub release with the tag `v` followed by the version, such as
   `v0.1.1`. Home Assistant then offers the update.
