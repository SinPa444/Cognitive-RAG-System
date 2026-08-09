# فایل: memory_manager.py (نسخه نهایی و اصلاح‌شده)

import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from collections import deque
import shutil

from langchain_community.vectorstores import FAISS
from langchain.schema import Document
from langchain_huggingface import HuggingFaceEmbeddings


class MemoryManager:
    """مدیریت حافظه کوتاه‌مدت و بلندمدت برای سیستم RAG"""

    # ✅✅✅ تغییر اصلی اینجاست: __init__ اصلاح شده ✅✅✅
    def __init__(
        self,
        user_id: str,
        embeddings: HuggingFaceEmbeddings,
        config: dict,
        verbose: bool = False
    ):
        """
        سازنده کلاس که دیکشنری config را می‌پذیرد.
        """
        self.user_id = user_id
        self.embeddings = embeddings
        self.config = config
        self.verbose = verbose

        # استخراج پارامترها از دیکشنری config
        self.memory_dir = Path(config.get('MEMORY_DIR', 'memory'))
        self.short_term_size = config.get('SHORT_TERM_MEMORY_SIZE', 10)
        
        # حافظه کوتاه‌مدت (در RAM)
        self.short_term_memory = deque(maxlen=self.short_term_size)
        
        # مسیرهای فایل برای ذخیره‌سازی
        self.user_dir = self.memory_dir / self.user_id
        self.user_dir.mkdir(exist_ok=True)
        
        self.short_term_file = self.user_dir / "short_term.json"
        self.long_term_vector_dir = self.user_dir / "long_term_vector"
        self.conversation_history_file = self.user_dir / "conversation_history.json"
        
        # بارگذاری حافظه‌های موجود
        self._load_memories()
        
        # vectorstore برای حافظه بلندمدت
        self.long_term_vectorstore = self._load_or_create_long_term_memory()

    def _log(self, message: str):
        """نمایش لاگ در صورت فعال بودن verbose"""
        if self.verbose:
            print(f"[MemoryManager][{self.user_id}] {message}")

    def _load_memories(self):
        """بارگذاری حافظه‌های ذخیره شده"""
        if self.short_term_file.exists():
            try:
                with open(self.short_term_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.short_term_memory = deque(data, maxlen=self.short_term_size)
                    self._log(f"Loaded {len(self.short_term_memory)} short-term memories.")
            except Exception as e:
                self._log(f"Error loading short-term memory: {e}")

    def _load_or_create_long_term_memory(self) -> Optional[FAISS]:
        """بارگذاری یا ایجاد vectorstore حافظه بلندمدت"""
        if (self.long_term_vector_dir / "index.faiss").exists():
            try:
                vectorstore = FAISS.load_local(
                    str(self.long_term_vector_dir),
                    self.embeddings,
                    allow_dangerous_deserialization=True
                )
                self._log("Loaded long-term memory vectorstore.")
                return vectorstore
            except Exception as e:
                self._log(f"Error loading long-term memory: {e}")
        
        self._log("No long-term memory found. It will be created on the first important interaction.")
        return None

    def add_interaction(self, question: str, answer: str, metadata: Dict = None):
        """اضافه کردن تعامل جدید به حافظه"""
        timestamp = datetime.now().isoformat()
        
        interaction = {
            "timestamp": timestamp, "question": question,
            "answer": answer, "metadata": metadata or {}
        }
        
        self.short_term_memory.append(interaction)
        self._save_short_term_memory()
        
        if self._is_important_interaction(question, answer):
            self._add_to_long_term_memory(interaction)
        
        self._save_to_history(interaction)
        self._log(f"Added interaction to memory.")

    def _is_important_interaction(self, question: str, answer: str) -> bool:
        """تشخیص اینکه آیا این تعامل برای حافظه بلندمدت مهم است یا نه"""
        simple_queries = ['سلام', 'خداحافظ', 'ممنون', 'متشکرم', 'bye', 'exit']
        if any(q in question.lower() for q in simple_queries) or len(answer) < 80:
            return False
        return True

    def _add_to_long_term_memory(self, interaction: Dict):
        """اضافه کردن به حافظه بلندمدت (vectorstore)"""
        content = f"تاریخ: {interaction['timestamp']}\nسوال: {interaction['question']}\nپاسخ: {interaction['answer']}"
        doc = Document(page_content=content, metadata={"timestamp": interaction['timestamp'], "type": "conversation"})
        
        try:
            if self.long_term_vectorstore is None:
                self.long_term_vectorstore = FAISS.from_documents([doc], self.embeddings)
            else:
                self.long_term_vectorstore.add_documents([doc])
            
            self.long_term_vectorstore.save_local(str(self.long_term_vector_dir))
            self._log("Saved interaction to long-term memory.")
        except Exception as e:
            self._log(f"Failed to save to long-term memory: {e}")

    def _save_short_term_memory(self):
        """ذخیره حافظه کوتاه‌مدت در فایل"""
        try:
            with open(self.short_term_file, 'w', encoding='utf-8') as f:
                json.dump(list(self.short_term_memory), f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._log(f"Error saving short-term memory: {e}")

    def _save_to_history(self, interaction: Dict):
        """ذخیره در تاریخچه کامل مکالمات"""
        history = []
        if self.conversation_history_file.exists():
            try:
                with open(self.conversation_history_file, 'r', encoding='utf-8') as f:
                    history = json.load(f)
            except: pass
        
        history.append(interaction)
        if len(history) > 1000:
            history = history[-1000:]
        
        try:
            with open(self.conversation_history_file, 'w', encoding='utf-8') as f:
                json.dump(history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._log(f"Error saving full conversation history: {e}")

    def get_context_from_memory(self, question: str, k: int = 3) -> Tuple[str, List[Dict]]:
        """دریافت context مرتبط از حافظه"""
        all_memories = []
        
        # حافظه کوتاه‌مدت (همیشه اضافه می‌شود)
        if self.short_term_memory:
            all_memories.extend(list(self.short_term_memory)[-5:]) # 5 تای آخر
        
        # حافظه بلندمدت (جستجوی برداری)
        if self.long_term_vectorstore:
            try:
                relevant_docs = self.long_term_vectorstore.similarity_search(question, k=k)
                for doc in relevant_docs:
                    all_memories.append({"content": doc.page_content, "metadata": doc.metadata})
            except Exception as e:
                self._log(f"Error searching long-term memory: {e}")
        
        if not all_memories:
            return "", []

        # ساخت متن context
        context_text = "\n---\n".join([
            f"س: {mem.get('question', '')}\nج: {mem.get('answer', mem.get('content', ''))[:200]}"
            for mem in all_memories
        ])
        
        return context_text, all_memories
    
    def clear_memory(self, clear_long_term: bool = False):
        """پاک کردن حافظه کوتاه‌مدت و (اختیاری) بلندمدت"""
        self.short_term_memory.clear()
        self._save_short_term_memory()
        self._log("Short-term memory cleared.")
        
        if clear_long_term and self.long_term_vector_dir.exists():
            shutil.rmtree(self.long_term_vector_dir)
            self.long_term_vectorstore = None
            self._log("Long-term memory vectorstore cleared.")

    def get_statistics(self) -> Dict:
        """دریافت آمار حافظه"""
        stats = {
            "user_id": self.user_id,
            "short_term_count": len(self.short_term_memory),
            "short_term_max": self.short_term_size,
            "has_long_term": self.long_term_vectorstore is not None,
            "total_interactions": 0
        }
        if self.conversation_history_file.exists():
            try:
                with open(self.conversation_history_file, 'r', encoding='utf-8') as f:
                    stats["total_interactions"] = len(json.load(f))
            except: pass
        return stats