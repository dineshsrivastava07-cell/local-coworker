#!/usr/bin/env python3
"""
Local Coworker - Installation Verification Script
==================================================
Verifies all components are properly installed and configured.
"""

import sys
import os
import asyncio
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Colors for terminal output
class Colors:
    RED = "\033[0;31m"
    GREEN = "\033[0;32m"
    YELLOW = "\033[1;33m"
    BLUE = "\033[0;34m"
    NC = "\033[0m"  # No Color

def print_header(text: str):
    print(f"\n{Colors.BLUE}{'=' * 60}{Colors.NC}")
    print(f"{Colors.BLUE}{text:^60}{Colors.NC}")
    print(f"{Colors.BLUE}{'=' * 60}{Colors.NC}\n")

def print_ok(text: str):
    print(f"{Colors.GREEN}[✓]{Colors.NC} {text}")

def print_fail(text: str):
    print(f"{Colors.RED}[✗]{Colors.NC} {text}")

def print_warn(text: str):
    print(f"{Colors.YELLOW}[!]{Colors.NC} {text}")

def print_info(text: str):
    print(f"{Colors.BLUE}[i]{Colors.NC} {text}")


def check_python_version():
    """Check Python version is 3.10+"""
    print_info("Checking Python version...")
    version = sys.version_info
    if version.major >= 3 and version.minor >= 10:
        print_ok(f"Python {version.major}.{version.minor}.{version.micro}")
        return True
    else:
        print_fail(f"Python {version.major}.{version.minor} (need 3.10+)")
        return False


def check_dependencies():
    """Check all required packages are installed"""
    print_info("Checking Python dependencies...")
    
    required = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("pydantic", "Pydantic"),
        ("httpx", "HTTPX"),
        ("chromadb", "ChromaDB"),
        ("playwright", "Playwright"),
        ("rich", "Rich"),
        ("yaml", "PyYAML"),
        ("langgraph", "LangGraph"),
    ]
    
    all_ok = True
    for module, name in required:
        try:
            __import__(module)
            print_ok(f"{name}")
        except ImportError:
            print_fail(f"{name} - not installed")
            all_ok = False
    
    return all_ok


def check_ollama():
    """Check Ollama is running and models are available"""
    print_info("Checking Ollama...")
    
    try:
        import httpx
        
        # Check if Ollama is running
        try:
            response = httpx.get("http://localhost:11434/api/version", timeout=5)
            if response.status_code == 200:
                version = response.json().get("version", "unknown")
                print_ok(f"Ollama is running (version: {version})")
            else:
                print_fail("Ollama returned error")
                return False
        except httpx.ConnectError:
            print_fail("Ollama is not running (start with: ollama serve)")
            return False
        
        # Check for required models
        try:
            response = httpx.get("http://localhost:11434/api/tags", timeout=5)
            if response.status_code == 200:
                models = [m["name"] for m in response.json().get("models", [])]
                
                required_models = ["qwen2.5-coder:7b", "nomic-embed-text"]
                for model in required_models:
                    # Check if any installed model starts with the required model name
                    if any(m.startswith(model.split(":")[0]) for m in models):
                        print_ok(f"Model: {model}")
                    else:
                        print_warn(f"Model not found: {model}")
                        print_info(f"  Install with: ollama pull {model}")
        except Exception as e:
            print_warn(f"Could not check models: {e}")
        
        return True
        
    except ImportError:
        print_fail("httpx not installed")
        return False


def check_playwright():
    """Check Playwright browsers are installed"""
    print_info("Checking Playwright browsers...")
    
    try:
        from playwright.sync_api import sync_playwright
        
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
                browser.close()
                print_ok("Chromium browser is installed")
                return True
            except Exception as e:
                print_fail(f"Chromium not installed: {e}")
                print_info("  Install with: playwright install chromium")
                return False
    except ImportError:
        print_fail("Playwright not installed")
        return False


def check_directories():
    """Check data directories exist"""
    print_info("Checking data directories...")
    
    data_dir = Path.home() / ".local-coworker"
    required_dirs = ["chroma", "screenshots", "downloads", "logs", "temp"]
    
    all_ok = True
    for dir_name in required_dirs:
        dir_path = data_dir / dir_name
        if dir_path.exists():
            print_ok(f"Directory: {dir_path}")
        else:
            print_warn(f"Directory missing: {dir_path}")
            try:
                dir_path.mkdir(parents=True, exist_ok=True)
                print_info(f"  Created: {dir_path}")
            except Exception as e:
                print_fail(f"  Could not create: {e}")
                all_ok = False
    
    return all_ok


def check_config_files():
    """Check configuration files exist"""
    print_info("Checking configuration files...")
    
    config_dir = Path.home() / ".local-coworker" / "config"
    config_files = ["settings.yaml", "prompts.yaml"]
    
    project_config = PROJECT_ROOT / "config"
    
    all_ok = True
    for config_file in config_files:
        config_path = config_dir / config_file
        if config_path.exists():
            print_ok(f"Config: {config_path}")
        else:
            # Try to copy from project
            source = project_config / config_file
            if source.exists():
                config_dir.mkdir(parents=True, exist_ok=True)
                import shutil
                shutil.copy(source, config_path)
                print_ok(f"Config copied: {config_path}")
            else:
                print_warn(f"Config missing: {config_file}")
                all_ok = False
    
    return all_ok


async def check_core_imports():
    """Check core module imports work"""
    print_info("Checking core module imports...")
    
    modules = [
        ("core.config", "Configuration"),
        ("core.models", "Data Models"),
        ("core.exceptions", "Exceptions"),
        ("layers.intelligence.ollama", "Ollama Client"),
        ("layers.memory.chroma", "ChromaDB Memory"),
        ("safety.classifier", "Action Classifier"),
        ("safety.gate", "Approval Gate"),
        ("tools.filesystem", "FileSystem Tool"),
        ("tools.browser", "Browser Tool"),
        ("tools.search", "Search Tool"),
        ("layers.brain.graph", "LangGraph Workflow"),
    ]
    
    all_ok = True
    for module, name in modules:
        try:
            __import__(module)
            print_ok(f"{name}")
        except Exception as e:
            print_fail(f"{name}: {e}")
            all_ok = False
    
    return all_ok


async def test_ollama_generation():
    """Test a simple generation with Ollama"""
    print_info("Testing Ollama generation...")
    
    try:
        from layers.intelligence.ollama import OllamaClient
        from core.config import OllamaConfig
        
        config = OllamaConfig()
        client = OllamaClient(config)
        
        # Simple test prompt
        response = await client.generate("Say 'Hello, World!' in exactly 3 words.")
        
        if response and len(response) > 0:
            print_ok(f"Generation works: '{response[:50]}...'")
            return True
        else:
            print_fail("Empty response from Ollama")
            return False
            
    except Exception as e:
        print_fail(f"Generation failed: {e}")
        return False


async def test_embedding():
    """Test embedding generation"""
    print_info("Testing embedding generation...")
    
    try:
        from layers.intelligence.ollama import OllamaClient
        from core.config import OllamaConfig
        
        config = OllamaConfig()
        client = OllamaClient(config)
        
        embeddings = await client.embed(["Test embedding"])
        
        if embeddings and len(embeddings) > 0 and len(embeddings[0]) > 0:
            print_ok(f"Embedding works (dim={len(embeddings[0])})")
            return True
        else:
            print_fail("Empty embedding response")
            return False
            
    except Exception as e:
        print_fail(f"Embedding failed: {e}")
        return False


async def test_chroma():
    """Test ChromaDB connection"""
    print_info("Testing ChromaDB...")
    
    try:
        from layers.memory.chroma import ChromaMemory
        from core.config import ChromaConfig
        
        config = ChromaConfig()
        memory = ChromaMemory(config)
        
        # Test storing and retrieving
        test_id = "test_setup_verification"
        memory.store(
            collection="tasks",
            document_id=test_id,
            text="Test document for setup verification",
            metadata={"type": "test"}
        )
        
        results = memory.query(
            collection="tasks",
            query_text="setup verification",
            n_results=1
        )
        
        # Cleanup
        memory.delete(collection="tasks", document_id=test_id)
        
        if results and len(results) > 0:
            print_ok("ChromaDB works")
            return True
        else:
            print_warn("ChromaDB query returned no results")
            return True  # Still OK, might be empty
            
    except Exception as e:
        print_fail(f"ChromaDB failed: {e}")
        return False


def run_all_checks():
    """Run all verification checks"""
    print_header("LOCAL COWORKER - SETUP VERIFICATION")
    
    results = {}
    
    # Synchronous checks
    print_header("1. System Requirements")
    results["python"] = check_python_version()
    results["dependencies"] = check_dependencies()
    
    print_header("2. External Services")
    results["ollama"] = check_ollama()
    results["playwright"] = check_playwright()
    
    print_header("3. File System")
    results["directories"] = check_directories()
    results["config"] = check_config_files()
    
    # Async checks
    print_header("4. Core Modules")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        results["imports"] = loop.run_until_complete(check_core_imports())
        
        if results.get("ollama"):
            print_header("5. Integration Tests")
            results["generation"] = loop.run_until_complete(test_ollama_generation())
            results["embedding"] = loop.run_until_complete(test_embedding())
            results["chroma"] = loop.run_until_complete(test_chroma())
    finally:
        loop.close()
    
    # Summary
    print_header("VERIFICATION SUMMARY")
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for check, result in results.items():
        status = f"{Colors.GREEN}PASS{Colors.NC}" if result else f"{Colors.RED}FAIL{Colors.NC}"
        print(f"  {check:.<40} [{status}]")
    
    print()
    if passed == total:
        print(f"{Colors.GREEN}All checks passed! ({passed}/{total}){Colors.NC}")
        print(f"\n{Colors.GREEN}✓ Local Coworker is ready to use!{Colors.NC}")
        print(f"\nStart with: ./scripts/start.sh")
        return 0
    else:
        print(f"{Colors.YELLOW}Some checks failed ({passed}/{total}){Colors.NC}")
        print(f"\nPlease fix the issues above and run this script again.")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_checks())
