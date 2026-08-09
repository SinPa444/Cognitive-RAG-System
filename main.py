# فایل کامل: main_interactive.py

import traceback
from interactive_session import user_session_menu

def main():
    """نقطه ورود اصلی برنامه."""
    print("\n" + "="*70)
    print(" "*20 + "🤖 Welcome to RAG System! 🤖")
    print("="*70)
    while True:
        user_id = input("\n👤 Please enter your User ID to start (or 'exit' to quit): ").strip()
        if not user_id:
            print("❌ User ID cannot be empty.")
            continue
        if user_id.lower() == 'exit':
            break
        try:
            user_session_menu(user_id)
        except Exception as e:
            print(f"\n💥 A critical error occurred in the session for user '{user_id}': {e}")
            traceback.print_exc()
    print("\n👋 Goodbye! Thank you for using the RAG System.\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Program interrupted. Goodbye!\n")