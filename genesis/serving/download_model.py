#!/usr/bin/env python3
"""
GH0ST_B0Y Model Downloader
==========================
Downloads a <10GB quantized model for local inference.

Default: DeepSeek-Coder-6.7B-Q4 (~4GB)
"""

import os
import sys
from pathlib import Path

MODELS_DIR = Path.home() / ".genesis" / "models" / "quantized"

# Models under 10GB that work well for self-building
MODELS = {
    "deepseek-coder-6.7b": {
        "repo": "TheBloke/deepseek-coder-6.7b-instruct-GGUF",
        "file": "deepseek-coder-6.7b-instruct.Q4_K_M.gguf",
        "size": "4.0GB",
        "description": "Best for code generation and self-building"
    },
    "deepseek-llm-7b": {
        "repo": "TheBloke/deepseek-llm-7b-chat-GGUF",
        "file": "deepseek-llm-7b-chat.Q4_K_M.gguf",
        "size": "4.5GB",
        "description": "General purpose chat model"
    },
    "qwen2.5-coder-7b": {
        "repo": "Qwen/Qwen2.5-Coder-7B-Instruct-GGUF",
        "file": "qwen2.5-coder-7b-instruct-q4_k_m.gguf",
        "size": "4.7GB",
        "description": "Excellent code generation"
    },
    "mistral-7b": {
        "repo": "TheBloke/Mistral-7B-Instruct-v0.2-GGUF",
        "file": "mistral-7b-instruct-v0.2.Q4_K_M.gguf",
        "size": "4.4GB",
        "description": "Fast, reliable general model"
    }
}

def download_model(model_name: str = "deepseek-coder-6.7b"):
    """Download model using huggingface_hub"""
    if model_name not in MODELS:
        print(f"Unknown model: {model_name}")
        print(f"Available: {', '.join(MODELS.keys())}")
        return None

    model_info = MODELS[model_name]
    dest_dir = MODELS_DIR / model_name
    dest_file = dest_dir / model_info["file"]

    if dest_file.exists():
        print(f"Model already exists: {dest_file}")
        return dest_file

    print(f"""
╔═══════════════════════════════════════════════════════════════╗
║           GH0ST_B0Y Model Downloader                          ║
║                                                               ║
║  Model: {model_name:<45}       ║
║  Size:  {model_info['size']:<45}       ║
║  Desc:  {model_info['description']:<45} ║
╚═══════════════════════════════════════════════════════════════╝
    """)

    try:
        from huggingface_hub import hf_hub_download

        print(f"Downloading from {model_info['repo']}...")
        dest_dir.mkdir(parents=True, exist_ok=True)

        downloaded_path = hf_hub_download(
            repo_id=model_info["repo"],
            filename=model_info["file"],
            local_dir=dest_dir,
            local_dir_use_symlinks=False
        )

        print(f"\nModel downloaded to: {downloaded_path}")
        return Path(downloaded_path)

    except ImportError:
        print("huggingface_hub not installed. Installing...")
        os.system(f"{sys.executable} -m pip install huggingface_hub")
        print("Please run the script again.")
        return None
    except Exception as e:
        print(f"Download failed: {e}")
        return None

def list_models():
    """List available and downloaded models"""
    print("\nAvailable Models (<10GB):")
    print("-" * 60)
    for name, info in MODELS.items():
        dest = MODELS_DIR / name / info["file"]
        status = "DOWNLOADED" if dest.exists() else "available"
        print(f"  {name:<25} {info['size']:<8} [{status}]")
        print(f"    {info['description']}")
    print()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="deepseek-coder-6.7b",
                       help="Model to download")
    parser.add_argument("--list", action="store_true", help="List available models")
    args = parser.parse_args()

    if args.list:
        list_models()
    else:
        download_model(args.model)
