#!/usr/bin/env bash
# Work order 66 (backlog C2). Source this file in every eval runner BEFORE it starts an agent:
#   . "$REPO/docs/instruction-audit/eval-sandbox.sh"
# With TOS_EVAL_SANDBOX set, phone/tools/review_queue.py store() refuses every write into the real review store
# (phone/datasets/review of the checkout and of the main folder), and guard_data() every write into the labelled data and
# the model store (phone/datasets of the checkout, of the main folder, and the folder TOS_CELLS_DATA names). Reads stay possible; give the run its own review
# folder (a copy, see eval-kit3/prepare_worktree.sh) and pass it with --review or TOS_REVIEW.
export TOS_EVAL_SANDBOX=1
