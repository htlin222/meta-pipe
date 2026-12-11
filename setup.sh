#!/bin/bash
# Automated environment setup for meta-analysis pipeline

set -e  # Exit on error

echo ""
echo "============================================================"
echo "🚀 META-ANALYSIS PIPELINE ENVIRONMENT SETUP"
echo "============================================================"
echo ""

# Detect OS
OS="$(uname -s)"
case "${OS}" in
    Darwin*)    PLATFORM="macOS";;
    Linux*)     PLATFORM="Linux";;
    MINGW*|MSYS*|CYGWIN*) PLATFORM="Windows";;
    *)          PLATFORM="Unknown";;
esac

echo "📍 Detected platform: ${PLATFORM}"
echo ""
SETUP_WARNINGS=()

# Constrained machines (#112): a small /tmp (tmpfs) breaks TinyTeX and R source builds, and
# tar run as root inside a user-namespaced container fails to chown extracted files.
tmp_free_mb=$(df -Pm "${TMPDIR:-/tmp}" 2>/dev/null | awk 'NR==2 {print $4}')
if [ -n "${tmp_free_mb}" ] && [ "${tmp_free_mb}" -lt 2048 ]; then
    export TMPDIR="$HOME/tmp"
    mkdir -p "$TMPDIR"
    echo "⚠️  Only ${tmp_free_mb} MB free in /tmp: using TMPDIR=$TMPDIR for this setup."
    echo "   Keep it for later installs: export TMPDIR=\"\$HOME/tmp\""
    echo ""
fi
in_container=false
if [ -f /.dockerenv ] || [ -f /run/.containerenv ] || grep -qaE 'docker|containerd|kubepods|lxc' /proc/1/cgroup 2>/dev/null; then
    in_container=true
fi
if [ "$(id -u)" = "0" ] && [ "${in_container}" = true ]; then
    export TAR_OPTIONS="${TAR_OPTIONS:+$TAR_OPTIONS }--no-same-owner"
    echo "ℹ️  Running as root in a container: TAR_OPTIONS=--no-same-owner for archive extraction."
    echo ""
fi

# Step 1: Check Python
echo "Step 1/5: Checking Python..."
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found."
    echo "   Please install Python 3.12+ from https://python.org"
    echo "   Then run this script again."
    exit 1
else
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2)
    echo "✅ Python ${PYTHON_VERSION} found"
fi
echo ""

# Step 2: Check/Install uv
echo "Step 2/5: Checking uv (Python package manager)..."
if ! command -v uv &> /dev/null; then
    echo "📦 Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh

    # Add to PATH for current session. The astral installer now uses ~/.local/bin
    # (older releases used ~/.cargo/bin); XDG_BIN_HOME / UV_INSTALL_DIR override both.
    for uv_dir in "${UV_INSTALL_DIR:-}" "${XDG_BIN_HOME:-}" "$HOME/.local/bin" "$HOME/.cargo/bin"; do
        if [ -n "$uv_dir" ] && [ -x "$uv_dir/uv" ]; then
            export PATH="$uv_dir:$PATH"
            break
        fi
    done

    if command -v uv &> /dev/null; then
        echo "✅ uv installed successfully ($(command -v uv))"
        echo "   New shells need it on PATH: export PATH=\"$(dirname "$(command -v uv)"):\$PATH\""
    else
        echo "❌ uv install did not produce a uv binary in ~/.local/bin or ~/.cargo/bin"
        echo "   Install it by hand (https://docs.astral.sh/uv/) and run this script again."
        exit 1
    fi
else
    UV_VERSION=$(uv --version | cut -d' ' -f2)
    echo "✅ uv ${UV_VERSION} found"
fi
echo ""

# Step 3: Setup Python environment
echo "Step 3/5: Setting up Python environment..."
cd tooling/python

if [ -d ".venv" ]; then
    echo "✅ Virtual environment already exists"
else
    echo "📦 Creating virtual environment..."
    uv venv
fi

echo "📦 Installing Python dependencies..."
uv sync

echo "✅ Python environment ready"
cd ../..
echo ""

# Step 3b: Check cmake (required for R packages like 'fs' on macOS ARM)
echo "Checking cmake (needed for R package compilation)..."
if ! command -v cmake &> /dev/null; then
    echo "⚠️  cmake not found."
    if [ "${PLATFORM}" = "macOS" ]; then
        echo "   Install with: brew install cmake"
    elif [ "${PLATFORM}" = "Linux" ]; then
        echo "   Install with: sudo apt install cmake"
    fi
    echo "   cmake is required for building R packages like 'fs' on macOS ARM."
    echo "   Please install cmake and run this script again."
    exit 1
else
    CMAKE_VERSION=$(cmake --version | head -n1)
    echo "✅ ${CMAKE_VERSION}"
fi
echo ""

# Step 4: Check R
echo "Step 4/5: Checking R..."
if ! command -v R &> /dev/null; then
    echo "❌ R not found."
    echo ""
    if [ "${PLATFORM}" = "macOS" ]; then
        echo "   Install with: brew install r"
    elif [ "${PLATFORM}" = "Linux" ]; then
        echo "   Install with: sudo apt install r-base"
    fi
    echo "   Or download from: https://r-project.org"
    echo ""
    echo "⚠️  Skipping R setup. You can run this script again after installing R."
    R_INSTALLED=false
else
    R_VERSION=$(R --version | head -n1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+')
    echo "✅ R ${R_VERSION} found"
    R_INSTALLED=true
fi
echo ""

# Step 5: Setup R environment
if [ "${R_INSTALLED}" = true ]; then
    echo "Step 5/5: Setting up R environment..."

    # One manifest (tooling/setup/r-packages.txt), prebuilt binaries (Posit Package Manager on
    # Linux, CRAN binaries on macOS/Windows), one parallel install of whatever is missing. It used
    # to compile every package from source here, one after another (see CHANGELOG for timings).
    if [ -f "renv.lock" ]; then
        echo "✅ renv.lock found, restoring packages (binaries where available)..."
        Rscript -e "
        if (!requireNamespace('renv', quietly = TRUE)) install.packages('renv', repos = 'https://cloud.r-project.org')
        options(Ncpus = parallel::detectCores())
        renv::restore(prompt = FALSE)
        "
    fi
    # rjags/gemtc/pcnetmeta (groups nma, methods) are included automatically when JAGS is installed.
    # A failed group is retried once (a dropped download or a first rjags build often succeeds on
    # the second pass), then reported loudly instead of leaving gemtc silently missing (#112).
    if Rscript tooling/setup/r_deps.R; then
        echo "✅ R environment ready"
    else
        echo "↻ Some R packages failed; retrying once..."
        if Rscript tooling/setup/r_deps.R; then
            echo "✅ R environment ready (after one retry)"
        else
            echo "⚠️  R packages are still missing after a retry (see the list above)."
            echo "   Rerun one group at a time to see its error, e.g.:"
            echo "     Rscript tooling/setup/r_deps.R --groups nma       # gemtc/rjags: Bayesian NMA"
            echo "     Rscript tooling/setup/r_deps.R --groups methods"
            SETUP_WARNINGS+=("R packages missing: rerun Rscript tooling/setup/r_deps.R --check for the list")
        fi
    fi
else
    echo "Step 5/5: Skipped (R not installed)"
fi
echo ""

# Final check
echo "============================================================"
echo "🔍 VERIFICATION"
echo "============================================================"
echo ""

# Python check
cd tooling/python
if uv run python -c "import pandas, bibtexparser, pdfplumber" &> /dev/null; then
    echo "✅ Python environment: OK"
else
    echo "⚠️  Python environment: Some packages missing"
    SETUP_WARNINGS+=("Python packages missing: cd tooling/python && uv sync")
fi
cd ../..

# R check
if [ "${R_INSTALLED}" = true ]; then
    if Rscript -e "library(meta); library(metafor)" &> /dev/null; then
        echo "✅ R environment: OK"
    else
        echo "⚠️  R environment: Some packages missing"
        SETUP_WARNINGS+=("Core R packages (meta, metafor) do not load")
    fi
fi

echo ""
echo "============================================================"
if [ ${#SETUP_WARNINGS[@]} -eq 0 ]; then
    echo "✅ SETUP COMPLETE!"
else
    echo "⚠️  SETUP FINISHED WITH ${#SETUP_WARNINGS[@]} WARNING(S):"
    for w in "${SETUP_WARNINGS[@]}"; do echo "   - $w"; done
fi
echo "============================================================"
echo ""
echo "Next steps:"
echo ""
echo "1. Verify installation:"
echo "   bash verify_environment.sh"
echo ""
echo "2. Initialize a new project:"
echo "   uv run tooling/python/init_project.py --name <project-name>"
echo ""
echo "3. Start working:"
echo "   Open your coding agent (claude, codex, gemini, ...) in the repo and say 'start'"
echo ""

# Check for optional tools
echo "Optional tools (recommended):"
if ! command -v jags &> /dev/null; then
    echo "   ⬜ JAGS (for Network Meta-Analysis)"
    if [ "${PLATFORM}" = "macOS" ]; then
        echo "      Install: brew install jags"
    elif [ "${PLATFORM}" = "Linux" ]; then
        echo "      Install: sudo apt install jags libglpk40 && Rscript tooling/setup/install_nma_r_deps.R"
    fi
fi

if ! command -v quarto &> /dev/null; then
    echo "   ⬜ Quarto (for manuscript rendering)"
    echo "      Download: https://quarto.org"
elif ! quarto list tools 2>/dev/null | grep -qi 'tinytex.*installed\|tinytex.*up to date' \
        && ! command -v pdflatex &> /dev/null && ! command -v xelatex &> /dev/null; then
    echo "   ⬜ TinyTeX (for PDF manuscripts)"
    echo "      Install: ${TMPDIR:+TMPDIR=$TMPDIR }${TAR_OPTIONS:+TAR_OPTIONS=\"$TAR_OPTIONS\" }quarto install tinytex --no-prompt"
fi

echo ""
