#!/usr/bin/env python3
"""
Generate embeddings for GH0ST_B0Y knowledge base entries
Uses sentence-transformers for local embedding generation
"""

import json
import os
from pathlib import Path
from typing import List
import argparse


def get_embedding_model():
    """Load the sentence-transformers model"""
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer('all-MiniLM-L6-v2')
    except ImportError:
        print("ERROR: sentence-transformers not installed")
        print("Install with: pip install sentence-transformers")
        return None


def generate_embedding(model, text: str) -> List[float]:
    """Generate embedding for text"""
    embedding = model.encode(text)
    return embedding.tolist()


def process_knowledge_file(model, filepath: Path) -> int:
    """Process a single knowledge base JSON file and add embeddings"""
    print(f"Processing: {filepath.name}")

    with open(filepath, 'r') as f:
        data = json.load(f)

    updated = 0
    for entry in data.get('entries', []):
        # Generate embedding from content + keywords
        text_to_embed = entry['content']
        if entry.get('keywords'):
            text_to_embed += " " + " ".join(entry['keywords'])
        if entry.get('context'):
            text_to_embed += " " + entry['context']

        embedding = generate_embedding(model, text_to_embed)
        entry['embedding'] = embedding
        updated += 1

    # Update timestamp
    from datetime import datetime
    data['lastUpdated'] = datetime.utcnow().isoformat() + 'Z'

    # Write back
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2)

    print(f"  Updated {updated} entries")
    return updated


def main():
    parser = argparse.ArgumentParser(description='Generate embeddings for knowledge base')
    parser.add_argument('--knowledge-dir', type=str, default=None,
                       help='Path to knowledge directory')
    args = parser.parse_args()

    # Find knowledge directory
    if args.knowledge_dir:
        knowledge_dir = Path(args.knowledge_dir)
    else:
        # Default: relative to this script
        knowledge_dir = Path(__file__).parent.parent / 'knowledge'

    if not knowledge_dir.exists():
        print(f"ERROR: Knowledge directory not found: {knowledge_dir}")
        return 1

    # Load model
    print("Loading embedding model...")
    model = get_embedding_model()
    if model is None:
        return 1

    print(f"Model loaded. Embedding dimension: {model.get_sentence_embedding_dimension()}")

    # Process all JSON files
    total_entries = 0
    json_files = list(knowledge_dir.glob('*.json'))

    if not json_files:
        print(f"No JSON files found in {knowledge_dir}")
        return 1

    print(f"\nFound {len(json_files)} knowledge files")
    print("-" * 40)

    for filepath in json_files:
        try:
            entries = process_knowledge_file(model, filepath)
            total_entries += entries
        except Exception as e:
            print(f"  ERROR: {e}")

    print("-" * 40)
    print(f"Total: {total_entries} entries embedded")
    print("Done!")

    return 0


if __name__ == '__main__':
    exit(main())
