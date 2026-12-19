# Releasing

What to check and do for a release, in order. The version is `X.Y.Z` below.

## Before the tag

- [ ] **Translations** are updated (`docs/TRANSLATIONS.md`) and committed on their own.
- [ ] **Changelog**: `## [Unreleased]` in `CHANGELOG.md` has every change a user of the last release would notice.
  `just changelog-since-last` lists what came after the last `docs(changelog)` commit, the part not written up yet.
  A fix to a feature new in this release stays out: the feature's own entry covers it. A reverted commit stays out
  too.
- [ ] **Roadmap**: what `docs/ROADMAP.md` puts off "for the next release" is either done or moved on.
- [ ] **Store screenshots** still look like the app (`resources/public/screenshot-*.png`, used by the README, Flathub
  and the Snap Store). If they don't, run `just screenshots` in a GNOME session on Ubuntu (see
  `scripts/screenshots/make.sh`).
- [ ] **Sandbox permissions**: no new Flatpak `finish-args` or Snap plugs since the last release
  (`git diff vLAST -- scripts/flatpak scripts/snap`). Flathub's bot refuses some, as it did
  `org.freedesktop.Notifications` in 0.6.0.
- [ ] **CI** is green on the last push to `develop` (`test`).
- [ ] **A dry build of every package**: run `prerelease_github` by hand with `dry_run` ticked. It builds each package
  and plays a clip in it.
- [ ] `docs/NEEDS_TESTING.md`: what's still untried isn't a blocker, but it may be worth asking for testers in the
  release notes.
- [ ] Nothing is staged that isn't part of the release: the release commit takes everything staged.

## The tag

- [ ] Pick the version. Below 1.0, `commit-and-tag-version` bumps only the patch for a `feat`, so name it: a release
  with new features is `0.Y+1.0`, one of fixes alone `0.Y.Z+1`.
- [ ] Look first: `just release-dry --release-as X.Y.Z`.
- [ ] `just release --release-as X.Y.Z`. It bumps the version in `pyproject.toml`, `gridplayer/version.py` and the
  README's download links, turns `[Unreleased]` into `[X.Y.Z]`, then makes a signed commit and tag `vX.Y.Z`.
- [ ] Bring `master` up to `develop` (fast-forward), then push both branches and the tag:

  ```bash
  git checkout master && git merge --ff-only develop && git checkout develop
  git push origin develop master vX.Y.Z
  ```

## After the tag

The tag starts `release_github`, `release_pypi`, `release_flatpak` and `release_snap`.

- [ ] **GitHub**: the release is made as a **draft**, with the changelog's notes. Check its notes and files, then
  publish it. Publishing starts `release_winget`.
- [ ] **PyPI**: the package is up.
- [ ] **Flathub**: `release_flatpak` pushes a `release-X.Y.Z` branch to `flathub/com.vzhd1701.gridplayer`. Open a
  pull request from it, then follow it through Flathub's bot and review.
- [ ] **Snap**: the snaps go to `edge`, for amd64 and arm64. Try them, then promote them to `stable` on the Snap Store.
- [ ] **winget**: `release_winget` opens its pull request on `microsoft/winget-pkgs`. Follow it until it's merged.
- [ ] **Chocolatey** (by hand, once the GitHub release is published): `just build-win-chocolatey`, then push the
  packages as the head of `scripts/chocolatey/build.sh` says.
- [ ] Download a package or two from the release page and start them.
