# How changes are made

This project uses Git Flow. Every change reaches `develop` and `main` through a
pull request.

| Branch | Starts from | Pull request into | Used for |
|---|---|---|---|
| `main` | | `develop`, after a release | Released code |
| `develop` | `main` | | The next release |
| `feature/...` | `develop` | `develop` | New features |
| `bugfix/...` | `develop` | `develop` | Fixes for the next release |
| `release/x.y.z` | `develop` | `main` | Preparing a release |
| `hotfix/x.y.z` | `main` | `main` | Urgent fixes to released code |

## Add a feature

```bash
git switch develop
git pull
git switch -c feature/my-change
# edit, then:
git add .
git commit -m "Describe the change"
git push -u origin feature/my-change
```

Open a pull request into `develop` on GitHub, and merge it once the checks pass.

## Make a release

1. Create `release/x.y.z` from `develop` and set that version in `package.json`.
2. Open a pull request into `main`. Once the checks pass, choose
   **Create a merge commit**, so both branches keep the same history.
3. GitHub Actions tags the version and publishes a release.
4. Open a pull request from `main` into `develop`, and merge it the same way.

A hotfix works the same, but its branch starts from `main`.

## What runs automatically

| When | What runs |
|---|---|
| Pull request | Branch check, tests, Docker build and start |
| Merge into `develop` | Tests, Docker build and start |
| Merge into `main` | The same, then a release if the version is new, and images to AWS if connected |
