#!/bin/bash
# Local Coworker - Installation Script
# =====================================
# Installs all dependencies and sets up the environment

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Print banner
echo -e "${BLUE}"
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║           LOCAL COWORKER - Installation Script            ║"
echo "║              Trusted Desktop AI Agent v1.0                ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo -e "${NC}"

# Check OS
OS="$(uname -s)"
case "${OS}" in
    Linux*)     MACHINE=Linux;;
    Darwin*)    MACHINE=Mac;;
    *)          MACHINE="UNKNOWN:${OS}"
esac

echo -e "${BLUE}[INFO]${NC} Detected OS: ${MACHINE}"

# Check Python version
echo -e "${BLUE}[INFO]${NC} Checking Python version..."
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}[ERROR]${NC} Python 3 is not installed. Please install Python 3.10+"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo -e "${GREEN}[OK]${NC} Python version: ${PYTHON_VERSION}"

# Check if Python version is 3.10+
MAJOR=$(echo $PYTHON_VERSION | cut -d'.' -f1)
MINOR=$(echo $PYTHON_VERSION | cut -d'.' -f2)
if [ "$MAJOR" -lt 3 ] || ([ "$MAJOR" -eq 3 ] && [ "$MINOR" -lt 10 ]); then
    echo -e "${RED}[ERROR]${NC} Python 3.10+ is required. Current version: ${PYTHON_VERSION}"
    exit 1
fi

# Create virtual environment
echo -e "${BLUE}[INFO]${NC} Creating virtual environment..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
VENV_DIR="${PROJECT_DIR}/venv"

if [ -d "$VENV_DIR" ]; then
    echo -e "${YELLOW}[WARN]${NC} Virtual environment already exists. Skipping creation."
else
    python3 -m venv "$VENV_DIR"
    echo -e "${GREEN}[OK]${NC} Virtual environment created at ${VENV_DIR}"
fi

# Activate virtual environment
echo -e "${BLUE}[INFO]${NC} Activating virtual environment..."
source "${VENV_DIR}/bin/activate"

# Upgrade pip
echo -e "${BLUE}[INFO]${NC} Upgrading pip..."
pip install --upgrade pip

# Install requirements
echo -e "${BLUE}[INFO]${NC} Installing Python dependencies..."
pip install -r "${PROJECT_DIR}/requirements.txt"

# Install Playwright browsers
echo -e "${BLUE}[INFO]${NC} Installing Playwright browsers..."
playwright install chromium

# Create data directories
echo -e "${BLUE}[INFO]${NC} Creating data directories..."
DATA_DIR="${HOME}/.local-coworker"
mkdir -p "${DATA_DIR}"/{chroma,screenshots,downloads,logs,temp,exports,backups}
echo -e "${GREEN}[OK]${NC} Data directories created at ${DATA_DIR}"

# Copy default config if not exists
CONFIG_DIR="${DATA_DIR}/config"
mkdir -p "${CONFIG_DIR}"
if [ ! -f "${CONFIG_DIR}/settings.yaml" ]; then
    cp "${PROJECT_DIR}/config/settings.yaml" "${CONFIG_DIR}/"
    echo -e "${GREEN}[OK]${NC} Default configuration copied"
fi
if [ ! -f "${CONFIG_DIR}/prompts.yaml" ]; then
    cp "${PROJECT_DIR}/config/prompts.yaml" "${CONFIG_DIR}/"
    echo -e "${GREEN}[OK]${NC} Default prompts copied"
fi

# Check Ollama
echo -e "${BLUE}[INFO]${NC} Checking Ollama installation..."
if ! command -v ollama &> /dev/null; then
    echo -e "${YELLOW}[WARN]${NC} Ollama is not installed."
    echo -e "${YELLOW}[INFO]${NC} Please install Ollama from: https://ollama.ai"
    echo -e "${YELLOW}[INFO]${NC} After installation, run:"
    echo -e "         ollama pull qwen2.5-coder:7b"
    echo -e "         ollama pull llama3.2:3b"
    echo -e "         ollama pull nomic-embed-text"
else
    echo -e "${GREEN}[OK]${NC} Ollama is installed"
    
    # Check if Ollama is running
    if curl -s http://localhost:11434/api/version &> /dev/null; then
        echo -e "${GREEN}[OK]${NC} Ollama is running"
        
        # Check for required models
        echo -e "${BLUE}[INFO]${NC} Checking required models..."
        
        MODELS=("qwen2.5-coder:7b" "nomic-embed-text")
        for MODEL in "${MODELS[@]}"; do
            if ollama list | grep -q "$MODEL"; then
                echo -e "${GREEN}[OK]${NC} Model ${MODEL} is available"
            else
                echo -e "${YELLOW}[INFO]${NC} Pulling model ${MODEL}..."
                ollama pull "$MODEL"
            fi
        done
    else
        echo -e "${YELLOW}[WARN]${NC} Ollama is not running. Start it with: ollama serve"
    fi
fi

# macOS specific setup
if [ "$MACHINE" = "Mac" ]; then
    echo -e "${BLUE}[INFO]${NC} Configuring macOS permissions..."
    echo -e "${YELLOW}[INFO]${NC} You may need to grant accessibility permissions for automation."
    echo -e "${YELLOW}[INFO]${NC} Go to: System Preferences > Security & Privacy > Privacy > Accessibility"
fi

# Create launch script shortcut
echo -e "${BLUE}[INFO]${NC} Creating launch shortcut..."
LAUNCH_SCRIPT="${DATA_DIR}/start-coworker.sh"
cat > "$LAUNCH_SCRIPT" << EOF
#!/bin/bash
cd "${PROJECT_DIR}"
source "${VENV_DIR}/bin/activate"
python main.py "\$@"
EOF
chmod +x "$LAUNCH_SCRIPT"
echo -e "${GREEN}[OK]${NC} Launch script created at ${LAUNCH_SCRIPT}"

# Print summary
echo ""
echo -e "${GREEN}"
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║              Installation Complete!                       ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo -e "${NC}"
echo ""
echo "Quick Start:"
echo "  1. Ensure Ollama is running:  ollama serve"
echo "  2. Start Local Coworker:      ./scripts/start.sh"
echo "  3. Or use shortcut:           ~/.local-coworker/start-coworker.sh"
echo ""
echo "Configuration files:"
echo "  - Settings: ~/.local-coworker/config/settings.yaml"
echo "  - Prompts:  ~/.local-coworker/config/prompts.yaml"
echo ""
echo "Logs: ~/.local-coworker/logs/coworker.log"
echo ""
echo -e "${BLUE}[INFO]${NC} Run ./scripts/test_setup.py to verify installation"
echo ""
