#!/usr/bin/env python3
"""
Word Count Utility
Counts the number of words in a given file.

Usage:
    python wordcount.py <filename>
    python wordcount.py prompts/decision_prompt_conservative.txt
"""

import sys
import os
from pathlib import Path


def count_words(file_path: str) -> dict:
    """
    Count words in a file.
    
    Args:
        file_path: Path to the file to count words in
        
    Returns:
        Dictionary with word count statistics
    """
    try:
        # Check if file exists
        if not os.path.exists(file_path):
            return {"error": f"File not found: {file_path}"}
        
        # Read file content
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Count words (split by whitespace)
        words = content.split()
        word_count = len(words)
        
        # Count lines
        lines = content.split('\n')
        line_count = len(lines)
        
        # Count characters (with and without spaces)
        char_count = len(content)
        char_count_no_spaces = len(content.replace(' ', '').replace('\n', '').replace('\t', ''))
        
        # Get file size
        file_size = os.path.getsize(file_path)
        
        return {
            "file": file_path,
            "words": word_count,
            "lines": line_count,
            "characters": char_count,
            "characters_no_spaces": char_count_no_spaces,
            "file_size_bytes": file_size,
            "success": True
        }
    
    except Exception as e:
        return {"error": str(e), "success": False}


def main():
    """Main function to handle command line arguments."""
    if len(sys.argv) < 2:
        print("Usage: python wordcount.py <filename>")
        print("\nExample:")
        print("  python wordcount.py prompts/decision_prompt_conservative.txt")
        sys.exit(1)
    
    file_path = sys.argv[1]
    
    # If relative path, try to resolve from current directory
    if not os.path.isabs(file_path):
        current_dir = Path.cwd()
        file_path = str(current_dir / file_path)
    
    # Count words
    result = count_words(file_path)
    
    # Display results
    if result.get("success"):
        print("=" * 60)
        print(f"Word Count Report: {os.path.basename(result['file'])}")
        print("=" * 60)
        print(f"File Path:     {result['file']}")
        print(f"Word Count:    {result['words']:,} words")
        print(f"Line Count:    {result['lines']:,} lines")
        print(f"Characters:    {result['characters']:,} (with spaces)")
        print(f"              {result['characters_no_spaces']:,} (without spaces)")
        print(f"File Size:     {result['file_size_bytes']:,} bytes")
        print("=" * 60)
    else:
        print(f"Error: {result.get('error', 'Unknown error')}")
        sys.exit(1)


if __name__ == "__main__":
    main()

