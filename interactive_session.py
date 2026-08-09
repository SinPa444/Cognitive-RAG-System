# فایل کامل و نهایی: interactive_session.py

import traceback
from rag_system import RAGSystem
from apscheduler.schedulers.background import BackgroundScheduler

# ... (توابع pick_dataset_and_switch, show_memory_stats, build_user_vectorstores_interactive, real_time_chat بدون تغییر باقی می‌مانند) ...
# من برای کامل بودن، آنها را اینجا قرار می‌دهم.

def pick_dataset_and_switch(rag: RAGSystem) -> bool:
    datasets = rag.list_available_datasets()
    if not datasets:
        print("\n⚠️  You have no active datasets to chat with.")
        return False
    print("\n" + "─"*50)
    print(f"📚 Available Datasets for '{rag.user_id}':")
    print("─"*50)
    for i, name in enumerate(datasets, 1):
        print(f"  {i}. {name}")
    print("─"*50)
    while True:
        choice = input("\n📌 Select number (or 'cancel'): ").strip()
        if not choice or choice.lower() in ['cancel', 'c', 'exit']: return False
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(datasets):
                selected = datasets[idx]
                print(f"\n⏳ Loading '{selected}' for user '{rag.user_id}'...")
                if rag.switch_dataset(selected):
                    print(f"✓ Dataset loaded!\n")
                    return True
                else:
                    print(f"❌ Failed to load dataset '{selected}'.")
                    return False
            else:
                print(f"❌ Please enter a number between 1 and {len(datasets)}")
        except ValueError:
            print("❌ Please enter a valid number!")

def show_memory_stats(rag: RAGSystem):
    stats = rag.get_memory_stats()
    print("\n" + "─"*50)
    print("📊 Memory Statistics")
    print("─"*50)
    if stats:
        print(f"  User           : {stats.get('user_id', 'N/A')}")
        print(f"  Short-term     : {stats.get('short_term_count', 0)}/{stats.get('short_term_max', 0)}")
        print(f"  Long-term      : {'✓ Active' if stats.get('has_long_term') else '✗ Empty'}")
        print(f"  Total saved    : {stats.get('total_interactions', 0)}")
    else:
        print("  No memory stats available.")
    print("─"*50 + "\n")
    
def build_user_vectorstores_interactive(rag: RAGSystem):
    print("\n🔍 Checking for new datasets...")
    new_datasets = rag.vstore_manager.find_new_datasets()
    if new_datasets:
        print("\n✨ New datasets found:", ", ".join(new_datasets))
        build_choice = input("Do you want to build vectorstores for them? (yes/no) [yes]: ").strip().lower()
        if build_choice in ['yes', 'y', '']:
            print("\n🏗️ Building new vectorstores...")
            rag.build_user_vectorstores(overwrite=False)
            print("✓ Build process finished.")
        else:
            print("Skipping build process.")
    else:
        print("✓ All user datasets are up to date.")

def real_time_chat(rag: RAGSystem):
    if not rag.current_dataset:
        print("\nNo dataset is currently active. Please select one to start chatting with RAG.")
        if not pick_dataset_and_switch(rag):
            print("\n💬 No dataset selected. Entering CONVERSATION-ONLY mode (no RAG).")
            print("You can chat directly with the AI, or type 'switch' to select a dataset.")
    print("─"*70)
    print("💬 Chat Started! Commands: 'switch', 'memory', 'clear', 'clear all', 'exit'")
    print("─"*70 + "\n")
    while True:
        try:
            prompt_prefix = f"[{rag.user_id}]"
            if rag.current_dataset:
                prompt_prefix += f"[{rag.current_dataset}]"
            else:
                prompt_prefix += "[AI Chat]"
            question = input(f"{prompt_prefix} 💬 ").strip()
            if not question: continue
            q_lower = question.lower()
            if q_lower in ['exit', 'quit', 'q']: break
            if q_lower == 'switch':
                if not pick_dataset_and_switch(rag):
                    print("No new dataset selected. Continuing with the current mode.")
                continue
            if q_lower == 'memory':
                show_memory_stats(rag)
                continue
            if q_lower == 'clear':
                rag.clear_user_memory(clear_long_term=False)
                print("✓ Short-term memory has been cleared.\n")
                continue
            if q_lower == 'clear all':
                confirm = input("⚠️  This will delete ALL memories for this user. Are you sure? (yes/no): ").strip().lower()
                if confirm in ['yes', 'y']:
                    rag.clear_user_memory(clear_long_term=True)
                    print("✓ All memories have been cleared.\n")
                else:
                    print("✗ Action cancelled.\n")
                continue
            print("⏳ Thinking...", end='\r', flush=True)
            result = rag.query(question)
            print("\n" + "─"*70)
            print("💡 Answer:")
            print("─"*70)
            print(result.get('answer', 'No answer received.'))
            print("─"*70 + "\n")
        except KeyboardInterrupt: break
        except Exception as e:
            print(f"\n❌ An error occurred during chat: {e}\n")
            traceback.print_exc()
    print("\n👋 Exiting chat session. Returning to user menu.\n")


def rss_monitor_menu(rag: RAGSystem):
    """RSS Monitor sub-menu."""
    if not hasattr(rag, 'rss_ingestor'):
        print("\n❌ RSS not enabled in config.")
        input("Press Enter to return...")
        return

    while True:
        print("\n" + "─"*50)
        print("📰 RSS Monitor Menu")
        print("─"*50)
        print("  1. Ingest Now (check RSS)")
        print("  2. Start Background Monitor")
        print("  3. Stop Background Monitor")
        print("  4. Status")
        print("  0. Back to Main Menu")
        print("─"*50)
        
        choice = input("\n👉 Choice: ").strip()
        
        if choice == '1':
            count = rag.rss_ingest_once()
            print(f"\n✓ Ingest complete. Added {count} new articles.")
        elif choice == '2':
            if not hasattr(rag, 'scheduler') or not rag.scheduler.running:
                from apscheduler.schedulers.background import BackgroundScheduler
                rag.scheduler = BackgroundScheduler(daemon=True)
                # Use first site's interval or default 10
                interval = rag.config['RSS_SITES'][0]['interval_minutes'] if rag.config['RSS_SITES'] else 10
                rag.scheduler.add_job(rag.rss_ingest_once, 'interval', minutes=interval)
                rag.scheduler.start()
                print(f"\n✓ Background RSS monitor started (every {interval} min).")
            else:
                print("\n⚠️ Monitor already running.")
        elif choice == '3':
            if hasattr(rag, 'scheduler') and rag.scheduler.running:
                rag.scheduler.shutdown()
                print("\n✓ Background monitor stopped.")
            else:
                print("\n⚠️ No running monitor.")
        elif choice == '4':
            running = getattr(rag, 'scheduler', None) and rag.scheduler.running if hasattr(rag, 'scheduler') else False
            print(f"\n📊 RSS Status: {'🟢 Running' if running else '🔴 Stopped'}")
            print("Enabled sites:", [s['name'] for s in rag.config.get('RSS_SITES', [])])
        elif choice == '0':
            break
        input("\nPress Enter to continue...")

def user_session_menu(user_id: str):
    """منوی اصلی برای یک کاربر لاگین کرده."""
    print("\n⏳ Loading system for user:", user_id)
    rag = RAGSystem(user_id=user_id, verbose=True)
    
    stats = rag.get_memory_stats()
    total = stats.get('total_interactions', 0)
    if total > 0:
        print(f"✓ Welcome back, {user_id}! ({total} previous conversations found)")
    else:
        print(f"✓ Welcome, {user_id}! Starting a new session.")

    build_user_vectorstores_interactive(rag)

    while True:
        print("\n" + "="*50)
        print(f"👤 User Menu for: {user_id}")
        print("="*50)
        print("  1. Start/Continue Chat 💬")
        print("  2. Manage Datasets (Check for new) 🏗️")
        print("  3. Show Memory Stats 📊")
        print("  4. RSS Monitor 📰")
        print("  0. Switch User / Logout")
        print("======================================")
        
        choice = input("\n👉 Your choice: ").strip()

        if choice == '1':
            real_time_chat(rag)
        elif choice == '2':
            build_user_vectorstores_interactive(rag)
        elif choice == '3':
            show_memory_stats(rag)
        elif choice == '4':
            rss_monitor_menu(rag)
        elif choice == '0':
            if hasattr(rag, 'scheduler') and rag.scheduler:
                rag.scheduler.shutdown()
            print(f"Logging out user '{user_id}'...")
            break
        else:
            print("\n❌ Invalid choice!")
