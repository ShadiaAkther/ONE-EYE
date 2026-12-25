# Three GitHub Actions workflows for ONE-EYE

These workflows use the real game engine and synthetic inputs. They can run without a camera, GUI, neural network weights or participant files.

## 1. Check the project in PyCharm

Open **Terminal** at the project root, beside `engine.py`. Start in the clean copy. The clean starting commit is `8a4921d`. A fresh branch keeps the changes separate from `main`.

```bash
git status --short --branch
git log -1 --oneline
git switch -c mini-report-6
```

Skip the last command if you already created the branch. If you see older history or unrelated staged files, review your checkout before continuing.

## 2. Check the proposed files before pushing

If you have not already extracted the ZIP, run `unzip -n "$HOME/Downloads/ONE-EYE-CI.zip"` from the project root. Keep the leading dot in `.github`. The archive contains seven files. Stage only these paths.

```bash
git add -- .github/workflows/game-logic.yml .github/workflows/eye-quality.yml .github/workflows/participant-privacy.yml
git add -- ci/README.md ci/requirements.txt ci/test_eye_quality.py ci/check_privacy.py
git diff --cached --stat
python3 ci/check_privacy.py
```

Expect three PASS lines. The privacy script reads paths in the Git index, including files you just staged. It also tests Git's ignore rules with hypothetical paths. If you see FAIL, fix the issue before committing or pushing. Never put participant images into a demonstration commit.

## 3. Optional local engine checks on macOS

The GitHub runner installs these dependencies itself. For local testing, use a separate Python 3.12 environment so that headless OpenCV stays separate from the desktop game's OpenCV installation.

```bash
python3.12 -m venv "$HOME/.venv-one-eye-ci"
"$HOME/.venv-one-eye-ci/bin/python" -m pip install --only-binary=:all: -r ci/requirements.txt
"$HOME/.venv-one-eye-ci/bin/python" -m unittest -v test_engine
"$HOME/.venv-one-eye-ci/bin/python" -m unittest discover -s ci -p 'test_eye_quality.py' -v
```

Keep the temporary environment out of the commit. You can skip this section if Python 3.12 is unavailable on your Mac.

## 4. Publish the checks when ready

After reviewing the seven staged files, commit from PyCharm or use the terminal.

```bash
git commit -m "Test ONE-EYE rounds, crop quality and participant data rules"
git push -u origin mini-report-6
```

If your terminal needs GitHub authentication, use **Git → Push** in PyCharm with your GitHub account. Open [ONE-EYE Actions](https://github.com/ShadiaAkther/ONE-EYE/actions) and look for three runs on the same commit. A push to the branch starts all three. You can open a pull request into your own main branch after checking the results.

## 5. What to look for in the logs

| Workflow | What runs | Example evidence to collect after a successful run |
| --- | --- | --- |
| 1 - Game logic and saved rounds | Five existing engine tests, including name validation, answer persistence, scoring after restart and crop handling | Expand **Run ONE-EYE engine tests**. Capture the test names, count and OK line. |
| 2 - Eye crop quality | Six tests using generated stripes and artificial landmarks. They check right-eye isolation, the 39/40-pixel boundary, eyelid opening, blur and edge rejection. | Expand **Test eye crops with generated patterns**. Capture the six test outcomes. |
| 3 - Participant privacy | Thirteen policy cases, a scan of tracked paths and seven ignore-rule probes for the project's output locations | Expand **Check tracked paths and ignore rules**. Capture the three PASS lines. |

Keep the workflow title, branch and commit visible where possible. For each build, explain the purpose, configuration, result and specific benefit. Distinguish locally simulated failures from GitHub results. Avoid sharing any participant records.

**Limits.** The eye tests evaluate cropping rules given landmarks. They do not measure camera accuracy, neural-network performance or real-world detection accuracy. The privacy check recognizes directory and filename patterns. It cannot identify arbitrarily renamed photos, erase old history or prevent an upload that has already happened. Run it locally after staging and before pushing.
