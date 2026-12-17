# Instructions for Copilot code review

This repository is CamTrap Verify: a FastAPI backend (`backend/src`) and a React frontend (`frontend/`) for the
iterative verification of camera-trap classifications. It reads a Camtrap DP v1.0 directory and exports a verified
package with the confirmed observations tagged as human classifications, plus detection histories and camera-operation
matrices for occupancy models. Python 3.13.

## Know this before you comment

- **The review is iterative.** In each round the highest-confidence detection event not yet reviewed of every
  site x sampling occasion x species is shown. Confirming closes that cell; rejecting queues the next best event for
  the next round. The point is to inspect as few images as possible.
- **The data of the user is a directory on disk.** The backend reads it and writes the decisions and the export; it
  must not change the original package.
- **Four languages in the interface.** `frontend/src/locales` has `en`, `es`, `de` and `pl`: a new text goes in all
  four with the same keys.
- **Branches.** Work starts from `development` and the pull request goes to `development`. CI runs on pushes and
  pull requests to `main`, and by hand on other branches.

## What matters most in a review

1. **Decisions.** A decision is saved before it is answered; the same request twice does not change the result twice;
   reopening a decision restores the state the round had.
2. **Paths.** A directory or a file that comes from a request stays inside what the user chose.
3. **Data of the user.** The original package is not changed. A file is written whole (a temporary file, then moved).
4. **Credentials.** Tokens and passwords of Trapper do not reach a log or an error message.
5. **Numbers that feed models.** Detection histories and camera-operation matrices: dimensions, order of sites and
   occasions, and a day without a working camera is missing (NA), not zero.
6. **A test that fails without the change.** Unit tests need no network.

## Please do not

- Do not ask for a style change that the existing code does not follow.
- Do not report a problem you cannot show: give the input that makes it fail. A comment is a hypothesis that the
  author will reproduce.
- Do not suggest a new dependency for something the standard library already does.
- Do not comment on `uv.lock`, `frontend/package-lock.json` or generated files.
