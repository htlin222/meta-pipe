# Environment Quick Start

**ONE-TIME SETUP** - Run once per machine

---

## 🚀 3-Minute Setup

```bash
git clone https://github.com/<your-username>/meta-pipe.git   # your fork
cd meta-pipe

# 1. Run automated setup
bash setup.sh

# 2. Verify installation
bash verify_environment.sh
```

**Expected**: All checks ✅

---

## 📦 What Gets Installed?

### System Tools
- ✅ **Python 3.12+** - Data processing
- ✅ **uv** - Python package manager (fast)
- ✅ **R 4.3+** - Statistical analysis
- ✅ **cmake** - Required for building R packages (e.g., `fs`) on macOS ARM
- ⚠️ **JAGS** - Optional (only for Network Meta-Analysis)
- ⚠️ **Quarto** - Optional (for manuscript rendering)

### Python Packages
```
bibtexparser  # BibTeX parsing
biopython     # PubMed API
pandas        # Data frames
pdfplumber    # PDF extraction
pyyaml        # YAML files
requests      # HTTP requests
```

### R Packages
```r
# Core (always needed)
meta, metafor      # Meta-analysis
dplyr, tidyr       # Data wrangling
ggplot2            # Plots
gt, flextable      # Tables

# NMA only (optional)
gemtc, rjags       # Bayesian NMA
netmeta            # Frequentist NMA
```

---

## 🔧 Manual Setup (if automated fails)

### Python

```bash
cd tooling/python

# Create environment
uv venv

# Install packages
uv sync

# Verify
uv run python -c "import pandas; print('✅ OK')"
```

### R

```bash
# Install whatever is missing (prebuilt binaries, built in parallel); ~1 minute on a clean machine
Rscript tooling/setup/r_deps.R            # or: make r-deps

# Only some groups (core, manuscript, nma, methods; see tooling/setup/r-packages.txt)
Rscript tooling/setup/r_deps.R --groups core,manuscript

# Report only, install nothing (under a second)
Rscript tooling/setup/r_deps.R --check    # or: make r-deps CHECK=1
```

All R packages are listed once in `tooling/setup/r-packages.txt`. The tool uses Posit Package Manager
binaries on Linux and CRAN binaries on macOS/Windows, so nothing is compiled from source unless no
binary exists. renv is optional: with a `renv.lock`, `setup.sh` restores it first.

---

## ✅ Verify Installation

```bash
bash verify_environment.sh
```

**Check for**:
- ✅ All system tools found
- ✅ Python packages installed
- ✅ R packages installed
- ⚠️ Optional warnings OK

---

## 🚨 Troubleshooting

### "uv: command not found"

```bash
# Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# Add to PATH (current installers use ~/.local/bin; older ones used ~/.cargo/bin)
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# Restart terminal
```

### "Python packages missing"

```bash
cd tooling/python
rm -rf .venv
uv venv
uv sync
```

### "R packages won't install"

**macOS**:
```bash
xcode-select --install
brew install cmake  # Required for packages like 'fs' on ARM Macs
```

**Linux**:
```bash
sudo apt install build-essential libcurl4-openssl-dev cmake
```

### "JAGS not found"

**Only needed for Network Meta-Analysis**

```bash
# macOS
brew install jags

# Linux
sudo apt install jags
```

### "gemtc missing" after setup (Linux, JAGS 4)

Ubuntu and Debian ship JAGS 4.3, but the current CRAN `rjags` source needs JAGS 5. `r_deps.R`
installs the archived `rjags` 4-16 (retrying once), then falls back to the repository binary; `setup.sh`
reruns a failed group once. If `gemtc` is still missing, run the group by itself to see the error:

```bash
jags -v
Rscript tooling/setup/r_deps.R --groups nma
```

### Small `/tmp` or root inside a container

On a VM whose `/tmp` is a small tmpfs (e.g. 512 MB), TinyTeX and R source builds fail with
`No space left on device`; as root in a user-namespaced container, `tar` fails to `chown` extracted files.
`setup.sh` detects both and sets the workaround for its own run. For later installs:

```bash
TMPDIR="$HOME/tmp" TAR_OPTIONS="--no-same-owner" quarto install tinytex --no-prompt
```

### Known gap: `pcnetmeta` and `MBNMAdose` (optional methods)

Their dependency chain (`BigDataStatMeth` → Bioconductor `Rhdf5lib`) is not served by the CRAN or
Posit repository, so the `methods` group can report them missing. They are **not** needed for pairwise
meta-analysis or Bayesian NMA (`gemtc`). To add them:

```r
install.packages("BiocManager"); BiocManager::install("Rhdf5lib")
```

then rerun `Rscript tooling/setup/r_deps.R --groups methods`.

---

## 📚 After Setup

### Create First Project

```bash
uv run tooling/python/init_project.py --name my-meta-analysis
```

### Start Working

Open your coding agent (Claude Code, Codex, Gemini CLI, Cursor, ...) in the repo and say: **"start project my-meta-analysis"**

---

## 🔄 Restoring Environment (New Machine)

If you cloned this repo on a new machine, restore the environment:

### Python

```bash
cd tooling/python
uv sync  # Restore from pyproject.toml
```

### R

```r
# In R console
renv::restore()  # Restore from renv.lock
```

---

## 🔄 Updating Packages

### Update Python packages

```bash
cd tooling/python
uv sync --upgrade
```

### Update R packages

```r
# In R console
renv::update()
renv::snapshot()
```

---

**Setup time**: a few minutes (first time; R packages install as binaries)
**Verification**: 2 minutes
**Status**: Run `bash verify_environment.sh` anytime
