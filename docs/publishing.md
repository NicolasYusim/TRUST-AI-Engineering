# Publishing a tagged release

PyPI publication is a manual workflow. Pushing a tag or creating a GitHub release leaves PyPI unchanged.

1. Ensure the tagged commit passed the repository workflow. Check that the tag matches `trust --version`.
2. For the first upload, create a [pending publisher](https://pypi.org/manage/account/publishing/) on PyPI. Use the GitHub owner `NicolasYusim`, repository `TRUST-AI-Engineering`, project `trust-ai-engineering`, workflow filename `publish.yml` and environment `pypi`. Review the public profile associated with the publishing account. Configure the corresponding GitHub environment with release tag restrictions and any required reviewers.
3. From a maintainer account, dispatch the [publication workflow](../.github/workflows/publish.yml) on the reviewed tag. For version 0.2.9 run `gh workflow run publish.yml --repo NicolasYusim/TRUST-AI-Engineering --ref v0.2.9`. A branch run fails the tag check. Before building and again before uploading, the workflow requires the latest main push of the exact tagged SHA to have completed CI successfully. The build job checks the version, runs the tests, builds the wheel from the source archive and checks both files. Only the upload job can request an OIDC token.
4. Verify the files on PyPI and run `pipx run --spec trust-ai-engineering==0.2.9 trust demo` in a fresh environment. Record the release URL and hashes. PyPI release files cannot be replaced under the same filenames.

For a local rehearsal in a disposable checkout, use `python -m build`, `python -m twine check --strict dist/*` and `python .github/check_dist.py v0.2.9`. The build backend strips source archive owner and group metadata. The archive check catches selected local paths, key formats and unexpected ownership. Review the file inventory and any public examples as well. Keep working directories, private evaluation runs and local Git metadata out of release assets.

[Trusted Publishing on PyPI](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
