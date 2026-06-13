# Conqr Knowledge — product layer + RAGFlow engine

This is the **Conqr Knowledge product-layer repo**. It contains the standalone
knowledge product/OS that sits on top of the **RAGFlow engine**, which is wired in
as a **Git submodule** at `ragflow/` (consumed headless, over HTTP).

| Path | Repo | What lives here |
|------|------|-----------------|
| `conqr_knowledge/` | **this repo** (product layer) | metadata contract, Knowledge Gateway, eval scorer + baseline harness |
| `scripts/` | this repo | `seed_conqr_eval_corpus.py` (live seed + id-map) |
| `.github/workflows/` | this repo | CI (`conqr-knowledge.yml`) |
| `*.md` (root) | this repo | ADR, roadmap, sprint plans, test/gap plan |
| `ragflow/` | **submodule** → the RAGFlow engine fork | engine changes (install/security/health) + the eval dataset under `ragflow/test/data/conqrai_eval/` |

**Why the separation:** Conqr Knowledge is a *separate deployable* (ADR). The engine
(RAGFlow) keeps its own git history and upstream lineage; the product layer is never
forked into it. Pinning the engine as a submodule records the exact engine commit the
product layer was validated against, without vendoring the whole clone.

## Setup

```bash
# Fresh clone (pulls the ragflow engine submodule too):
git clone --recurse-submodules <THIS_REPO_URL>

# If you already cloned without submodules:
git submodule update --init --recursive
```

> The submodule URL in `.gitmodules` is currently a **placeholder**
> (`https://example.invalid/conqrai/ragflow.git`). Set the real ConqrAI ragflow fork URL
> before `submodule update` will work on a fresh clone:
> ```bash
> git config -f .gitmodules submodule.ragflow.url <RAGFLOW_FORK_URL>
> git submodule sync ragflow && git add .gitmodules && git commit -m "Set ragflow submodule url"
> ```

### Updating the RAGFlow submodule pointer

```bash
cd ragflow
git fetch origin && git checkout conqrai/sprint-2 && git pull
cd ..
git add ragflow                       # records the new engine commit (gitlink)
git commit -m "Bump ragflow submodule to <sha>"
```

The submodule is pinned to a **commit** (currently `conqrai/sprint-2` @ `794ddb9`), not a
moving branch — bumping it is an explicit, reviewable commit in this repo.

## Develop / test (offline)

Product-layer dev needs no engine. See `conqr_knowledge/README.md`:

```bash
cd conqr_knowledge
uv venv --python 3.11 .venv
uv pip install --python .venv -e ".[dev]"
.venv/Scripts/ruff.exe check . && .venv/Scripts/python.exe -m pytest -q   # Windows
# (Linux: conqr_knowledge/.venv/bin/...)
```

Engine changes and the eval dataset live in the `ragflow/` submodule (its own branch
`conqrai/sprint-2`).
