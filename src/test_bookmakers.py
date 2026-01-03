# src/test_bookmakers.py
from dotenv import load_dotenv
from src.tools_odds import test_bookmakers

load_dotenv()

if __name__ == "__main__":
    print("Testing bookmakers...")
    results = test_bookmakers()
    
    print("\nValid bookmakers:")
    for book, valid in results.items():
        status = "✓" if valid else "✗"
        print(f"  {status} {book}")
    
    valid_books = [book for book, valid in results.items() if valid]
    print(f"\nYou can use these bookmakers: {valid_books}")
    print(f"\nSuggested books_list: {valid_books}")

