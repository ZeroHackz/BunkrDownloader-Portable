# Contributing

Thanks for taking the time to help improve Bunkr Downloader Portable GUI.

## Issues

- For bugs, include what you did, what you expected, and what happened.
- Add your OS and app version when relevant.
- Check `session.log` for errors and include the useful lines. Remove anything private first.
- For larger features, open an issue first so we can agree on the approach.

## Development setup

Fork the repo, then clone your fork.

Windows:

```bat
setup_launcher.bat
```

Linux:

```bash
./setup_launcher.sh
```

See the [README](README.md) for build and run commands.

## Branches

Branch off `development/latest` and open your pull request against `development/latest`.

`main` is a mirror of the original repo. `release/latest` is for releases, so please don't target either branch with feature work.

## Pull requests

- Keep changes focused and easy to review.
- Write a clear title and description.
- Explain how you tested it.
- Add a screenshot for GUI changes.
- Run the tests in `tests/` if your change touches download or resume behavior.
- Follow the existing code style.

Thanks for helping out.
